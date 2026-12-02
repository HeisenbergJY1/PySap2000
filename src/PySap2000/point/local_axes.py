# -*- coding: utf-8 -*-
"""
local_axes.py - Point local-axis helpers.

Helpers for assigning and querying point local coordinate systems.

SAP2000 API:
- PointObj.SetLocalAxes / GetLocalAxes
- PointObj.SetLocalAxesAdvanced / GetLocalAxesAdvanced
"""

from PySap2000._mutation import invalidate_table_metadata

from PySap2000.com_helper import checked_result, com_data, com_ret, propagate_com_error


from typing import Tuple, Optional
from .enums import ItemType


def set_point_local_axes(
    model,
    point_name: str,
    a: float,
    b: float,
    c: float,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Set point local-axis angles.

    The local coordinate system is defined through sequential rotations:
    1. Start with local axes 1, 2, and 3 aligned with global X, Y, and Z
    2. Rotate about local axis 3 by angle `a`
    3. Rotate about the transformed local axis 2 by angle `b`
    4. Rotate about the transformed local axis 1 by angle `c`
    
    Args:
        model: `SapModel` object
        point_name: Point name
        a: Rotation about axis 3 [deg]
        b: Rotation about axis 2 [deg]
        c: Rotation about axis 1 [deg]
        item_type: Item scope
    
    Returns:
        `0` on success
    
    Example:
        # Rotate 90 degrees about the Z axis
        set_point_local_axes(model, "1", 90, 0, 0)
        
        # Rotate 45 degrees about the Y axis
        set_point_local_axes(model, "2", 0, 45, 0)
    """
    invalidate_table_metadata(model)
    return com_ret(model.PointObj.SetLocalAxes(str(point_name), a, b, c, item_type), context="PointObj.SetLocalAxes")


def get_point_local_axes(
    model,
    point_name: str
) -> Optional[Tuple[float, float, float]]:
    """
    Return point local-axis angles.
    
    Args:
        model: `SapModel` object
        point_name: Point name
    
    Returns:
        Angle tuple `(a, b, c)` in degrees, or `None` on failure
    
    Example:
        angles = get_point_local_axes(model, "1")
        if angles:
            a, b, c = angles
            print(f"Rotation angles: a={a}掳, b={b}掳, c={c}掳")
    """
    try:
        result = model.PointObj.GetLocalAxes(str(point_name), 0.0, 0.0, 0.0, False)
        a = com_data(result, 0)
        b = com_data(result, 1)
        c = com_data(result, 2)
        if a is not None:
            return (a, b, c)
    except Exception as _com_exc:
        propagate_com_error(_com_exc, context="point/local_axes.py")
        pass
    return None


def set_point_local_axes_advanced(
    model,
    point_name: str,
    active: bool,
    axvec_opt: int,
    axcsys: str,
    axdir: Tuple[int, int],
    axpt: Tuple[str, str],
    axvec: Tuple[float, float, float],
    plane2: int,
    plvec_opt: int,
    plcsys: str,
    pldir: Tuple[int, int],
    plpt: Tuple[str, str],
    plvec: Tuple[float, float, float],
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Assign advanced local-axis settings to a point.

    This advanced helper supports multiple axis-definition modes.
    
    Args:
        model: `SapModel` object
        point_name: Point name
        active: `True` to use advanced definition, `False` for simple angles
        axvec_opt: Axis vector option (`1` coord direction, `2` two points, `3` user vector)
        axcsys: Axis coordinate system name
        axdir: Axis directions
        axpt: Axis definition points
        axvec: Axis vector `(x, y, z)`
        plane2: Plane definition option
        plvec_opt: Plane vector option
        plcsys: Plane coordinate system name
        pldir: Plane directions
        plpt: Plane definition points
        plvec: Plane vector
        item_type: Item scope
    
    Returns:
        `0` on success
    
    Note:
        For most cases, prefer the simpler `set_point_local_axes()` helper.
    """
    invalidate_table_metadata(model)
    return checked_result(model.PointObj.SetLocalAxesAdvanced(
        str(point_name),
        active,
        axvec_opt,
        axcsys,
        list(axdir),
        list(axpt),
        list(axvec),
        plane2,
        plvec_opt,
        plcsys,
        list(pldir),
        list(plpt),
        list(plvec),
        item_type
    ), context="PointObj.SetLocalAxesAdvanced")


def get_point_local_axes_advanced(
    model,
    point_name: str
) -> Optional[dict]:
    """
    Return advanced local-axis settings for a point.
    
    Args:
        model: `SapModel` object
        point_name: Point name
    
    Returns:
        Dictionary of advanced settings, or `None` on failure
    """
    try:
        result = model.PointObj.GetLocalAxesAdvanced(str(point_name))
        if com_ret(result, context="PointObj.GetLocalAxesAdvanced") != 0:
            return None
        if not isinstance(result, (list, tuple)) or len(result) != 13:
            com_ret(None, context="PointObj.GetLocalAxesAdvanced: expected 12 output fields")
            return None
        for index, size in ((3, 2), (4, 2), (5, 3), (9, 2), (10, 2), (11, 3)):
            if not isinstance(result[index], (tuple, list)) or len(result[index]) != size:
                com_ret(None, context=f"PointObj.GetLocalAxesAdvanced: invalid array at {index}")
                return None
        return {
            'active': result[0], 'axvec_opt': result[1], 'axcsys': result[2],
            'axdir': tuple(result[3]), 'axpt': tuple(result[4]), 'axvec': tuple(result[5]),
            'plane2': result[6], 'plvec_opt': result[7], 'plcsys': result[8],
            'pldir': tuple(result[9]), 'plpt': tuple(result[10]), 'plvec': tuple(result[11]),
        }
    except Exception as _com_exc:
        propagate_com_error(_com_exc, context="point/local_axes.py")
        pass
    return None


def get_point_transformation_matrix(
    model,
    point_name: str,
    is_global: bool = True
) -> Optional[Tuple[float, ...]]:
    """
    Return the point transformation matrix.
    
    Args:
        model: `SapModel` object
        point_name: Point name
        is_global: `True` for global coordinates, `False` for the present coordinate system
    
    Returns:
        Nine-value local-to-global transformation matrix, or `None` on failure
    """
    try:
        result = model.PointObj.GetTransformationMatrix(
            str(point_name), [0.0] * 9, is_global
        )
        matrix = com_data(result, 0)
        ret = com_ret(result)
        if ret == 0 and matrix:
            return tuple(matrix)
    except Exception as _com_exc:
        propagate_com_error(_com_exc, context="point/local_axes.py")
        pass
    return None
