"""Data shared by the consumers of one model extraction.

The snapshot owns table data and small per-object read caches only for the
lifetime of the operation. It never attaches a cache to a live SAP2000 model.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from numbers import Integral
import re

from PySap2000.com_helper import com_ret
from PySap2000.config import config
from PySap2000.database_tables import DatabaseTables
from PySap2000.exceptions import COMError
from PySap2000.logger import get_logger

_log = get_logger("geometry.snapshot")


@dataclass(frozen=True)
class ExtractionIssue:
    kind: str
    name: str
    reason: str
    skipped: bool = False
    object_kind: str = ""  # Property namespace, when relevant.


def _text(value):
    text = "" if value is None else str(value).strip()
    return "" if text == "None" else text


def _normalize_key(value):
    return "".join(c.lower() for c in str(value or "") if c not in " _-")


def _first_text(row, keys):
    normalized = {_normalize_key(key): value for key, value in row.items()}
    for key in keys:
        value = _text(row.get(key)) or _text(normalized.get(_normalize_key(key)))
        if value:
            return value
    return ""


def _area_point_names(row):
    indexed = []
    fallback = []
    for key, value in row.items():
        text = _text(value)
        if not text:
            continue
        match = re.match(r"^(?:Joint|Point|Node)(\d+)$", str(key).strip(), re.IGNORECASE)
        if match:
            indexed.append((int(match.group(1)), text))
        elif str(key).lower() in {"joint", "point", "node"}:
            fallback.append(text)
    return [value for _, value in sorted(indexed)] if indexed else fallback


class ModelSnapshot:
    def __init__(self, model, *, group=None, unit_scale=1.0, object_names=None):
        self.model = model
        self.group = group or ""
        self.unit_scale = unit_scale
        self.issues: list[ExtractionIssue] = []
        self._cache = {}
        self.object_names = object_names
        self._native_points = {}

    def __enter__(self):
        self._scope = DatabaseTables.read_scope(self.model)
        self._scope.__enter__()
        return self

    def __exit__(self, *exc):
        return self._scope.__exit__(*exc)

    def issue(self, kind, name, reason, *, skipped=False, object_kind=""):
        issue = ExtractionIssue(kind, str(name), str(reason), skipped, object_kind)
        if issue not in self.issues:
            self.issues.append(issue)
            _log.warning("%s '%s': %s", kind, name, reason)

    def read(self, key, loader, *, kind, name, default=None, object_kind=""):
        if key not in self._cache:
            try:
                self._cache[key] = loader()
            except Exception as exc:
                self.issue(kind, name, exc, object_kind=object_kind)
                if config.strict_mode:
                    raise
                self._cache[key] = default
        return self._cache[key]

    def table_rows(self, key, *, all_objects=False):
        group = "" if all_objects else self.group

        def load():
            connectivity_kind = {
                "Connectivity - Frame": "frame",
                "Connectivity - Cable": "cable",
                "Connectivity - Area": "area",
            }.get(key)
            try:
                table = DatabaseTables.get_table_for_display(self.model, key, group_name=group)
            except COMError as exc:
                # SAP2000 also reports an absent object table as ret=1 in
                # strict mode. Other errors still propagate normally.
                if connectivity_kind is None or exc.details.get("return_code") != 1:
                    raise
                empty, reason = self._verify_empty_object_class(connectivity_kind)
                if empty:
                    return None
                raise ValueError(f"table unavailable: {exc}; {reason}") from exc
            if table is None:
                if connectivity_kind is not None:
                    empty, reason = self._verify_empty_object_class(connectivity_kind)
                    if empty:
                        return None
                    raise ValueError(f"table unavailable; {reason}")
                raise ValueError("table unavailable")
            return table

        table = self.read(("table", key, group), load, kind="table", name=key)
        if table is None:
            return ()
        # A fresh iterator over retained table data avoids a second row list.
        # Older TableData versions already allocate dictionaries; retain those
        # dictionaries directly without another dict(row) copy.
        if hasattr(table, "iter_dicts"):
            return table.iter_dicts()
        return self.read(("rows", key, group), table.to_dict_list,
                         kind="table", name=key, default=())

    def _verify_empty_object_class(self, kind):
        """Distinguish absent object tables from unreadable nonempty classes."""
        reasons = []
        api_name = kind.title() + "Obj"
        api = getattr(self.model, api_name, None)
        try:
            # Count returns the count itself, not a COM return code.
            count = api.Count()
            if isinstance(count, bool) or not isinstance(count, Integral) or count < 0:
                raise ValueError(f"invalid object count: {count!r}")
            return count == 0, f"{api_name}.Count returned {count} objects"
        except Exception as exc:
            reasons.append(f"{api_name}.Count failed: {exc}")
        try:
            result = api.GetNameList(0, [])
            if not isinstance(result, (tuple, list)) or len(result) != 3:
                raise ValueError("expected count, names and return code")
            if com_ret(result, context=f"{api_name}.GetNameList") != 0:
                raise ValueError(f"return code {result[-1]}")
            count, names = result[:2]
            if isinstance(count, bool) or not isinstance(count, Integral) or count < 0:
                raise ValueError(f"invalid object count: {count!r}")
            if names is None and count == 0:
                names = ()
            if not isinstance(names, (tuple, list)) or len(names) != count:
                raise ValueError("object count and names do not match")
            if count == 0:
                return True, ""
            reasons.append(f"{api_name}.GetNameList returned {count} objects")
        except Exception as exc:
            reasons.append(f"{api_name}.GetNameList failed: {exc}")
        return False, "; ".join(reasons)

    @property
    def points(self):
        if self.object_names is not None:
            return self._native_points
        def load():
            result = {}
            # Scene nodes historically include all points even with a group filter.
            for index, row in enumerate(self.table_rows("Joint Coordinates", all_objects=True)):
                name = _first_text(row, ("Joint", "Point", "Node", "Name"))
                try:
                    if not name:
                        raise ValueError("missing point name")
                    if name in result:
                        raise ValueError("duplicate point name")
                    xyz = tuple(float(_first_text(row, keys)) * self.unit_scale for keys in (
                        ("XorR", "X", "GlobalX"), ("Y", "GlobalY"), ("Z", "GlobalZ")))
                    if not all(math.isfinite(value) for value in xyz):
                        raise ValueError("coordinates must be finite")
                    result[name] = xyz
                except (TypeError, ValueError) as exc:
                    self.issue("point", name or f"row {index + 1}", exc, skipped=True)
            return result
        return self.read("points", load, kind="table", name="Joint Coordinates", default={})

    def connectivity(self, kind):
        if self.object_names is not None:
            return self.read(("connectivity", kind), lambda: self._native_connectivity(kind), kind=kind, name="connectivity", default={})
        if kind == "area":
            return self.read(("connectivity", kind), self._area_connectivity, kind=kind, name="connectivity", default={})
        def load():
            result = {}
            for index, row in enumerate(self.table_rows(f"Connectivity - {kind.title()}")):
                name = _first_text(row, (kind.title(), f"{kind.title()}Name", "Name"))
                if kind == "area":
                    nodes = tuple(_area_point_names(row))
                else:
                    nodes = (_first_text(row, ("JointI", "PointI", "NodeI", "StartJoint", "StartPoint")),
                             _first_text(row, ("JointJ", "PointJ", "NodeJ", "EndJoint", "EndPoint")))
                reason = ""
                if not name:
                    reason = "missing object name"
                elif name in result:
                    reason = "duplicate object name"
                elif not all(nodes) or (kind == "area" and len(nodes) < 3):
                    reason = "missing connectivity"
                elif missing := [node for node in nodes if node not in self.points]:
                    reason = "missing point coordinates: " + ", ".join(missing)
                if reason:
                    self.issue(kind, name or f"row {index + 1}", reason, skipped=True)
                else:
                    result[name] = nodes
            return result
        return self.read(("connectivity", kind), load, kind=kind, name="connectivity", default={})

    def _area_connectivity(self):
        """Assemble SAP polygon rows using their explicit header/count/order."""
        grouped = {}
        for index, row in enumerate(self.table_rows("Connectivity - Area")):
            name = _first_text(row, ("Area", "AreaName", "Name"))
            if not name:
                self.issue("area", f"row {index + 1}", "missing object name", skipped=True)
                continue
            grouped.setdefault(name, []).append(row)
        result = {}
        for name, rows in grouped.items():
            try:
                if len(rows) > 1:
                    # Same-name rows are continuations only when SAP supplies
                    # the row sequence and one NumJoints header. Never merge
                    # genuine duplicate object rows by name alone.
                    orders = [_first_text(row, ("Order",)) for row in rows]
                    if not all(orders):
                        raise ValueError("duplicate object name")
                    ordered = sorted(zip(map(int, orders), rows), key=lambda item: item[0])
                    if [order for order, _ in ordered] != list(range(1, len(rows) + 1)):
                        raise ValueError("area continuation order is incomplete or duplicated")
                    rows = [row for _, row in ordered]
                    if any(_first_text(row, ("NumJoints",)) or _first_text(row, ("GUID",)) for row in rows[1:]):
                        raise ValueError("duplicate object name")
                elif _first_text(rows[0], ("Order",)) not in ("", "1"):
                    raise ValueError("area continuation is missing its first row")
                count_text = _first_text(rows[0], ("NumJoints",))
                if (len(rows) > 1 or _first_text(rows[0], ("Order",))) and not count_text:
                    raise ValueError("missing area joint count")
                chunks = [tuple(_area_point_names(row)) for row in rows]
                nodes = tuple(node for chunk in chunks for node in chunk)
                if not all(chunks) or len(nodes) < 3:
                    raise ValueError("missing connectivity")
                if count_text and (int(count_text) < 3 or len(nodes) != int(count_text)):
                    raise ValueError(f"expected {count_text} area joints, got {len(nodes)}")
                missing = [node for node in nodes if node not in self.points]
                if missing:
                    raise ValueError("missing point coordinates: " + ", ".join(missing))
                result[name] = nodes
            except (TypeError, ValueError) as exc:
                self.issue("area", name, exc, skipped=True)
        return result

    def _native_connectivity(self, kind):
        names = self.object_names[kind]
        if names is None:
            if self.group:
                def read_group():
                    from PySap2000.group import Group
                    return tuple(Group(name=self.group).get_assignments_raw(self.model))
                assignments = self.read(("group", self.group), read_group, kind="group", name=self.group, default=())
                names = [name for object_type, name in assignments if object_type == {"frame": 2, "cable": 3}[kind]]
            else:
                def read_names():
                    from PySap2000.com_helper import read_name_list
                    return read_name_list(self.model, kind.title() + "Obj")
                names = self.read(("names", kind), read_names, kind=kind, name="names", default=())
        connectivity = {}
        for raw_name in names:
            name = str(raw_name)
            def read_endpoints():
                result = self.api(kind, name, "GetPoints", "", "")
                nodes = tuple(_text(value) for value in result[:2])
                if len(nodes) != 2 or not all(nodes):
                    raise ValueError("missing connectivity")
                for node in nodes:
                    def read_point():
                        result = self.api("point", node, "GetCoordCartesian", 0.0, 0.0, 0.0)
                        xyz = tuple(float(value) * self.unit_scale for value in result[:3])
                        if len(xyz) != 3 or not all(math.isfinite(value) for value in xyz):
                            raise ValueError("coordinates must be finite")
                        return xyz
                    xyz = self.read(("point", node), read_point, kind="point", name=node)
                    if xyz is None:
                        raise ValueError(f"missing point coordinates: {node}")
                    self._native_points[node] = xyz
                return nodes
            nodes = self.read(("endpoints", kind, name), read_endpoints, kind=kind, name=name)
            if nodes is not None:
                connectivity[name] = nodes
            else:
                self.issue(kind, name, "unavailable endpoints or point coordinates", skipped=True)
        return connectivity

    def assignments(self, kind):
        def load():
            assignments = {}
            for row in self.table_rows(f"{kind.title()} Section Assignments"):
                name = _first_text(row, (kind.title(), f"{kind.title()}Name", "Name"))
                section_keys = ("AnalSect", "Section", "CableSect", "AreaSect")
                section = _first_text(row, section_keys)
                # "None" is SAP's explicit, valid unassigned-area property.
                # Preserve it; absent rows/fields remain incomplete reads.
                if kind == "area" and not section and any(
                    _normalize_key(key) in {_normalize_key(k) for k in section_keys}
                    and str(value).strip() == "None" for key, value in row.items()
                ):
                    section = "None"
                if name and section:
                    assignments[name] = section
            return assignments
        return self.read(("assignments", kind), load, kind=kind, name="sections", default={})

    def section_name(self, kind, name):
        if self.object_names is not None:
            operation = "GetSection" if kind == "frame" else "GetProperty"
            args = () if kind == "frame" else ("",)
            section = self.read(("section_name", kind, name), lambda: _text(self.api(kind, name, operation, *args)[0]), kind=kind, name=name, default="")
        else:
            section = self.assignments(kind).get(name, "")
        if not section:
            self.issue(kind, name, "missing section assignment")
        return section

    def api(self, kind, name, operation, *args):
        api = getattr(self.model, {"point": "PointObj", "restraint": "PointObj", "frame": "FrameObj", "cable": "CableObj", "area": "AreaObj"}[kind])
        result = getattr(api, operation)(name, *args)
        if com_ret(result, context=f"{kind}.{operation}({name})") != 0:
            raise ValueError(f"{operation} failed (return code {result[-1] if isinstance(result, (list, tuple)) else result})")
        return result

    def groups(self, kind, name):
        def load():
            args = () if kind == "point" else (0, [])
            result = self.api(kind, name, "GetGroupAssign", *args)
            return tuple(g for g in (result[1] or ()) if g and g != "ALL" and not str(g).startswith("~"))
        return self.read(("groups", kind, name), load, kind=kind, name=name, default=())

    def local_axis(self, kind, name):
        def load():
            value = float(self.api(kind, name, "GetLocalAxes", 0.0, False)[0])
            if not math.isfinite(value):
                raise ValueError("local axis angle must be finite")
            return value
        return self.read(("axis", kind, name), load, kind=kind, name=name, default=0.0)

    def material_override(self, name):
        return self.read(("material", name), lambda: _text(self.api("frame", name, "GetMaterialOverwrite")[0]), kind="frame", name=name, default="")

    def coordinate_axes(self, kind, name):
        """Columns of CSI's local-to-global matrix are the local unit vectors."""
        def load():
            from ._axes import validate_basis
            result = self.api(kind, name, "GetTransformationMatrix", [0.0] * 9, True)
            values = result[0]
            if len(values) != 9:
                raise ValueError("Expected nine direction cosines")
            return validate_basis(tuple(tuple(values[row * 3 + column] for row in range(3)) for column in range(3)))
        return self.read(("coordinate_axes", kind, name), load, kind=kind, name=name)

    def restraint(self, name):
        def load():
            values = self.api("restraint", name, "GetRestraint")[0]
            if len(values) != 6 or any(value not in (True, False, 0, 1) for value in values):
                raise ValueError("expected six boolean restraint values")
            return tuple(bool(value) for value in values)
        return self.read(("restraint", name), load, kind="restraint", name=name)

    def frame_section(self, name, loader):
        def load():
            info = loader()
            if info[0] == "Unknown":
                self.issue("section", name, "section profile unavailable or unsupported", object_kind="frame")
            return info
        return self.read(("section", "frame", name), load, kind="section", name=name, default=("Unknown", {}, ""), object_kind="frame")

    def cable_section(self, name):
        def load():
            # Visualization only needs these properties; avoid unrelated modifiers.
            result = self.model.PropCable.GetProp(name)
            if com_ret(result, context=f"PropCable.GetProp({name})") != 0:
                raise ValueError("cable section property read failed")
            area = float(result[1]) * self.unit_scale ** 2
            if not math.isfinite(area) or area < 0:
                raise ValueError("cable section area must be finite and nonnegative")
            if area == 0:
                self.issue("section", name, "zero cable area; solid geometry unavailable", object_kind="cable")
            diameter = 2 * math.sqrt(area / math.pi) if area > 0 else 0.0
            return (_text(result[0]), area, diameter)
        return self.read(("section", "cable", name), load, kind="section", name=name, default=("", 0.0, 0.0), object_kind="cable")
