# -*- coding: utf-8 -*-
"""
edit_area.py - Area editing

Wrappers for the SAP2000 `EditArea` API.

SAP2000 API:
- `EditArea.Divide` - Divide area objects
- `EditArea.ExpandShrink` - Expand / shrink
- `EditArea.Merge` - Merge
- `EditArea.PointAdd` - Add point
- `EditArea.PointRemove` - Remove point
- `EditArea.ChangeConnectivity` - Change connectivity
"""

from PySap2000._names import normalize_names
from PySap2000._mutation import invalidate_table_metadata, invalidate_creation_names

from PySap2000.com_helper import checked_result, com_ret
from ._outputs import divided_names, merged_name

from typing import List


def divide_area(
    model,
    name: str,
    mesh_type: int,
    num_1: int = 2,
    num_2: int = 2,
    max_size_1: float = 0.0,
    max_size_2: float = 0.0,
    point_on_edge_from_point: bool = False
) -> List[str]:
    """
    Divide area objects
    
    Args:
        model: SAP2000 SapModel object
        name: Area object name
        mesh_type: Native MeshType (1 divides by count)
        num_1: Number of divisions along local-1
        num_2: Number of divisions along local-2
        max_size_1: Maximum size along local-1
        max_size_2: Maximum size along local-2
        point_on_edge_from_point: Native PointOnEdgeFromPoint option
        
    Returns:
        List of newly created area object names
    """
    return divided_names(model, "EditArea.Divide", name, lambda: model.EditArea.Divide(
        name, mesh_type, 0, [], num_1, num_2, max_size_1, max_size_2,
        False, False, point_on_edge_from_point,
    ))


def expand_shrink_area(model, name: str, offset: float) -> int:
    """
    Expand or shrink area objects
    
    Args:
        model: SAP2000 SapModel object
        name: Area object name
        offset: Offset value (positive expands, negative shrinks)
        
    Returns:
        `0` on success
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.EditArea.ExpandShrink(name, offset), context="EditArea.ExpandShrink")


def merge_area(model, names: List[str]) -> str:
    """
    Merge area objects
    
    Args:
        model: SAP2000 SapModel object
        names: Area object names to merge
        
    Returns:
        Verified merged area name
    """
    targets = normalize_names(names)
    return merged_name(model, "AreaObj", "EditArea.Merge", targets,
                       lambda: model.EditArea.Merge(len(targets), targets))


def add_point_to_area(model, name: str = "", point_name: str = "") -> int:
    """Add midpoint joints to selected area edges.

    Select edges with AreaObj.SetSelectedEdge before calling this helper.
    The native method cannot insert an arbitrary named point.
    """
    if name or point_name:
        raise ValueError("PointAdd operates on selected area edges; named-point attachment is unsupported")
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.EditArea.PointAdd(), context="EditArea.PointAdd")


def remove_point_from_area(model, name: str = "", point_name: str = "") -> int:
    """Remove selected points from selected areas; selection is set by the caller."""
    if name or point_name:
        raise ValueError("PointRemove operates on selected areas and points; select them before calling")
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.EditArea.PointRemove(), context="EditArea.PointRemove")


def change_area_connectivity(
    model,
    name: str,
    point_names: List[str]
) -> int:
    """
    Change area object connectivity
    
    Args:
        model: SAP2000 SapModel object
        name: Area object name
        point_names: New point-name list
        
    Returns:
        `0` on success
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return checked_result(model.EditArea.ChangeConnectivity(name, len(point_names), point_names), context="EditArea.ChangeConnectivity")
