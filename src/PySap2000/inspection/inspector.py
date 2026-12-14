"""A selective, operation-local inspection of one running SAP2000 model."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from typing import Optional, Union

from ..com_helper import read_name_list, valid_name, valid_numbers
from ..contracts import model_operation
from ..exceptions import COMError
from ..global_parameters import UnitConversion, Units, UnitSystem
from ..structure_core import Point
from . import reads
from .geometry import AREA_CHECKS, FRAME_CHECKS, check_geometry
from .loading import check_loading
from .properties import check_properties
from .topology import GRAPH, SUPPORTS, check_topology
from .types import (
    LOAD_CHECKS,
    PROPERTY_CHECKS,
    SPATIAL_CHECKS,
    Assessment,
    Check,
    Finding,
    Gap,
    InspectionResult,
)

_POINT_CHECKS = (Check.COINCIDENT_POINTS, Check.NO_POINT_RESTRAINTS, *GRAPH)
_CONNECTIVITY = Check.INCOMPLETE_CONNECTIVITY


class ModelInspector:
    """Each call reads fresh data. Combine related checks in inspect() to share reads.

    Results are candidate observations, never an approval or a recommendation to edit.
    All distance inputs and evidence are mm; area evidence is mm². Scope failures raise.
    Individual native failures are recorded on every dependent assessment.
    """

    def __init__(self, model, *, scope: str = "all", group: Optional[str] = None):
        if scope not in ("all", "group", "selection"):
            raise ValueError(f"Unknown inspection scope: {scope}")
        if (scope == "group" and not valid_name(group)) or (scope != "group" and group is not None):
            raise ValueError("A nonblank group is required only for group scope")
        self.model = model
        self.scope = scope
        self.group = group

    @model_operation(read_only=True, calculations=("geometry", "topology"))
    def inspect(
        self,
        checks: Optional[Union[Check, Iterable[Check]]] = None,
        *,
        tolerance_mm: float = 1.0,
        min_frame_length_mm: float = 10.0,
        pair_budget: int = 100_000,
        source_units: Optional[UnitSystem] = None,
    ) -> InspectionResult:
        """None selects spatial checks; pass Check for all checks; [] resolves the direct scope only.

        source_units is an already observed present-unit enum, not a target system.
        Leave it unset to read present units only for dimensional data. Do not
        change units, selection or the model during an inspection.
        """
        if (
            not valid_numbers(tolerance_mm, min_frame_length_mm)
            or min(tolerance_mm, min_frame_length_mm) <= 0
        ):
            raise ValueError("Inspection lengths must be finite positive millimetres")
        if type(pair_budget) is not int or pair_budget < 1:
            raise ValueError("pair_budget must be a positive integer")
        if isinstance(checks, str):
            checks = (Check(checks),)
        selected = SPATIAL_CHECKS if checks is None else {Check(c) for c in checks}
        run = _Run(self.model, self.scope, self.group, selected)
        run.source_units = source_units
        if selected & SPATIAL_CHECKS:
            run.read_edges()
            xyz = run.read_coordinates()
            check_geometry(run, xyz, tolerance_mm, min_frame_length_mm, pair_budget)
            check_topology(run, run.read_supports())
        if selected & PROPERTY_CHECKS:
            check_properties(run)
        if selected & LOAD_CHECKS:
            check_loading(run)
        return run.result

    @model_operation(read_only=True, calculations=("geometry",))
    def find_coincident_points(self, *, tolerance_mm: float = 1.0, pair_budget: int = 100_000) -> Assessment:
        key = Check.COINCIDENT_POINTS
        return self.inspect([key], tolerance_mm=tolerance_mm, pair_budget=pair_budget).checks[key]

    @model_operation(read_only=True, calculations=("geometry",))
    def find_overlapping_frames(self, *, tolerance_mm: float = 1.0, pair_budget: int = 100_000) -> Assessment:
        key = Check.OVERLAPPING_FRAMES
        return self.inspect([key], tolerance_mm=tolerance_mm, pair_budget=pair_budget).checks[key]

    @model_operation(read_only=True, calculations=("geometry",))
    def find_short_frames(self, *, min_length_mm: float = 10.0) -> Assessment:
        key = Check.SHORT_FRAMES
        return self.inspect([key], min_frame_length_mm=min_length_mm).checks[key]

    @model_operation(read_only=True, calculations=("topology",))
    def find_isolated_points(self) -> Assessment:
        key = Check.ISOLATED_POINTS
        return self.inspect([key]).checks[key]


class _Run:
    """Mutable scratch space lives for one call only. Results retain no model proxy."""

    def __init__(self, model, scope, group, selected):
        self.model = model
        self.local = scope != "all"
        self.inventory = {
            k: set(read_name_list(model, k.title() + "Obj")) for k in ("point", "frame", "area")
        }
        self.targets = {k: set() if self.local else names.copy() for k, names in self.inventory.items()}
        unsupported = []
        if self.local:
            if group is not None and group not in read_name_list(model, "GroupDef"):
                raise ValueError(f"Unknown group: {group}")
            for kind, name in reads.read_scope_members(model, group=group):
                if kind not in self.targets:
                    unsupported.append(f"Unsupported scoped object: {kind} {name}")
                elif name not in self.inventory[kind]:
                    raise ValueError(f"Unknown {kind} in {scope}: {name}")
                else:
                    self.targets[kind].add(name)
        if not any(self.targets.values()):
            raise ValueError(f"Empty {scope} scope: no point, frame or area objects.")
        self.checks = {key: Assessment() for key in Check if key in selected}
        self.result = InspectionResult(
            {k: tuple(sorted(v)) for k, v in self.targets.items()}, self.checks, tuple(sorted(unsupported))
        )
        for reason in self.result.unsupported:
            self.gap(self.checks, reason)
        self.edges = {}
        self.graph_complete = True

    def wants(self, *keys):
        return any(key in self.checks for key in keys)

    def assessed(self, key, count=1):
        if key in self.checks:
            self.checks[key].assessed_count += count

    def found(self, key, kind, names, **evidence):
        if key in self.checks:
            self.checks[key].findings.append(Finding(kind, tuple(names), evidence))

    def gap(self, keys, reason):
        gap = reason if isinstance(reason, Gap) else Gap(reason)
        for key in set(keys).intersection(self.checks):
            self.checks[key].gaps.append(gap)

    def read(self, keys, label, getter, *args):
        try:
            return getter(self.model, *args)
        except reads.UnsupportedDefinition as exc:
            self.gap(keys, f"{label}: {exc}")
            return None
        except COMError as exc:
            self.gap(keys, Gap.from_error(label, exc))
            return None

    def read_edges(self):
        graph = self.wants(*GRAPH)
        expand = self.local and self.wants(*_POINT_CHECKS)
        kinds = {
            "frame": (*FRAME_CHECKS, Check.MISSING_ENDPOINTS, _CONNECTIVITY),
            "area": (*AREA_CHECKS, _CONNECTIVITY),
        }
        if graph or (not self.local and self.wants(_CONNECTIVITY)):
            for kind in ("cable", "link", "solid", "tendon"):
                api = kind.title() + "Obj"
                keys = GRAPH if self.local else (*GRAPH, _CONNECTIVITY)
                names = self.read(keys, api, read_name_list, api)
                if names is None:
                    self.graph_complete = False
                elif names and kind in ("solid", "tendon"):
                    self.gap(keys, f"Unsupported {kind} connectivity ({len(names)}).")
                    self.graph_complete = False
                elif names:
                    self.inventory[kind] = set(names)
                    self.targets[kind] = set() if self.local else set(names)
                    kinds[kind] = (_CONNECTIVITY,)
        for kind, keys in kinds.items():
            if not (graph or expand or self.wants(*keys)):
                continue
            names = self.inventory[kind] if graph else self.targets[kind]
            for name in sorted(names):
                scoped = name in self.targets[kind]
                affected = (*GRAPH, *(keys if scoped else ()), *(_POINT_CHECKS if scoped and expand else ()))
                pts = self.read(affected, f"{kind} {name} connectivity", reads.read_connectivity, kind, name)
                if pts is None:
                    self.graph_complete = False
                    continue
                self.edges[kind, name] = pts
                missing = sorted(set(pts) - self.inventory["point"])
                incomplete = bool(missing) or (kind == "area" and len(set(pts)) < 3)
                if incomplete:
                    self.graph_complete = False
                    self.gap(GRAPH, f"Incomplete connectivity: {kind} {name}")
                if not scoped:
                    continue
                self.assessed(_CONNECTIVITY)
                if incomplete:
                    self.found(
                        _CONNECTIVITY, kind, [name], missing_points=missing, distinct_vertices=len(set(pts))
                    )
                if kind == "frame":
                    self.assessed(Check.MISSING_ENDPOINTS)
                    if missing:
                        self.found(Check.MISSING_ENDPOINTS, kind, [name], missing_points=missing)
                if missing and expand:
                    self.gap(_POINT_CHECKS, f"Missing scoped vertices: {kind} {name}")
                self.targets["point"].update(p for p in pts if p in self.inventory["point"])

    @property
    def conversion(self):
        if self.source_units is None:
            self.source_units = Units.get_present_units(self.model)
        return UnitConversion.from_units(self.source_units)

    def read_coordinates(self):
        # Track all consumers per joint: a failed coordinate affects incident frames/areas,
        # not just the coincidence check, even when that check was not requested.
        needed = defaultdict(set)
        if self.wants(Check.COINCIDENT_POINTS):
            for name in self.targets["point"]:
                needed[name].add(Check.COINCIDENT_POINTS)
        for (kind, name), pts in self.edges.items():
            if name not in self.targets[kind] or kind not in ("frame", "area"):
                continue
            keys = FRAME_CHECKS if kind == "frame" else (Check.DEGENERATE_AREAS,)
            if not self.wants(*keys) or (kind == "area" and len(pts) < 3):
                continue
            if not all(p in self.inventory["point"] for p in pts):
                self.gap(keys, f"{kind} {name}: unavailable vertex coordinates.")
                continue
            for point in pts:
                needed[point].update(keys)
        if not needed:
            return {}
        mm = self.conversion.length_m * 1000
        xyz = {}
        for name in sorted(needed):
            point = self.read(needed[name], f"Point {name} coordinates", Point.get_basic, name)
            if point is not None:
                coords = (point.x * mm, point.y * mm, point.z * mm)
                if valid_numbers(*coords):
                    xyz[name] = coords
                else:
                    self.gap(needed[name], f"Point {name}: coordinate overflow in mm.")
        return xyz

    def read_supports(self):
        supports = {}
        if self.wants(*SUPPORTS):
            for name in sorted(self.targets["point"]):
                flags = self.read(SUPPORTS, f"Point {name} restraints", reads.read_point_restraints, name)
                if flags is not None:
                    supports[name] = flags
        return supports
