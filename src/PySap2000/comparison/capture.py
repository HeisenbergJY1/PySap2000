"""Build a detached snapshot from validated inventories and normalized records."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from copy import deepcopy
from typing import Callable, Optional

from ..com_helper import read_name_list, required_fields, valid_name, valid_numbers
from ..contracts import model_operation
from ..global_parameters import UnitConversion, Units
from ..inspection import reads
from ..structure_core import Point

OBJECTS = ("point", "frame", "area")
DEFINITIONS = ("frame_section", "area_section", "material")
LOADS = ("load_pattern", "load_case", "load_combination")
DOMAINS = {
    **dict.fromkeys(OBJECTS, "geometry"),
    **dict.fromkeys(DEFINITIONS, "definitions"),
    **dict.fromkeys(LOADS, "load_definitions"),
}


def build_snapshot(
    inventory: Mapping[str, Iterable[str]],
    read_record: Callable[[str, str], dict],
    *,
    units: Mapping[str, str],
    lineage: Optional[str] = None,
    include_assignments: bool = False,
) -> dict:
    """Read each identity once. The callback supplies a normalized, named record or raises.

    Inventories must be exhaustive for each supplied category. Omit unrequested
    categories instead of substituting empty lists. Lineage is an opaque stable
    source ID; leave it unset when a shared source cannot be established.
    """
    if not units or (lineage is not None and not valid_name(lineage)):
        raise ValueError("Expected snapshot units and an optional nonblank lineage")
    names = {}
    for kind, values in inventory.items():
        values = [values] if isinstance(values, str) else list(values)
        if kind not in DOMAINS or not all(map(valid_name, values)) or len(set(values)) != len(values):
            raise ValueError(f"Invalid {kind} inventory")
        names[kind] = sorted(values)
    records = {kind: {} for kind in names}
    coverage = {
        domain: "not_requested" for domain in ("geometry", "definitions", "load_definitions", "assignments")
    }
    for kind in names:
        coverage[DOMAINS[kind]] = "complete"
    counts = {kind: len(items) for kind, items in names.items()}
    if include_assignments:
        coverage["assignments"] = "complete"
        counts["load_assignments"] = 0
    for kind in DOMAINS:
        for name in names.get(kind, ()):
            row = deepcopy(read_record(kind, name))
            if row.pop("name", None) != name or row.get("exists", True) is not True:
                raise ValueError("Object identity changed during collection.")
            row.pop("status", None)
            row.pop("selected", None)
            if kind == "point" and not valid_numbers(*(row.get(k) for k in "xyz")):
                raise ValueError(f"Invalid coordinates for {name}")
            if kind == "load_case" and not row.get("definition_complete"):
                coverage["load_definitions"] = "partial"
            if kind in ("frame", "area"):
                refs = row["points"] if kind == "area" else [row["start_point"], row["end_point"]]
                if len(refs) < (3 if kind == "area" else 2) or any(
                    n not in records.get("point", {}) for n in refs
                ):
                    raise ValueError(f"Incomplete {kind} connectivity for {name}.")
            if kind == "area" and "groups" in row:
                row["groups"] = sorted(row["groups"])
            if include_assignments and kind in OBJECTS:
                counts["load_assignments"] += len(row["loads"])
            records[kind][name] = row
    return {
        "lineage": lineage,
        "units": dict(units),
        "coverage": coverage,
        "counts": counts,
        "records": records,
        "results": {},
        "warnings": [],
    }


@model_operation(read_only=True)
def capture_snapshot(model, *, lineage: Optional[str] = None) -> dict:
    """Strict global-mm snapshot of joints, members and areas, not a model backup.

    Includes GUIDs, restraints, connectivity, releases and direct assignments.
    Does not read results, change selection, switch units or perform analysis.
    """
    source = Units.get_present_units(model)
    mm = UnitConversion.from_units(source).length_m * 1000
    inventory = {kind: read_name_list(model, kind.title() + "Obj") for kind in OBJECTS}

    def record(kind, name):
        api = kind.title() + "Obj"
        args = (name, "") if kind == "area" else (name,)
        (guid,) = required_fields(
            api + ".GetGUID", name, lambda: getattr(model, api).GetGUID(*args), 1, validate=valid_name
        )
        row = {"name": name, "guid": guid}
        if kind == "point":
            point = Point.get_basic(model, name)
            row.update(
                x=point.x * mm,
                y=point.y * mm,
                z=point.z * mm,
                coordinate_system="Global",
                restraints=list(reads.read_point_restraints(model, name)),
            )
        elif kind == "frame":
            start, end = reads.read_connectivity(model, kind, name)
            section, auto_list = reads.read_assignment(model, kind, name)
            i, j = reads.read_frame_releases(model, name)
            row.update(
                start_point=start,
                end_point=end,
                section=section,
                auto_select=auto_list,
                release_i=list(i),
                release_j=list(j),
            )
        else:
            row.update(
                points=list(reads.read_connectivity(model, kind, name)),
                section=reads.read_assignment(model, kind, name)[0],
            )
        return row

    snapshot = build_snapshot(inventory, record, units={"length": "mm"}, lineage=lineage)
    if Units.get_present_units(model) != source:
        raise ValueError("Present units changed during snapshot collection.")
    return snapshot
