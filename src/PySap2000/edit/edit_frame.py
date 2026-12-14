# -*- coding: utf-8 -*-
"""
edit_frame.py - Frame editing

Wrappers for the SAP2000 `EditFrame` API.

SAP2000 API:
- `EditFrame.DivideAtDistance` - Divide by distance
- `EditFrame.DivideAtIntersections` - Divide at intersections
- `EditFrame.DivideByRatio` - Divide by ratio
- `EditFrame.Extend` - Extend
- `EditFrame.Join` - Join
- `EditFrame.Trim` - Trim
- `EditFrame.ChangeConnectivity` - Change connectivity
"""

from PySap2000._mutation import invalidate_table_metadata, invalidate_creation_names

from PySap2000.com_helper import com_ret
from ._outputs import divided_names, merged_name

from typing import List, Tuple


def divide_frame_at_distance(model, name: str, dist: float, i_end: bool = True) -> Tuple[str, str]:
    """Divide a frame and return the two names in the native output array."""
    first, second = divided_names(model, "EditFrame.DivideAtDistance", name,
                                  lambda: model.EditFrame.DivideAtDistance(name, dist, i_end, []), size=2)
    return first, second


def divide_frame_at_intersections(model, name: str) -> List[str]:
    """
    Divide a frame at intersections
    
    Args:
        model: SAP2000 SapModel object
        name: Frame name
        
    Returns:
        List of resulting frame object names
    """
    return divided_names(model, "EditFrame.DivideAtIntersections", name,
                         lambda: model.EditFrame.DivideAtIntersections(name, 0, []))


def divide_frame_by_ratio(
    model,
    name: str,
    num_segments: int = 2,
    ratio: float = 1.0
) -> List[str]:
    """
    Divide a frame by ratio
    
    Args:
        model: SAP2000 SapModel object
        name: Frame name
        num_segments: Number of segments
        ratio: Last/First length ratio (`1.0` = equal segments)
        
    Returns:
        List of resulting frame object names
    """
    if type(num_segments) is not int or num_segments < 2:
        raise ValueError("num_segments must be an integer of at least two")
    return divided_names(model, "EditFrame.DivideByRatio", name,
                         lambda: model.EditFrame.DivideByRatio(name, num_segments, ratio, []),
                         size=num_segments)


def extend_frame(
    model,
    name: str,
    i_end: bool,
    extend_to_name: str
) -> int:
    """
    Extend a frame
    
    Args:
        model: SAP2000 SapModel object
        name: Frame name
        i_end: `True` extend I end, `False` extend J end
        extend_to_name: Target object name for extension
        
    Returns:
        `0` on success
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.EditFrame.Extend(name, i_end, not i_end, extend_to_name), context="EditFrame.Extend")


def join_frame(model, name1: str, name2: str) -> str:
    """
    Join two frames
    
    Args:
        model: SAP2000 SapModel object
        name1: First frame name
        name2: Second frame name
        
    Returns:
        Resulting frame name after join
    """
    return merged_name(model, "FrameObj", "EditFrame.Join", [name1, name2],
                       lambda: model.EditFrame.Join(name1, name2))


def trim_frame(
    model,
    name: str,
    i_end: bool,
    trim_to_name: str
) -> int:
    """
    Trim a frame
    
    Args:
        model: SAP2000 SapModel object
        name: Frame name
        i_end: `True` trim I end, `False` trim J end
        trim_to_name: Target object name for trim
        
    Returns:
        `0` on success
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.EditFrame.Trim(name, i_end, not i_end, trim_to_name), context="EditFrame.Trim")


def change_frame_connectivity(
    model,
    name: str,
    point_i: str,
    point_j: str
) -> int:
    """
    Change frame connectivity
    
    Args:
        model: SAP2000 SapModel object
        name: Frame name
        point_i: I-end point name
        point_j: J-end point name
        
    Returns:
        `0` on success
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.EditFrame.ChangeConnectivity(name, point_i, point_j), context="EditFrame.ChangeConnectivity")
