# -*- coding: utf-8 -*-
"""
selection.py - Area selection helpers.

Wraps SAP2000 `AreaObj` selection APIs.
"""

from PySap2000._mutation import invalidate_table_metadata

from PySap2000.com_helper import com_data, com_ret, propagate_com_error


from typing import List

from .enums import ItemType


def set_area_selected(
    model,
    area_name: str,
    selected: bool = True,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Set the selection state of an area object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        selected: Whether the area should be selected
        item_type: Target scope
        
    Returns:
        `0` on success. Nonzero indicates failure.
        
    Example:
        # Select area "1"
        set_area_selected(model, "1", True)
        
        # Deselect area "1"
        set_area_selected(model, "1", False)
    """
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.SetSelected(str(area_name), selected, int(item_type)), context="AreaObj.SetSelected")


def get_area_selected(
    model,
    area_name: str
) -> bool:
    """
    Get the selection state of an area object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        
    Returns:
        `True` if selected, otherwise `False`.
        
    Example:
        is_selected = get_area_selected(model, "1")
        print(f"Area 1 is {'selected' if is_selected else 'not selected'}")
    """
    try:
        result = model.AreaObj.GetSelected(str(area_name), False)
        val = com_data(result, 0)
        if val is not None:
            return val
    except Exception as _com_exc:
        propagate_com_error(_com_exc, context="area/selection.py")
        pass
    return False


def select_area(
    model,
    area_name: str
) -> int:
    """
    Select an area object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        
    Returns:
        `0` on success. Nonzero indicates failure.
        
    Example:
        select_area(model, "1")
    """
    return set_area_selected(model, area_name, True)


def deselect_area(
    model,
    area_name: str
) -> int:
    """
    Deselect an area object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        
    Returns:
        `0` on success. Nonzero indicates failure.
        
    Example:
        deselect_area(model, "1")
    """
    return set_area_selected(model, area_name, False)


def select_areas(
    model,
    area_names: List[str]
) -> int:
    """
    Select multiple area objects.
    
    Args:
        model: SAP2000 SapModel object
        area_names: List of area object names
        
    Returns:
        `0` if all operations succeed. Nonzero indicates at least one failure.
        
    Example:
        select_areas(model, ["1", "2", "3"])
    """
    from PySap2000.com_helper import run_write_steps
    steps = [(name, lambda n=name: set_area_selected(model, n, True)) for name in area_names]
    return run_write_steps(steps, context="select_areas")


def deselect_areas(
    model,
    area_names: List[str]
) -> int:
    """
    Deselect multiple area objects.
    
    Args:
        model: SAP2000 SapModel object
        area_names: List of area object names
        
    Returns:
        `0` if all operations succeed. Nonzero indicates at least one failure.
        
    Example:
        deselect_areas(model, ["1", "2", "3"])
    """
    from PySap2000.com_helper import run_write_steps
    steps = [(name, lambda n=name: set_area_selected(model, n, False)) for name in area_names]
    return run_write_steps(steps, context="deselect_areas")


def is_area_selected(
    model,
    area_name: str
) -> bool:
    """
    Check whether an area object is selected.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        
    Returns:
        `True` if selected, otherwise `False`.
    """
    return get_area_selected(model, area_name)
