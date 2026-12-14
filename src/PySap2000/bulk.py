"""Bulk model operations using the SDK's validated native readers.

Assignment dictionaries preserve input order. A single ID is one object,
None requests the whole model, and an empty iterable makes no native calls.
Use max_objects to reject excessive fan-out before the first per-object call.
Display units must remain fixed during each operation.

Load and result readers query an existing SAP2000 group, defaulting to ALL.
Their names are local row filters. An unmatched filter does not establish
whether the object exists. max_rows checks the cumulative number of native
rows before filtering and raises instead of truncating. SAP2000 and the SDK
materialize a group response before this check. Choose a smaller group or
fewer output cases to reduce peak memory. No rows survive between calls.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Iterable, Literal, Optional, Union

from . import loads
from ._mutation import invalidate_table_metadata
from ._names import normalize_names
from .com_helper import boolean, execute_verified_write, native_return_code, required_scalar
from .contracts import model_operation
from .database_tables import DatabaseTables, TABLE_KEYS
from .exceptions import COMError
from .frame import (
    FrameModifierData, FrameReleaseData, get_frame_modifiers, get_frame_release,
)
from .frame.property import get_frame_assignment_name
from .point import get_point_restraint
from .results import (
    FrameForceResult, ItemTypeElm, JointDisplResult, get_frame_force, get_joint_displ,
    result_read_scope,
)
from .structure_core import Frame, Point
from .utils.validation import validate_count, validate_object_name, validate_vector

__all__ = [
    "AssignmentBatch", "BulkResults", "read_frame_releases", "read_frame_modifiers",
    "read_point_restraints", "read_point_loads", "read_frame_loads", "read_area_loads",
    "read_results", "read_point_displacements", "read_frame_forces",
    "set_frame_sections", "set_point_restraints",
]

_Name = Union[str, int]
_Names = Optional[Union[_Name, Iterable[_Name]]]
_Kinds = Optional[Union[str, Iterable[str]]]
_Restraint = tuple[bool, bool, bool, bool, bool, bool]


def _targets(model, names, get_names, max_objects):
    if max_objects is not None:
        validate_count(max_objects, "max_objects", allow_zero=True)
    targets = get_names(model) if names is None else normalize_names(names)
    if max_objects is not None and len(targets) > max_objects:
        raise ValueError(f"{len(targets)} objects exceed max_objects={max_objects}")
    return targets


@model_operation(read_only=True)
def read_frame_releases(
    model, names: _Names = None, *, max_objects: Optional[int] = None,
) -> dict[str, FrameReleaseData]:
    """Read both ends, including partial fixity omitted by the general release table.

    Uses one validated GetReleases per distinct frame plus a name query for None.
    """
    targets = _targets(model, names, Frame.get_name_list, max_objects)
    return {name: get_frame_release(model, name) for name in targets}


@model_operation(read_only=True)
def read_frame_modifiers(
    model, names: _Names = None, *, max_objects: Optional[int] = None,
) -> dict[str, FrameModifierData]:
    """Use one native read per frame for full precision and explicit defaults.

    This avoids inferring unit modifiers from absent display-table rows.
    """
    targets = _targets(model, names, Frame.get_name_list, max_objects)
    return {name: get_frame_modifiers(model, name) for name in targets}


def _restraint_rows(model, targets):
    fields = ["Joint", "U1", "U2", "U3", "R1", "R2", "R3"]
    key = TABLE_KEYS.JOINT_RESTRAINTS
    table = DatabaseTables.get_table_for_display(model, key, fields, required=True)
    details = {"operation": "DatabaseTables.GetTableForDisplayArray", "table_key": key,
               "native_return_code": 0, "malformed": True}
    if not set(fields).issubset(table.field_keys):
        raise COMError("Missing restraint columns", details=details)
    flags = {"yes": True, "no": False}
    wanted = set(targets)
    rows = {}
    for name, *values in table.iter_rows(fields):
        if not name.strip() or name in rows:
            raise COMError("Invalid or duplicate joint", details={**details, "object": name})
        if name in wanted:
            try:
                rows[name] = tuple(flags[value.strip().lower()] for value in values)
            except KeyError as exc:
                raise COMError("Invalid restraint flag", details={**details, "object": name}) from exc
    return rows


@model_operation(read_only=True)
def read_point_restraints(
    model, names: _Names = None, *, source: Literal["native", "table"] = "native",
    max_objects: Optional[int] = None,
) -> dict[str, _Restraint]:
    """Read six restraint flags in U1, U2, U3, R1, R2, R3 order.

    The native path reads each point once. For dense assignments use
    source="table" to project the Joint Restraint Assignments table (Yes/No).
    Missing joints in a successful sparse table are read individually. An
    unavailable, malformed or failed table raises without retrying the read.
    """
    if source not in ("native", "table"):
        raise ValueError("source must be 'native' or 'table'")
    targets = _targets(model, names, Point.get_name_list, max_objects)
    rows = _restraint_rows(model, targets) if targets and source == "table" else {}
    return {name: rows[name] if name in rows else get_point_restraint(model, name) for name in targets}


_POINT_LOADS = {"force": loads.get_point_load_force, "displ": loads.get_point_load_displ}
_FRAME_LOADS = {"distributed": loads.get_frame_load_distributed, "point": loads.get_frame_load_point}
_AREA_LOADS = {
    "gravity": loads.get_area_load_gravity,
    "uniform": loads.get_area_load_uniform,
    "surface_pressure": loads.get_area_load_surface_pressure,
    "temperature": loads.get_area_load_temperature,
    "pore_pressure": loads.get_area_load_pore_pressure,
    "strain": loads.get_area_load_strain,
    "rotate": loads.get_area_load_rotate,
    "uniform_to_frame": loads.get_area_load_uniform_to_frame,
    "wind_pressure": loads.get_area_load_wind_pressure,
}
_AreaLoad = Union[
    loads.AreaLoadGravity, loads.AreaLoadUniform, loads.AreaLoadSurfacePressure,
    loads.AreaLoadTemperature, loads.AreaLoadPorePressure, loads.AreaLoadStrain,
    loads.AreaLoadRotate, loads.AreaLoadUniformToFrame, loads.AreaLoadWindPressure,
]


def _filter(names):
    return None if names is None else set(normalize_names(names))


class _GroupRead:
    """Track one cumulative row budget shared by all requested kinds."""

    def __init__(self, model, group, max_rows):
        self.model = model
        self.group = validate_object_name(group)
        self.limit = None if max_rows is None else validate_count(max_rows, "max_rows", allow_zero=True)
        self.count = 0

    def rows(self, reader, scope, name_field, wanted):
        if wanted is not None and not wanted:
            return []
        rows = reader(self.model, self.group, scope)
        self.count += len(rows)
        if self.limit is not None and self.count > self.limit:
            raise ValueError(f"{self.count} native group rows exceed max_rows={self.limit}")
        if wanted is None:
            return rows
        return [row for row in rows if getattr(row, name_field) in wanted]


def _loads(model, names, group, kinds, max_rows, readers, scope, name_field):
    query = _GroupRead(model, group, max_rows)
    wanted = _filter(names)
    selected = list(readers) if kinds is None else normalize_names(kinds)
    for kind in selected:
        if kind not in readers:
            raise ValueError(f"Unknown load kind {kind!r}. Expected one of {list(readers)}")
    if len(selected) == 1:
        return query.rows(readers[selected[0]], scope, name_field, wanted)
    rows = []
    for kind in selected:
        rows.extend(query.rows(readers[kind], scope, name_field, wanted))
    return rows


@model_operation(read_only=True)
def read_point_loads(
    model, names: _Names = None, *, group: str = "ALL", kinds: _Kinds = None,
    max_rows: Optional[int] = None,
) -> list[Union[loads.PointLoadForceData, loads.PointLoadDisplData]]:
    """Read force and displ (ground displacement) loads, one group call per kind."""
    return _loads(model, names, group, kinds, max_rows, _POINT_LOADS,
                  loads.PointLoadItemType.GROUP, "point_name")


@model_operation(read_only=True)
def read_frame_loads(
    model, names: _Names = None, *, group: str = "ALL", kinds: _Kinds = None,
    max_rows: Optional[int] = None,
) -> list[Union[loads.FrameLoadDistributedData, loads.FrameLoadPointData]]:
    """Read distributed and point loads with native absolute station distances."""
    return _loads(model, names, group, kinds, max_rows, _FRAME_LOADS,
                  loads.FrameLoadItemType.GROUP, "frame_name")


@model_operation(read_only=True)
def read_area_loads(
    model, names: _Names = None, *, group: str = "ALL", kinds: _Kinds = None,
    max_rows: Optional[int] = None,
) -> list[_AreaLoad]:
    """Read one group per kind, preserving native order within each kind.

    Supported kinds are gravity, uniform, surface_pressure, temperature,
    pore_pressure, strain, rotate, uniform_to_frame and wind_pressure.
    Omitting kinds requests all nine.
    """
    return _loads(model, names, group, kinds, max_rows, _AREA_LOADS,
                  loads.AreaLoadItemType.GROUP, "area_name")


@dataclass(frozen=True)
class BulkResults:
    """Full native result rows including element, station, step and unit metadata."""

    point_displacements: list[JointDisplResult]
    frame_forces: list[FrameForceResult]


@model_operation(read_only=True)
def read_results(
    model, *, points: _Names = None, frames: _Names = None, group: str = "ALL",
    load_cases: _Names = None, load_combos: _Names = None, max_rows: Optional[int] = None,
) -> BulkResults:
    """Read related analysis results in one restoring result_read_scope.

    Omit both load filters to inherit the current output selection. Supplying
    either replaces both for the duration of the read. Pass points=[] or
    frames=[] to skip the corresponding query. Results must exist already.
    No analysis is run and neither display units nor object selections change.
    """
    query = _GroupRead(model, group, max_rows)
    point_names, frame_names = _filter(points), _filter(frames)
    cases = None if load_cases is None else normalize_names(load_cases)
    combos = None if load_combos is None else normalize_names(load_combos)
    if (point_names == set() and frame_names == set()) or (
        (cases is not None or combos is not None) and not cases and not combos
    ):
        return BulkResults([], [])
    with result_read_scope(model, load_cases=cases, load_combos=combos):
        return BulkResults(
            query.rows(get_joint_displ, ItemTypeElm.GROUP_ELM, "obj", point_names),
            query.rows(get_frame_force, ItemTypeElm.GROUP_ELM, "obj", frame_names),
        )


@model_operation(read_only=True)
def read_point_displacements(
    model, names: _Names = None, *, group: str = "ALL", load_cases: _Names = None,
    load_combos: _Names = None, max_rows: Optional[int] = None,
) -> list[JointDisplResult]:
    """Read one displacement group, optionally filtering by point name."""
    return read_results(model, points=names, frames=[], group=group, load_cases=load_cases,
                        load_combos=load_combos, max_rows=max_rows).point_displacements


@model_operation(read_only=True)
def read_frame_forces(
    model, names: _Names = None, *, group: str = "ALL", load_cases: _Names = None,
    load_combos: _Names = None, max_rows: Optional[int] = None,
) -> list[FrameForceResult]:
    """Read one force group, optionally filtering by frame name."""
    return read_results(model, frames=names, points=[], group=group, load_cases=load_cases,
                        load_combos=load_combos, max_rows=max_rows).frame_forces


@dataclass(frozen=True)
class AssignmentBatch:
    """Only verified writes appear in completed_objects, in mapping order.

    After a COM failure inspect exc.batch_result together with exc.details.
    An attempted but unverified object may already have changed in SAP2000.
    Reconcile the model before any further edits. No rollback or retry occurs.
    """

    operation: str
    completed_objects: tuple[str, ...] = ()
    failed_object: Optional[str] = None
    remaining_objects: tuple[str, ...] = ()
    verification_status: str = "verified"

    @property
    def attempted(self) -> int:
        return len(self.completed_objects) + int(self.failed_object is not None)

    @property
    def success(self) -> bool:
        return self.verification_status == "verified"

    @property
    def partial_success(self) -> bool:
        return not self.success and bool(self.completed_objects)

    def to_dict(self) -> dict:
        return {
            "operation": self.operation,
            "attempted": self.attempted,
            "completed_objects": list(self.completed_objects),
            "failed_object": self.failed_object,
            "remaining_objects": list(self.remaining_objects),
            "verification_status": self.verification_status,
            "success": self.success,
            "partial_success": self.partial_success,
        }


def _prepare(assignments, validate, max_objects):
    if not isinstance(assignments, Mapping):
        raise TypeError("assignments must be a mapping from object name to value")
    if max_objects is not None:
        validate_count(max_objects, "max_objects", allow_zero=True)
        if len(assignments) > max_objects:
            raise ValueError(f"{len(assignments)} assignments exceed max_objects={max_objects}")
    jobs = {}
    for key, value in assignments.items():
        name = validate_object_name(key)
        if name in jobs:
            raise ValueError(f"Duplicate assignment for {name!r}")
        jobs[name] = validate(value)
    return jobs


def _require_names(kind, requested, existing):
    missing = set(requested).difference(existing)
    if missing:
        raise ValueError(f"Unknown {kind} names: {sorted(missing)}")


def _assign(model, jobs, *, kind, operation, verification, write, readback):
    if not jobs:
        return AssignmentBatch(operation)
    try:
        if required_scalar("GetModelIsLocked", "model", lambda: model.GetModelIsLocked(), boolean):
            raise COMError("Cannot edit a locked model", details={"operation": "GetModelIsLocked"})
        if kind == "frame":
            _require_names(kind, jobs, Frame.get_name_list(model))
            _require_names("section", jobs.values(), Frame.get_section_name_list(model))
        else:
            _require_names(kind, jobs, Point.get_name_list(model))
    except COMError as exc:
        exc.batch_result = AssignmentBatch(operation, remaining_objects=tuple(jobs),
                                            verification_status="preflight_failed")
        exc.details.update(write_completed=False, side_effects_possible=False)
        raise

    for index, (name, value) in enumerate(jobs.items()):
        invalidate_table_metadata(model)
        try:
            # Keep the raw return code so missing status and native -1 remain
            # distinct in both strict modes. Copy the prefix only on failure.
            raw = execute_verified_write(
                lambda: write(model, name, value), lambda: readback(model, name),
                operation=operation, verification_operation=verification,
                object_type=kind, object_name=name, expected=value,
            )
            code = native_return_code(raw)
            if code != 0:
                raise COMError("Assignment failed. Check model state before retrying", details={
                    "operation": operation, "context": operation, "object_type": kind,
                    "object": name, "native_return_code": code, "malformed": code is None,
                    "return_code": -1 if code is None else code, "write_completed": "unknown",
                    "verification_status": "not_verified",
                })
        except COMError as exc:
            names = tuple(jobs)
            report = AssignmentBatch(operation, names[:index], name, names[index + 1:],
                                     exc.details.get("verification_status", "not_verified"))
            exc.batch_result = report
            exc.details.update(expected=value, completed_objects=list(report.completed_objects),
                               failed_index=index, partial_success=report.partial_success,
                               retryable=False, side_effects_possible=True)
            raise
    return AssignmentBatch(operation, completed_objects=tuple(jobs))


@model_operation(read_only=False)
def set_frame_sections(
    model, assignments: Mapping[_Name, _Name], *, max_objects: Optional[int] = None,
) -> AssignmentBatch:
    """Assign existing frame properties, verifying each before advancing.

    Supply a frame-to-section mapping. This uses SAP2000's default variation
    parameters. Verification checks the assigned property name only. All
    names and the model lock are checked before writing. On a native failure
    COMError.batch_result identifies the verified prefix and unattempted tail.
    """
    jobs = _prepare(assignments, validate_object_name, max_objects)
    return _assign(
        model, jobs, kind="frame", operation="FrameObj.SetSection", verification="FrameObj.GetSection",
        write=lambda m, name, value: m.FrameObj.SetSection(name, value, 0),
        readback=get_frame_assignment_name,
    )


@model_operation(read_only=False)
def set_point_restraints(
    model, assignments: Mapping[_Name, Iterable[bool]], *, max_objects: Optional[int] = None,
) -> AssignmentBatch:
    """Assign and verify six booleans per point in U1, U2, U3, R1, R2, R3 order.

    Inputs, target existence and model lock are checked before writing.
    Failure stops the batch. See AssignmentBatch for reconciliation.
    """
    jobs = _prepare(assignments, lambda flags: tuple(validate_vector(
        flags, 6, "restraints", boolean=True,
    )), max_objects)
    return _assign(
        model, jobs, kind="point", operation="PointObj.SetRestraint", verification="PointObj.GetRestraint",
        write=lambda m, name, flags: m.PointObj.SetRestraint(name, list(flags), 0),
        readback=get_point_restraint,
    )
