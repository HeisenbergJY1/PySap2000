# -*- coding: utf-8 -*-
"""
selection.py - Frame selection helpers.

Provides functions to set and query frame selection state.

SAP2000 API:
- FrameObj.SetSelected(Name, Selected, ItemType)
- FrameObj.GetSelected(Name, Selected)
"""

from PySap2000._mutation import invalidate_table_metadata

from PySap2000.com_helper import com_data, com_ret, propagate_com_error


from typing import List
from .enums import ItemType


def set_frame_selected(
    model,
    frame_name: str,
    selected: bool = True,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Set the selection state of a frame object.
    
    Args:
        model: SAP2000 SapModel object
        frame_name: Frame object name
        selected: `True` to select, `False` to deselect
        item_type: Target scope for the operation
    
    Returns:
        `0` if successful.
    
    Example:
        # Select a frame
        set_frame_selected(model, "1", True)
        
        # Deselect a frame
        set_frame_selected(model, "1", False)
    """
    invalidate_table_metadata(model)
    return com_ret(model.FrameObj.SetSelected(str(frame_name), selected, int(item_type)), context="FrameObj.SetSelected")


def get_frame_selected(
    model,
    frame_name: str
) -> bool:
    """
    Get the selection state of a frame object.
    
    Args:
        model: SAP2000 SapModel object
        frame_name: Frame object name
    
    Returns:
        `True` if the frame is selected, otherwise `False`.
    
    Example:
        if get_frame_selected(model, "1"):
            print("The frame is selected")
    """
    try:
        result = model.FrameObj.GetSelected(str(frame_name), False)
        val = com_data(result, 0)
        if val is not None:
            return val
    except Exception as _com_exc:
        propagate_com_error(_com_exc, context="frame/selection.py")
        pass
    return False


def select_frame(
    model,
    frame_name: str,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Select a frame object.
    
    Args:
        model: SAP2000 SapModel object
        frame_name: Frame object name
        item_type: Target scope for the operation
    
    Returns:
        `0` if successful.
    
    Example:
        select_frame(model, "1")
    """
    return set_frame_selected(model, frame_name, True, item_type)


def deselect_frame(
    model,
    frame_name: str,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Deselect a frame object.
    
    Args:
        model: SAP2000 SapModel object
        frame_name: Frame object name
        item_type: Target scope for the operation
    
    Returns:
        `0` if successful.
    
    Example:
        deselect_frame(model, "1")
    """
    return set_frame_selected(model, frame_name, False, item_type)


def select_frames(
    model,
    frame_names: List[str]
) -> int:
    """
    Select multiple frame objects.
    
    Args:
        model: SAP2000 SapModel object
        frame_names: List of frame object names
    
    Returns:
        `0` if all operations succeed.
    
    Example:
        select_frames(model, ["1", "2", "3"])
    """
    from PySap2000.com_helper import run_write_steps
    steps = [(name, lambda n=name: set_frame_selected(model, n, True)) for name in frame_names]
    return run_write_steps(steps, context="select_frames")


def deselect_frames(
    model,
    frame_names: List[str]
) -> int:
    """
    Deselect multiple frame objects.
    
    Args:
        model: SAP2000 SapModel object
        frame_names: List of frame object names
    
    Returns:
        `0` if all operations succeed.
    
    Example:
        deselect_frames(model, ["1", "2", "3"])
    """
    from PySap2000.com_helper import run_write_steps
    steps = [(name, lambda n=name: set_frame_selected(model, n, False)) for name in frame_names]
    return run_write_steps(steps, context="deselect_frames")


def is_frame_selected(
    model,
    frame_name: str
) -> bool:
    """
    Check whether a frame object is selected.
    
    Args:
        model: SAP2000 SapModel object
        frame_name: Frame object name
    
    Returns:
        `True` if selected, otherwise `False`.
    
    Example:
        if is_frame_selected(model, "1"):
            print("The frame is selected")
    """
    return get_frame_selected(model, frame_name)
