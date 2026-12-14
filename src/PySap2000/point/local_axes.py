# -*- coding: utf-8 -*-
"""
local_axes.py - Point local-axis helpers.

Helpers for assigning and querying point local coordinate systems.

SAP2000 API:
- PointObj.SetLocalAxes / GetLocalAxes
- PointObj.SetLocalAxesAdvanced / GetLocalAxesAdvanced
"""

from PySap2000._mutation import invalidate_table_metadata

from PySap2000.com_helper import (
    boolean,
    checked_result,
    com_ret,
    integer,
    optional_text,
    required_values,
    text,
    valid_numbers,
    vector,
)


from typing import Tuple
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
) -> Tuple[float, float, float]:
    """
    Return point local-axis angles.
    
    Args:
        model: `SapModel` object
        point_name: Point name
    
    Returns:
        Angle tuple `(a, b, c)` in degrees
    
    Example:
        angles = get_point_local_axes(model, "1")
        if angles:
            a, b, c = angles
            print(f"Rotation angles: a={a}掳, b={b}掳, c={c}掳")
    """
    name = str(point_name)
    return required_values("PointObj.GetLocalAxes", name,
                           lambda: model.PointObj.GetLocalAxes(name, 0.0, 0.0, 0.0, False),
                           valid_numbers, valid_numbers, valid_numbers, boolean)[:3]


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
) -> dict:
    """
    Return advanced local-axis settings for a point.
    
    Args:
        model: `SapModel` object
        point_name: Point name
    
    Returns:
        Dictionary of advanced settings
    """
    name = str(point_name)
    v = required_values(
        "PointObj.GetLocalAxesAdvanced", name,
        lambda: model.PointObj.GetLocalAxesAdvanced(name),
        boolean, integer, text, vector(2, integer), vector(2, optional_text), vector(3),
        integer, integer, text, vector(2, integer), vector(2, optional_text), vector(3),
    )
    return {"active": v[0], "axvec_opt": v[1], "axcsys": v[2], "axdir": tuple(v[3]),
            "axpt": tuple(v[4]), "axvec": tuple(v[5]), "plane2": v[6], "plvec_opt": v[7],
            "plcsys": v[8], "pldir": tuple(v[9]), "plpt": tuple(v[10]), "plvec": tuple(v[11])}


def get_point_transformation_matrix(
    model,
    point_name: str,
    is_global: bool = True
) -> Tuple[float, ...]:
    """
    Return the point transformation matrix.
    
    Args:
        model: `SapModel` object
        point_name: Point name
        is_global: `True` for global coordinates, `False` for the present coordinate system
    
    Returns:
        Nine-value local-to-global transformation matrix
    """
    name = str(point_name)
    values, = required_values("PointObj.GetTransformationMatrix", name,
                              lambda: model.PointObj.GetTransformationMatrix(name, [0.0] * 9, is_global), vector(9))
    return tuple(values)
