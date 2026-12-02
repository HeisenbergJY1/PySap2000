"""General edits with native SAP2000 argument and output layouts."""

from PySap2000._mutation import invalidate_table_metadata, invalidate_creation_names

from PySap2000.com_helper import com_ret

from typing import List


def _selected_names(model, kind):
    result = model.SelectObj.GetSelected(0, [], [])
    if com_ret(result, context="SelectObj.GetSelected"):
        return []
    return [name for typ, name in zip(result[1], result[2]) if typ == kind]


def _names(result, context, index=1, created_before=()):
    from PySap2000.exceptions import COMError

    # A failed edit can still create objects. Keep these diagnostic names even
    # though ordinary data readers must reject payloads from failed calls.
    names = list(result[index] or []) if isinstance(result, (tuple, list)) and index < len(result) - 1 else []
    try:
        code = com_ret(result, context=context)
    except COMError as exc:
        exc.details["created_names"] = list(created_before) + names
        raise
    if code:
        raise COMError(
            "Editing operation failed; geometry may already have changed",
            details={
                "return_code": code,
                "context": context,
                "created_names": list(created_before) + names,
            },
        )
    return names


def _axis(rx, ry, rz):
    values = (rx, ry, rz)
    nonzero = [i for i, value in enumerate(values) if value != 0]
    if len(nonzero) != 1:
        raise ValueError("Native extrusion supports only global X, Y or Z axes")
    i = nonzero[0]
    return i + 1, 1 if values[i] > 0 else -1


def extrude_area_to_solid_linear_normal(
    model,
    num_solid: int,
    thickness: float,
    delete_original: bool = False,
    *,
    names=None,
    section="Default",
) -> List[str]:
    """Extrude selected areas by a total normal thickness in equal increments."""
    from PySap2000.utils.validation import validate_count, validate_coordinate, validate_object_name
    validate_count(num_solid, "num_solid")
    validate_coordinate(thickness, "thickness")
    if names is not None:
        if isinstance(names, (str, bytes)):
            raise TypeError("names must be a sequence of object names")
        names = [validate_object_name(name) for name in names]
    if num_solid <= 0:
        raise ValueError("num_solid must be positive")
    output = []
    for name in _selected_names(model, 5) if names is None else names:
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        result = model.EditGeneral.ExtrudeAreaToSolidLinearNormal(
            name,
            section,
            num_solid,
            thickness / num_solid,
            0,
            0.0,
            0,
            [],
            delete_original,
        )
        output.extend(
            _names(result, "ExtrudeAreaToSolidLinearNormal", created_before=output)
        )
    return output


def extrude_area_to_solid_linear_user(
    model,
    num_solid: int,
    dx: float,
    dy: float,
    dz: float,
    delete_original: bool = False,
    *,
    names=None,
    section="Default",
) -> List[str]:
    """Extrude selected areas by the specified increment vector."""
    from PySap2000.utils.validation import validate_count, validate_coordinate, validate_object_name
    validate_count(num_solid, "num_solid")
    validate_coordinate(dx, "dx")
    validate_coordinate(dy, "dy")
    validate_coordinate(dz, "dz")
    if names is not None:
        if isinstance(names, (str, bytes)):
            raise TypeError("names must be a sequence of object names")
        names = [validate_object_name(name) for name in names]
    output = []
    for name in _selected_names(model, 5) if names is None else names:
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        result = model.EditGeneral.ExtrudeAreaToSolidLinearUser(
            name, section, dx, dy, dz, num_solid, 0, [], delete_original
        )
        output.extend(
            _names(result, "ExtrudeAreaToSolidLinearUser", created_before=output)
        )
    return output


def extrude_area_to_solid_radial(
    model,
    num_solid: int,
    total_angle: float,
    x: float,
    y: float,
    z: float,
    rx: float,
    ry: float,
    rz: float,
    delete_original: bool = False,
    *,
    names=None,
    section="Default",
) -> List[str]:
    """Extrude areas about a global coordinate axis in equal angular increments."""
    from PySap2000.utils.validation import validate_count, validate_coordinate, validate_object_name
    validate_count(num_solid, "num_solid")
    validate_coordinate(total_angle, "total_angle")
    validate_coordinate(x, "x")
    validate_coordinate(y, "y")
    validate_coordinate(z, "z")
    validate_coordinate(rx, "rx")
    validate_coordinate(ry, "ry")
    validate_coordinate(rz, "rz")
    if names is not None:
        if isinstance(names, (str, bytes)):
            raise TypeError("names must be a sequence of object names")
        names = [validate_object_name(name) for name in names]
    if num_solid <= 0:
        raise ValueError("num_solid must be positive")
    axis, sign = _axis(rx, ry, rz)
    output = []
    for name in _selected_names(model, 5) if names is None else names:
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        result = model.EditGeneral.ExtrudeAreaToSolidRadial(
            name,
            section,
            axis,
            x,
            y,
            z,
            sign * total_angle / num_solid,
            0.0,
            num_solid,
            0,
            [],
            delete_original,
        )
        output.extend(_names(result, "ExtrudeAreaToSolidRadial", created_before=output))
    return output


def extrude_frame_to_area_linear(
    model,
    num_area: int,
    dx: float,
    dy: float,
    dz: float,
    delete_original: bool = False,
    *,
    names=None,
    section="Default",
) -> List[str]:
    """Extrude selected frames into area strips."""
    from PySap2000.utils.validation import validate_count, validate_coordinate, validate_object_name
    validate_count(num_area, "num_area")
    validate_coordinate(dx, "dx")
    validate_coordinate(dy, "dy")
    validate_coordinate(dz, "dz")
    if names is not None:
        if isinstance(names, (str, bytes)):
            raise TypeError("names must be a sequence of object names")
        names = [validate_object_name(name) for name in names]
    output = []
    for name in _selected_names(model, 2) if names is None else names:
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        result = model.EditGeneral.ExtrudeFrameToAreaLinear(
            name, section, dx, dy, dz, num_area, [], delete_original
        )
        output.extend(
            _names(result, "ExtrudeFrameToAreaLinear", 0, created_before=output)
        )
    return output


def extrude_frame_to_area_radial(
    model,
    num_area: int,
    total_angle: float,
    x: float,
    y: float,
    z: float,
    rx: float,
    ry: float,
    rz: float,
    delete_original: bool = False,
    *,
    names=None,
    section="Default",
) -> List[str]:
    """Extrude frames about a global coordinate axis."""
    from PySap2000.utils.validation import validate_count, validate_coordinate, validate_object_name
    validate_count(num_area, "num_area")
    validate_coordinate(total_angle, "total_angle")
    validate_coordinate(x, "x")
    validate_coordinate(y, "y")
    validate_coordinate(z, "z")
    validate_coordinate(rx, "rx")
    validate_coordinate(ry, "ry")
    validate_coordinate(rz, "rz")
    if names is not None:
        if isinstance(names, (str, bytes)):
            raise TypeError("names must be a sequence of object names")
        names = [validate_object_name(name) for name in names]
    if num_area <= 0:
        raise ValueError("num_area must be positive")
    axis, sign = _axis(rx, ry, rz)
    output = []
    for name in _selected_names(model, 2) if names is None else names:
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        result = model.EditGeneral.ExtrudeFrameToAreaRadial(
            name,
            section,
            axis,
            x,
            y,
            z,
            sign * total_angle / num_area,
            0.0,
            num_area,
            [],
            delete_original,
        )
        output.extend(
            _names(result, "ExtrudeFrameToAreaRadial", 0, created_before=output)
        )
    return output


def extrude_point_to_frame_linear(
    model,
    num_frame: int,
    dx: float,
    dy: float,
    dz: float,
    delete_original: bool = False,
    *,
    names=None,
    section="Default",
) -> List[str]:
    """Extrude selected points into frame chains."""
    from PySap2000.utils.validation import validate_count, validate_coordinate, validate_object_name
    validate_count(num_frame, "num_frame")
    validate_coordinate(dx, "dx")
    validate_coordinate(dy, "dy")
    validate_coordinate(dz, "dz")
    if names is not None:
        if isinstance(names, (str, bytes)):
            raise TypeError("names must be a sequence of object names")
        names = [validate_object_name(name) for name in names]
    if delete_original:
        raise ValueError(
            "Native point extrusion does not support deleting the original point"
        )
    output = []
    for name in _selected_names(model, 1) if names is None else names:
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        result = model.EditGeneral.ExtrudePointToFrameLinear(
            name, section, dx, dy, dz, num_frame, []
        )
        output.extend(
            _names(result, "ExtrudePointToFrameLinear", 0, created_before=output)
        )
    return output


def extrude_point_to_frame_radial(
    model,
    num_frame: int,
    total_angle: float,
    x: float,
    y: float,
    z: float,
    rx: float,
    ry: float,
    rz: float,
    delete_original: bool = False,
    *,
    names=None,
    section="Default",
) -> List[str]:
    """Extrude points about a global axis; arbitrary axes are not supported by SAP."""
    from PySap2000.utils.validation import validate_count, validate_coordinate, validate_object_name
    validate_count(num_frame, "num_frame")
    validate_coordinate(total_angle, "total_angle")
    validate_coordinate(x, "x")
    validate_coordinate(y, "y")
    validate_coordinate(z, "z")
    validate_coordinate(rx, "rx")
    validate_coordinate(ry, "ry")
    validate_coordinate(rz, "rz")
    if names is not None:
        if isinstance(names, (str, bytes)):
            raise TypeError("names must be a sequence of object names")
        names = [validate_object_name(name) for name in names]
    if delete_original or num_frame <= 0:
        raise ValueError("Use a positive frame count and preserve original points")
    axis, sign = _axis(rx, ry, rz)
    output = []
    for name in _selected_names(model, 1) if names is None else names:
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        result = model.EditGeneral.ExtrudePointToFrameRadial(
            name,
            section,
            axis,
            x,
            y,
            z,
            sign * total_angle / num_frame,
            0.0,
            num_frame,
            [],
        )
        output.extend(
            _names(result, "ExtrudePointToFrameRadial", 0, created_before=output)
        )
    return output


def move_selected(model, dx: float, dy: float, dz: float) -> int:
    """Move selected objects."""
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.EditGeneral.Move(dx, dy, dz), context="EditGeneral.Move")


def replicate_linear(model, num: int, dx: float, dy: float, dz: float) -> int:
    """Replicate selected objects using increment distances and a copy count."""
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(
        model.EditGeneral.ReplicateLinear(dx, dy, dz, num, 0, [], [], False),
        context="EditGeneral.ReplicateLinear",
    )


def replicate_mirror(
    model, plane: int, x: float = 0.0, y: float = 0.0, z: float = 0.0
) -> int:
    """Mirror selected objects in YZ (1), XZ (2), or XY (3) through a point."""
    offsets = {
        1: ((0, 1, 0), (0, 0, 1)),
        2: ((1, 0, 0), (0, 0, 1)),
        3: ((1, 0, 0), (0, 1, 0)),
    }
    if plane not in offsets:
        raise ValueError("plane must be 1 (YZ), 2 (XZ), or 3 (XY)")
    a, b = offsets[plane]
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(
        model.EditGeneral.ReplicateMirror(
            4,
            x,
            y,
            z,
            x + a[0],
            y + a[1],
            z + a[2],
            x + b[0],
            y + b[1],
            z + b[2],
            0,
            [],
            [],
            False,
        ),
        context="EditGeneral.ReplicateMirror",
    )


def replicate_radial(
    model,
    num: int,
    total_angle: float,
    x: float,
    y: float,
    z: float,
    rx: float,
    ry: float,
    rz: float,
) -> int:
    """Replicate about a line defined by a point and a nonzero direction."""
    if num <= 0 or (rx == 0 and ry == 0 and rz == 0):
        raise ValueError("A positive copy count and nonzero rotation axis are required")
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(
        model.EditGeneral.ReplicateRadial(
            4, x, y, z, x + rx, y + ry, z + rz, num, total_angle / num, 0, [], [], False
        ),
        context="EditGeneral.ReplicateRadial",
    )
