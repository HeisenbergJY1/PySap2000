# -*- coding: utf-8 -*-
"""
modifier.py - Frame section modifier helpers.

Provides functions to assign frame property modifiers such as stiffness reduction factors.

SAP2000 API:
- FrameObj.SetModifiers(Name, Value[], ItemType)
- FrameObj.GetModifiers(Name, Value[])
- FrameObj.DeleteModifiers(Name, ItemType)
"""

from PySap2000._mutation import invalidate_table_metadata

from PySap2000.com_helper import checked_result, com_ret, required_values, vector


from typing import Tuple
from .enums import ItemType
from .data_classes import FrameModifierData


def set_frame_modifiers(
    model,
    frame_name: str,
    area: float = 1.0,
    shear_2: float = 1.0,
    shear_3: float = 1.0,
    torsion: float = 1.0,
    inertia_22: float = 1.0,
    inertia_33: float = 1.0,
    mass: float = 1.0,
    weight: float = 1.0,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Set section property modifiers for a frame.

    Modifiers are commonly used for stiffness reduction.
    
    Args:
        model: SAP2000 SapModel object
        frame_name: Frame object name
        area: Area modifier (`A`)
        shear_2: Local-2 shear-area modifier (`As2`)
        shear_3: Local-3 shear-area modifier (`As3`)
        torsion: Torsional constant modifier (`J`)
        inertia_22: Local-2 inertia modifier (`I22`)
        inertia_33: Local-3 inertia modifier (`I33`)
        mass: Mass modifier
        weight: Weight modifier
        item_type: Target scope for the operation
    
    Returns:
        `0` if successful.
    
    Example:
        # Set the I33 modifier to 0.5 (50% stiffness reduction)
        set_frame_modifiers(model, "1", inertia_33=0.5)
        
        # Reduce beam stiffness (I22=0.4, I33=0.4)
        set_frame_modifiers(model, "1", inertia_22=0.4, inertia_33=0.4)
        
        # Reduce column stiffness (A=0.7, I22=0.7, I33=0.7)
        set_frame_modifiers(model, "1", area=0.7, inertia_22=0.7, inertia_33=0.7)
    """
    modifiers = [area, shear_2, shear_3, torsion, inertia_22, inertia_33, mass, weight]
    invalidate_table_metadata(model)
    result = model.FrameObj.SetModifiers(str(frame_name), modifiers, int(item_type))
    return com_ret(result)


def set_frame_modifiers_tuple(
    model,
    frame_name: str,
    modifiers: Tuple[float, ...],
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Set frame section modifiers from a tuple.
    
    Args:
        model: SAP2000 SapModel object
        frame_name: Frame object name
        modifiers: Tuple of 8 modifier values
            `(A, As2, As3, J, I22, I33, Mass, Weight)`
        item_type: Target scope for the operation
    
    Returns:
        `0` if successful.
    
    Example:
        set_frame_modifiers_tuple(model, "1", (1, 1, 1, 1, 1, 0.5, 1, 1))
    """
    m_list = list(modifiers)
    while len(m_list) < 8:
        m_list.append(1.0)
    invalidate_table_metadata(model)
    return checked_result(model.FrameObj.SetModifiers(str(frame_name), m_list[:8], int(item_type)), context="FrameObj.SetModifiers")


def get_frame_modifiers(
    model,
    frame_name: str
) -> FrameModifierData:
    """
    Get frame section modifiers as a structured object.
    
    Args:
        model: SAP2000 SapModel object
        frame_name: Frame object name
    
    Returns:
        A `FrameModifierData` instance.
    
    Example:
        modifiers = get_frame_modifiers(model, "1")
        if modifiers:
            print(f"I33 modifier: {modifiers.inertia_33}")
    """
    return FrameModifierData.from_tuple(str(frame_name), get_frame_modifiers_tuple(model, frame_name))


def get_frame_modifiers_tuple(
    model,
    frame_name: str
) -> Tuple[float, ...]:
    """
    Get frame section modifiers as a tuple.
    
    Args:
        model: SAP2000 SapModel object
        frame_name: Frame object name
    
    Returns:
        Tuple of 8 modifier values.
    
    Example:
        modifiers = get_frame_modifiers_tuple(model, "1")
        if modifiers:
            print(f"Modifiers: {modifiers}")
    """
    name = str(frame_name)
    values, = required_values("FrameObj.GetModifiers", name,
                              lambda: model.FrameObj.GetModifiers(name, [0.0] * 8), vector(8))
    return tuple(values)


def delete_frame_modifiers(
    model,
    frame_name: str,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Delete frame modifiers and restore defaults of `1.0`.
    
    Args:
        model: SAP2000 SapModel object
        frame_name: Frame object name
        item_type: Target scope for the operation
    
    Returns:
        `0` if successful.
    
    Example:
        delete_frame_modifiers(model, "1")
    """
    invalidate_table_metadata(model)
    return com_ret(model.FrameObj.DeleteModifiers(str(frame_name), int(item_type)), context="FrameObj.DeleteModifiers")
