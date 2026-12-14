# -*- coding: utf-8 -*-
"""
thickness.py - Area thickness helpers.

Wraps SAP2000 `AreaObj` thickness APIs.
"""

from PySap2000._mutation import invalidate_table_metadata
from PySap2000.com_helper import checked_result, com_ret, required_fields, valid_numbers
from PySap2000.contracts import model_operation

from .data_classes import AreaThicknessData
from .enums import AreaThicknessType, ItemType


def set_area_thickness(
    model,
    area_name: str,
    thickness_type: AreaThicknessType,
    thickness_pattern: str,
    thickness_pattern_sf: float,
    thickness: list[float],
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Set thickness overrides for an area object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        thickness_type: Thickness override type
            - `NO_OVERWRITE`: no override, use section-defined thickness
            - `BY_JOINT_PATTERN`: by joint pattern
            - `BY_POINT`: by point
        thickness_pattern: Thickness pattern name for `BY_JOINT_PATTERN`
        thickness_pattern_sf: Thickness pattern scale factor
        thickness: List of thickness values, one per point, for `BY_POINT`
        item_type: Target scope
        
    Returns:
        `0` on success. Nonzero indicates failure.
        
    Example:
        # Set thickness by point
        set_area_thickness(model, "1", AreaThicknessType.BY_POINT, "", 1.0, [0.2, 0.2, 0.25, 0.25])
    """
    invalidate_table_metadata(model)
    result = model.AreaObj.SetThickness(
        str(area_name), int(thickness_type), thickness_pattern,
        thickness_pattern_sf, thickness, int(item_type)
    )
    return com_ret(result)


def set_area_thickness_data(
    model,
    area_name: str,
    data: AreaThicknessData,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Set area thickness overrides from a data object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        data: `AreaThicknessData` instance
        item_type: Target scope
        
    Returns:
        `0` on success. Nonzero indicates failure.
        
    Example:
        data = AreaThicknessData(
            thickness_type=AreaThicknessType.BY_POINT,
            thickness=[0.2, 0.2, 0.25, 0.25]
        )
        set_area_thickness_data(model, "1", data)
    """
    invalidate_table_metadata(model)
    return checked_result(model.AreaObj.SetThickness(
        str(area_name), int(data.thickness_type), data.thickness_pattern,
        data.thickness_pattern_sf, data.thickness or [], int(item_type)
    ), context="AreaObj.SetThickness")


@model_operation(read_only=True)
def get_area_thickness(model, area_name: str) -> AreaThicknessData:
    """Read the actual assignment; a zero scale is distinct from the default 1.0."""
    name = str(area_name)
    kind, pattern, scale, thickness = required_fields(
        "AreaObj.GetThickness", name, lambda: model.AreaObj.GetThickness(name, 0, "", 0.0, []), 4,
        validate=lambda k, p, s, t: (type(k) is int and k in set(AreaThicknessType)
            and isinstance(p, str) and valid_numbers(s)
            and (t is None or (isinstance(t, (tuple, list)) and valid_numbers(*t)))),
    )
    return AreaThicknessData(AreaThicknessType(kind), pattern, scale,
                             None if thickness is None else list(thickness))


def has_area_thickness(
    model,
    area_name: str
) -> bool:
    """
    Check whether an area object has thickness overrides.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        
    Returns:
        `True` if thickness overrides exist, otherwise `False`.
    """
    data = get_area_thickness(model, area_name)
    if data:
        return data.thickness_type != AreaThicknessType.NO_OVERWRITE
    return False
