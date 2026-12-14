# -*- coding: utf-8 -*-
"""
edge_constraint.py - Area edge-constraint helpers.

Wraps SAP2000 `AreaObj` edge-constraint APIs.
"""

from PySap2000._mutation import invalidate_table_metadata

from PySap2000.com_helper import boolean, com_ret, required_values


from .enums import ItemType


def set_area_edge_constraint(
    model,
    area_name: str,
    constraint_exists: bool,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Set the edge-constraint state of an area object.

    Edge constraints help enforce displacement compatibility between adjacent areas.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        constraint_exists: Whether edge constraints should exist
        item_type: Target scope
        
    Returns:
        `0` on success. Nonzero indicates failure.
        
    Example:
        # Enable edge constraints
        set_area_edge_constraint(model, "1", True)
        
        # Disable edge constraints
        set_area_edge_constraint(model, "1", False)
    """
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.SetEdgeConstraint(str(area_name), constraint_exists, int(item_type)), context="AreaObj.SetEdgeConstraint")


def get_area_edge_constraint(
    model,
    area_name: str
) -> bool:
    """
    Get the edge-constraint state of an area object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        
    Returns:
        `True` if edge constraints exist, otherwise `False`.
        
    Example:
        has_constraint = get_area_edge_constraint(model, "1")
        print(f"Edge constraint: {'enabled' if has_constraint else 'disabled'}")
    """
    name = str(area_name)
    return required_values("AreaObj.GetEdgeConstraint", name, lambda: model.AreaObj.GetEdgeConstraint(name, False), boolean)[0]


def enable_area_edge_constraint(
    model,
    area_name: str,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Enable edge constraints for an area object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        item_type: Target scope
        
    Returns:
        `0` on success. Nonzero indicates failure.
    """
    return set_area_edge_constraint(model, area_name, True, item_type)


def disable_area_edge_constraint(
    model,
    area_name: str,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Disable edge constraints for an area object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        item_type: Target scope
        
    Returns:
        `0` on success. Nonzero indicates failure.
    """
    return set_area_edge_constraint(model, area_name, False, item_type)


def has_area_edge_constraint(
    model,
    area_name: str
) -> bool:
    """
    Check whether an area object has edge constraints.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        
    Returns:
        `True` if edge constraints are present, otherwise `False`.
    """
    return get_area_edge_constraint(model, area_name)
