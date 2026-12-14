# -*- coding: utf-8 -*-
"""
selection.py - Cable selection helpers.

SAP2000 API:
- CableObj.SetSelected(Name, Selected, ItemType)
- CableObj.GetSelected(Name, Selected)
"""

from PySap2000._mutation import invalidate_table_metadata

from PySap2000.com_helper import boolean, com_ret, required_values


from typing import List
from .modifier import CableItemType


def set_cable_selected(
    model,
    cable_name: str,
    selected: bool = True,
    item_type: CableItemType = CableItemType.OBJECT
) -> int:
    """
    Set the selection state of a cable object.
    
    Args:
        model: SAP2000 SapModel object
        cable_name: Cable object name
        selected: `True` to select, `False` to deselect
        item_type: Target scope for the operation
    
    Returns:
        `0` if successful.
    
    Example:
        # Select a single cable
        set_cable_selected(model, "1", True)
        
        # Select all cables in the target scope
        set_cable_selected(model, "ALL", True, CableItemType.GROUP)
    """
    invalidate_table_metadata(model)
    return com_ret(model.CableObj.SetSelected(str(cable_name), selected, int(item_type)), context="CableObj.SetSelected")


def get_cable_selected(model, cable_name: str) -> bool:
    """
    Get the selection state of a cable object.
    
    Args:
        model: SAP2000 SapModel object
        cable_name: Cable object name
    
    Returns:
        `True` if selected, `False` if not selected.
    
    Example:
        if get_cable_selected(model, "1"):
            print("Cable 1 is selected")
    """
    name = str(cable_name)
    return required_values("CableObj.GetSelected", name, lambda: model.CableObj.GetSelected(name, False), boolean)[0]


def get_selected_cables(model) -> List[str]:
    """
    Get the names of all selected cable objects.
    
    Args:
        model: SAP2000 SapModel object
    
    Returns:
        List of selected cable names.
    
    Example:
        selected = get_selected_cables(model)
        print(f"Selected {len(selected)} cable objects")
    """
    from PySap2000.com_helper import read_name_list
    return [name for name in read_name_list(model, "CableObj") if get_cable_selected(model, name)]
