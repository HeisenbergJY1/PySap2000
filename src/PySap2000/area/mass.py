# -*- coding: utf-8 -*-
"""
mass.py - Area mass helpers.

Wraps SAP2000 `AreaObj` mass APIs.
"""

from PySap2000._mutation import invalidate_table_metadata

from PySap2000.com_helper import com_ret, required_fields, valid_numbers



from .enums import ItemType
from .data_classes import AreaMassData


def set_area_mass(
    model,
    area_name: str,
    mass_per_area: float,
    replace: bool = True,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Set additional mass for an area object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        mass_per_area: Mass per unit area
        replace: Whether to replace existing mass (`True`) or add to it (`False`)
        item_type: Target scope
        
    Returns:
        `0` on success. Nonzero indicates failure.
        
    Example:
        # Set the additional mass of area "1" to 100 kg/m^2
        set_area_mass(model, "1", 100.0)
    """
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.SetMass(str(area_name), mass_per_area, replace, int(item_type)), context="AreaObj.SetMass")


def get_area_mass(
    model,
    area_name: str
) -> float:
    """
    Get the additional mass assigned to an area object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        
    Returns:
        Mass per unit area; failures raise `COMError`.
        
    Example:
        mass = get_area_mass(model, "1")
        if mass is not None:
            print(f"Additional mass: {mass} kg/m^2")
    """
    mass, = required_fields(
        "AreaObj.GetMass", str(area_name), lambda: model.AreaObj.GetMass(str(area_name), 0.0), 1,
        validate=valid_numbers,
    )
    return mass


def get_area_mass_data(
    model,
    area_name: str
) -> AreaMassData:
    """
    Get area mass as a structured data object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        
    Returns:
        `AreaMassData`; failures raise `COMError`.
    """
    mass = get_area_mass(model, area_name)
    return AreaMassData(area_name=area_name, mass_per_area=mass)


def delete_area_mass(
    model,
    area_name: str,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Delete additional mass assigned to an area object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        item_type: Target scope
        
    Returns:
        `0` on success. Nonzero indicates failure.
    """
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.DeleteMass(str(area_name), int(item_type)), context="AreaObj.DeleteMass")


def has_area_mass(
    model,
    area_name: str
) -> bool:
    """
    Check whether an area object has additional mass assigned.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        
    Returns:
        `True` if additional mass is assigned, otherwise `False`.
    """
    mass = get_area_mass(model, area_name)
    return mass > 0.0
