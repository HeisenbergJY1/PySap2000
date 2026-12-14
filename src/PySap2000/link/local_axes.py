# -*- coding: utf-8 -*-
"""
local_axes.py - Link local-axis helpers.

Provides functions to assign and query link local-axis orientation.

SAP2000 API:
- LinkObj.SetLocalAxes(Name, Ang, ItemType)
- LinkObj.GetLocalAxes(Name, Ang, Advanced)
- LinkObj.SetLocalAxesAdvanced(Name, Active, AxVectOpt, AxCSys, AxDir[], AxPt[], AxVect[],
                                Plane2, PlVectOpt, PlCSys, PlDir[], PlPt[], PlVect[], ItemType)
- LinkObj.GetLocalAxesAdvanced(Name, Active, AxVectOpt, AxCSys, AxDir[], AxPt[], AxVect[],
                                Plane2, PlVectOpt, PlCSys, PlDir[], PlPt[], PlVect[])
- LinkObj.GetTransformationMatrix(Name, Value[], IsGlobal)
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


from typing import List
from .enums import LinkItemType
from .data_classes import LinkLocalAxesData, LinkLocalAxesAdvancedData


def set_link_local_axes(
    model,
    link_name: str,
    angle: float,
    item_type: LinkItemType = LinkItemType.OBJECT
) -> int:
    """
    Set the local-axis rotation angle of a link object.

    The local 2 and 3 axes rotate about the positive local 1 axis. A positive
    angle is counterclockwise when viewed looking in the positive local-1 direction.
    
    Args:
        model: SAP2000 SapModel object
        link_name: Link object name
        angle: Rotation angle [deg]
        item_type: Target scope for the operation
    
    Returns:
        `0` if successful.
    
    Example:
        set_link_local_axes(model, "1", 30)
    """
    invalidate_table_metadata(model)
    return com_ret(model.LinkObj.SetLocalAxes(str(link_name), angle, int(item_type)), context="LinkObj.SetLocalAxes")


def get_link_local_axes(
    model,
    link_name: str
) -> LinkLocalAxesData:
    """
    Get the local-axis rotation angle of a link object.
    
    Args:
        model: SAP2000 SapModel object
        link_name: Link object name
    
    Returns:
        `LinkLocalAxesData`.
    
    Example:
        axes = get_link_local_axes(model, "1")
        if axes:
            print(f"Local-axis angle: {axes.angle} deg")
    """
    name = str(link_name)
    angle, advanced = required_values("LinkObj.GetLocalAxes", name,
                                      lambda: model.LinkObj.GetLocalAxes(name, 0.0, False), valid_numbers, boolean)
    return LinkLocalAxesData(link_name=name, angle=angle, advanced=advanced)



def set_link_local_axes_advanced(
    model,
    link_name: str,
    active: bool,
    ax_vect_opt: int = 1,
    ax_csys: str = "Global",
    ax_dir: List[int] = None,
    ax_pt: List[str] = None,
    ax_vect: List[float] = None,
    plane2: int = 12,
    pl_vect_opt: int = 1,
    pl_csys: str = "Global",
    pl_dir: List[int] = None,
    pl_pt: List[str] = None,
    pl_vect: List[float] = None,
    item_type: LinkItemType = LinkItemType.OBJECT
) -> int:
    """
    Set advanced local-axis options for a link object.
    
    Args:
        model: SAP2000 SapModel object
        link_name: Link object name
        active: Whether advanced local axes are enabled
        ax_vect_opt: Axis vector option (`1`=coordinate direction,
            `2`=two points, `3`=user vector)
        ax_csys: Axis coordinate system
        ax_dir: Axis direction array `[primary, secondary]`
        ax_pt: Axis reference point array `[pt1, pt2]`
        ax_vect: Axis vector `[x, y, z]`
        plane2: Plane-2 definition (`12` or `13`)
        pl_vect_opt: Plane vector option
        pl_csys: Plane coordinate system
        pl_dir: Plane direction array `[primary, secondary]`
        pl_pt: Plane reference point array `[pt1, pt2]`
        pl_vect: Plane vector `[x, y, z]`
        item_type: Target scope for the operation
        
    Returns:
        `0` if successful.
    
    Example:
        set_link_local_axes_advanced(model, "1", True, ax_vect_opt=3, ax_vect=[1, 0, 0])
    """
    if ax_dir is None:
        ax_dir = [0, 0]
    if ax_pt is None:
        ax_pt = ["", ""]
    if ax_vect is None:
        ax_vect = [0.0, 0.0, 0.0]
    if pl_dir is None:
        pl_dir = [0, 0]
    if pl_pt is None:
        pl_pt = ["", ""]
    if pl_vect is None:
        pl_vect = [0.0, 0.0, 0.0]
    
    invalidate_table_metadata(model)
    return checked_result(model.LinkObj.SetLocalAxesAdvanced(
        str(link_name), active, ax_vect_opt, ax_csys, ax_dir, ax_pt, ax_vect,
        plane2, pl_vect_opt, pl_csys, pl_dir, pl_pt, pl_vect, int(item_type)
    ), context="LinkObj.SetLocalAxesAdvanced")


def get_link_local_axes_advanced(
    model,
    link_name: str
) -> LinkLocalAxesAdvancedData:
    """
    Get advanced local-axis settings for a link object.
    
    Args:
        model: SAP2000 SapModel object
        link_name: Link object name
    
    Returns:
        `LinkLocalAxesAdvancedData`.
    
    Example:
        axes = get_link_local_axes_advanced(model, "1")
        if axes and axes.active:
            print(f"Advanced local axes enabled, axis vector option: {axes.ax_vect_opt}")
    """
    name = str(link_name)
    v = required_values(
        "LinkObj.GetLocalAxesAdvanced", name,
        lambda: model.LinkObj.GetLocalAxesAdvanced(name, False, 0, '', [], [], [], 0, 0, '', [], [], []),
        boolean, integer, text, vector(2, integer), vector(2, optional_text), vector(3),
        integer, integer, text, vector(2, integer), vector(2, optional_text), vector(3),
    )
    return LinkLocalAxesAdvancedData(name, *v[:3], list(v[3]), list(v[4]), list(v[5]),
                                     *v[6:9], list(v[9]), list(v[10]), list(v[11]))


def get_link_transformation_matrix(
    model,
    link_name: str,
    is_global: bool = True
) -> List[float]:
    """
    Get the transformation matrix of a link object.

    Returns a 3x3 matrix with 9 values for converting between local and global coordinates.
    
    Args:
        model: SAP2000 SapModel object
        link_name: Link object name
        is_global: `True` for the global coordinate system, `False` for the current system
    
    Returns:
        List of 9 floats in row-major order.
    
    Example:
        matrix = get_link_transformation_matrix(model, "1")
        if matrix:
            print(f"Local-1 axis direction: {matrix[0:3]}")
    """
    name = str(link_name)
    values, = required_values("LinkObj.GetTransformationMatrix", name,
                              lambda: model.LinkObj.GetTransformationMatrix(name, [0.0] * 9, is_global), vector(9))
    return list(values)
