"""Read one object's complete load family before and after a single native write."""

from dataclasses import fields
from numbers import Integral

from .._mutation import invalidate_table_metadata
from ..com_helper import execute_verified_write, native_return_code
from ..exceptions import COMError
from ..utils.validation import validate_coordinate, validate_object_name


_NO_END = object()


def validate_load_direction(direction: int, csys: str, *, point: bool = False) -> None:
    """Check the direction and coordinate system before previewing or writing a load."""
    if isinstance(direction, bool) or not isinstance(direction, Integral) or direction not in range(1, 12):
        raise ValueError("Invalid load direction")
    if point and direction in (7, 8, 9, 11):
        raise ValueError("Projected directions are unsupported for concentrated frame loads")
    if not isinstance(csys, str) or not csys.strip():
        raise ValueError("Expected a coordinate system name")
    validate_object_name(csys)
    axes = csys.casefold()
    if (direction <= 3) != (axes == "local") or (direction >= 10 and axes != "global"):
        raise ValueError("Load direction and coordinate system do not match")


def validate_frame_load(load_type: int, direction: int, csys: str, rel_dist: bool,
                        start: float, end=_NO_END) -> None:
    """Check frame load options. Omit end for a concentrated load."""
    validate_load_direction(direction, csys, point=end is _NO_END)
    if isinstance(load_type, bool) or not isinstance(load_type, Integral) or load_type not in (1, 2):
        raise ValueError("Expected a force or moment")
    if not isinstance(rel_dist, bool):
        raise TypeError("rel_dist must be boolean")
    for distance in (start,) if end is _NO_END else (start, end):
        validate_coordinate(distance, "distance")
        if distance < 0 or (rel_dist and distance > 1):
            raise ValueError("Invalid load distance")
    if end is not _NO_END and start > end:
        raise ValueError("Start distance exceeds end distance")


def validate_surface_pressure(face: int, pattern_name: str) -> None:
    """Check the face number and optional joint pattern name."""
    if isinstance(face, bool) or not isinstance(face, Integral) or face < -2 or face == 0:
        raise ValueError("Expected face -1, -2 or a positive edge number")
    if not isinstance(pattern_name, str):
        raise TypeError("Expected a joint pattern name")
    if pattern_name:
        validate_object_name(pattern_name)


def check_distribution(dist_type):
    if isinstance(dist_type, bool) or not isinstance(dist_type, Integral) or dist_type not in (1, 2):
        raise ValueError("Expected one-way or two-way load distribution")


def _key(row):
    # Sort complete records to preserve duplicate assignments even if SAP2000
    # changes row order. Only coordinate-system labels are case insensitive.
    return tuple(row.csys.casefold() if field.name == "csys" else getattr(row, field.name)
                 for field in fields(row))


def verified_load(model, item_type, replace, operation, expected, reader, write):
    """Require exactly one added row, or one replacement for this pattern."""
    if isinstance(item_type, bool) or not isinstance(item_type, Integral) or item_type != 0:
        raise ValueError("Verified loads require a single object. Use bulk for multiple objects.")
    if not isinstance(replace, bool):
        raise TypeError("replace must be boolean")
    kind = operation.split("Obj.")[0].lower()
    name_field = kind + "_name"
    name = validate_object_name(getattr(expected, name_field))
    if not isinstance(expected.load_pattern, str):
        raise TypeError("Expected a load pattern name")
    validate_object_name(expected.load_pattern)
    if hasattr(expected, "csys"):
        if not isinstance(expected.csys, str):
            raise TypeError("Expected a coordinate system name")
        validate_object_name(expected.csys)
    verification = operation.replace(".SetLoad", ".GetLoad")

    def read():
        rows = reader(model, name)
        if any(getattr(row, name_field) != name for row in rows):
            raise COMError("Wrong object in load readback", details={"operation": verification, "object": name})
        return rows

    try:
        before = read()
    except COMError as exc:
        exc.details.update(write_completed=False, side_effects_possible=False,
                           verification_status="before_read_failed")
        raise
    preserved = [row for row in before if not replace or row.load_pattern != expected.load_pattern]
    wanted = sorted(_key(row) for row in [*preserved, expected])
    invalidate_table_metadata(model)
    raw = execute_verified_write(
        write, lambda: sorted(_key(row) for row in read()), operation=operation,
        verification_operation=verification, object_type=kind, object_name=name,
        expected=wanted, relative_tolerance=1e-8,
    )
    code = native_return_code(raw)
    if code != 0:
        raise COMError("Load assignment failed. Inspect the model before retrying", details={
            "operation": operation, "context": operation, "object_type": kind, "object": name,
            "native_return_code": code, "malformed": code is None,
            "return_code": -1 if code is None else code, "write_completed": "unknown",
            "verification_status": "not_verified", "retryable": False, "side_effects_possible": True,
        })
    return 0
