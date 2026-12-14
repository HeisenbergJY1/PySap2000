# -*- coding: utf-8 -*-
"""
offset.py - Area offset helpers.

Wraps SAP2000 `AreaObj` offset APIs.
"""

from PySap2000._mutation import invalidate_table_metadata

from PySap2000.com_helper import checked_result, com_ret, required_fields, valid_numbers


from typing import List

from .enums import AreaOffsetType, ItemType
from .data_classes import AreaOffsetData


def set_area_offset(
    model,
    area_name: str,
    offset_type: AreaOffsetType,
    offset_pattern: str,
    offset_pattern_sf: float,
    offsets: List[float],
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Set offsets for an area object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        offset_type: Offset type
            - `NO_OFFSET`: no offset
            - `BY_JOINT_PATTERN`: by joint pattern
            - `BY_POINT`: by point
        offset_pattern: Offset pattern name for `BY_JOINT_PATTERN`
        offset_pattern_sf: Offset pattern scale factor
        offsets: List of offsets, one per point, for `BY_POINT`
        item_type: Target scope
        
    Returns:
        `0` on success. Nonzero indicates failure.
        
    Example:
        # Set offsets by point
        set_area_offset(model, "1", AreaOffsetType.BY_POINT, "", 1.0, [0.1, 0.1, 0.1, 0.1])
    """
    invalidate_table_metadata(model)
    result = model.AreaObj.SetOffsets(
        str(area_name), int(offset_type), offset_pattern,
        offset_pattern_sf, offsets, int(item_type)
    )
    return com_ret(result)


def set_area_offset_data(
    model,
    area_name: str,
    data: AreaOffsetData,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Set area offsets from a data object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        data: `AreaOffsetData` instance
        item_type: Target scope
        
    Returns:
        `0` on success. Nonzero indicates failure.
        
    Example:
        data = AreaOffsetData(
            offset_type=AreaOffsetType.BY_POINT,
            offsets=[0.1, 0.1, 0.1, 0.1]
        )
        set_area_offset_data(model, "1", data)
    """
    invalidate_table_metadata(model)
    return checked_result(model.AreaObj.SetOffsets(
        str(area_name), int(data.offset_type), data.offset_pattern,
        data.offset_pattern_sf, data.offsets or [], int(item_type)
    ), context="AreaObj.SetOffsets")


def get_area_offset(
    model,
    area_name: str
) -> AreaOffsetData:
    """
    Get offsets assigned to an area object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        
    Returns:
        `AreaOffsetData`.
        
    Example:
        data = get_area_offset(model, "1")
        if data:
            print(f"Offset type: {data.offset_type}")
            print(f"Offset values: {data.offsets}")
    """
    name = str(area_name)
    kind, pattern, scale, values = required_fields(
        "AreaObj.GetOffsets", name, lambda: model.AreaObj.GetOffsets(name, 0, "", 0.0, []), 4,
        validate=lambda k, p, s, v: (type(k) is int and k in set(AreaOffsetType) and isinstance(p, str)
            and valid_numbers(s) and (k != AreaOffsetType.BY_POINT or bool(v))
            and (v is None or isinstance(v, (tuple, list)) and valid_numbers(*v))),
    )
    return AreaOffsetData(AreaOffsetType(kind), pattern, scale, None if values is None else list(values))


def has_area_offset(
    model,
    area_name: str
) -> bool:
    """
    Check whether an area object has offsets assigned.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        
    Returns:
        `True` if offsets are assigned, otherwise `False`.
    """
    data = get_area_offset(model, area_name)
    if data:
        return data.offset_type != AreaOffsetType.NO_OFFSET
    return False
