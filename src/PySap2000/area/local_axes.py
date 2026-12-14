# -*- coding: utf-8 -*-
"""
local_axes.py - Area local-axis helpers.

Wraps SAP2000 `AreaObj` local-axis APIs.
"""

from PySap2000._mutation import invalidate_table_metadata

from PySap2000.com_helper import (
    boolean,
    checked_result,
    com_ret,
    integer,
    optional_text,
    required_fields,
    required_values,
    text,
    valid_numbers,
    vector,
)


from typing import List, Tuple

from .enums import PlaneRefVectorOption, ItemType
from .data_classes import AreaLocalAxesData, AreaLocalAxesAdvancedData


def set_area_local_axes(
    model,
    area_name: str,
    angle: float,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Set the local-axis angle of an area object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        angle: Local-axis angle [deg]
        item_type: Target scope
        
    Returns:
        `0` on success. Nonzero indicates failure.
        
    Example:
        # Set the local-axis angle of area "1" to 45 degrees
        set_area_local_axes(model, "1", 45.0)
    """
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.SetLocalAxes(str(area_name), angle, int(item_type)), context="AreaObj.SetLocalAxes")


def get_area_local_axes(
    model,
    area_name: str
) -> AreaLocalAxesData:
    """
    Get the local-axis angle of an area object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        
    Returns:
        `AreaLocalAxesData`.
        
    Example:
        result = get_area_local_axes(model, "1")
        if result:
            print(f"Angle: {result.angle} deg, advanced: {result.advanced}")
    """
    name = str(area_name)
    angle, advanced = required_values("AreaObj.GetLocalAxes", name,
                                      lambda: model.AreaObj.GetLocalAxes(name, 0.0, False), valid_numbers, boolean)
    return AreaLocalAxesData(area_name=name, angle=angle, advanced=advanced)


def set_area_local_axes_advanced(
    model,
    area_name: str,
    active: bool,
    plane2: int = 31,
    pl_vect_opt: PlaneRefVectorOption = PlaneRefVectorOption.COORDINATE_DIRECTION,
    pl_csys: str = "Global",
    pl_dir: Tuple[int, int] = (1, 2),
    pl_pt: Tuple[str, str] = ("", ""),
    pl_vect: Tuple[float, float, float] = (0.0, 0.0, 0.0),
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Set advanced local-axis options for an area object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        active: Whether advanced local axes are enabled
        plane2: `31` for the 3-1 plane, `32` for the 3-2 plane
        pl_vect_opt: Plane reference-vector option
            - `COORDINATE_DIRECTION (1)`: coordinate direction
            - `TWO_JOINTS (2)`: two joints
            - `USER_VECTOR (3)`: user vector
        pl_csys: Coordinate system name
        pl_dir: Primary and secondary directions, used when `pl_vect_opt=1`
        pl_pt: Two point names, used when `pl_vect_opt=2`
        pl_vect: User vector, used when `pl_vect_opt=3`
        item_type: Target scope
        
    Returns:
        `0` on success. Nonzero indicates failure.
        
    Example:
        # Define the plane using a coordinate direction
        set_area_local_axes_advanced(model, "1", True, 31, 
            PlaneRefVectorOption.COORDINATE_DIRECTION, "Global", (2, 3))
    """
    invalidate_table_metadata(model)
    return checked_result(model.AreaObj.SetLocalAxesAdvanced(
        str(area_name), active, plane2, int(pl_vect_opt), pl_csys,
        list(pl_dir), list(pl_pt), list(pl_vect), int(item_type)
    ), context="AreaObj.SetLocalAxesAdvanced")


def get_area_local_axes_advanced(
    model,
    area_name: str
) -> AreaLocalAxesAdvancedData:
    """
    Get advanced local-axis settings for an area object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        
    Returns:
        `AreaLocalAxesAdvancedData`.
        
    Example:
        data = get_area_local_axes_advanced(model, "1")
        if data and data.active:
            print(f"Plane: {data.plane2}, option: {data.pl_vect_opt}")
    """
    name = str(area_name)
    def valid(active, plane, option, csys, directions, points, values):
        return (boolean(active) and integer(plane) and integer(option) and option in set(PlaneRefVectorOption)
                and (not active or option != PlaneRefVectorOption.INACTIVE) and text(csys)
                and vector(2, integer)(directions) and vector(2, optional_text)(points) and vector(3)(values))

    active, plane, option, csys, directions, points, values = required_fields(
        "AreaObj.GetLocalAxesAdvanced", name,
        lambda: model.AreaObj.GetLocalAxesAdvanced(name, False, 0, 0, "", [], [], []), 7, validate=valid,
    )
    return AreaLocalAxesAdvancedData(active, plane, PlaneRefVectorOption(option), csys,
                                     tuple(directions), tuple(points), tuple(values))


def get_area_transformation_matrix(
    model,
    area_name: str,
    is_global: bool = True
) -> List[float]:
    """
    Get the transformation matrix of an area object.

    The matrix converts local coordinates to global coordinates, or to the
    current coordinate system. It contains 9 direction cosine values.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        is_global: `True` for the global system, `False` for the current system
        
    Returns:
        List of 9 direction-cosine values
        `[c0, c1, c2, c3, c4, c5, c6, c7, c8]`.
        
    Example:
        matrix = get_area_transformation_matrix(model, "1")
        if matrix:
            # Matrix form: [GlobalX, GlobalY, GlobalZ] = [c0-c8] * [Local1, Local2, Local3]
            print(f"Transformation matrix: {matrix}")
    """
    name = str(area_name)
    values, = required_values("AreaObj.GetTransformationMatrix", name,
                              lambda: model.AreaObj.GetTransformationMatrix(name, [0.0] * 9, is_global), vector(9))
    return list(values)
