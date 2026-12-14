# -*- coding: utf-8 -*-
"""
auto_mesh.py - Area automatic meshing helpers.

Wraps SAP2000 `AreaObj` automatic meshing APIs.
"""

from PySap2000._mutation import invalidate_table_metadata
from PySap2000.com_helper import com_ret, required_fields, valid_numbers
from PySap2000.contracts import model_operation

from .data_classes import AreaAutoMeshData
from .enums import AreaMeshType, ItemType


def set_area_auto_mesh(
    model,
    area_name: str,
    mesh_type: AreaMeshType,
    n1: int = 2,
    n2: int = 2,
    max_size1: float = 0.0,
    max_size2: float = 0.0,
    point_on_edge_from_line: bool = False,
    point_on_edge_from_point: bool = False,
    extend_cookie_cut_lines: bool = False,
    rotation: float = 0.0,
    max_size_general: float = 0.0,
    local_axes_on_edge: bool = False,
    local_axes_on_face: bool = False,
    restraints_on_edge: bool = False,
    restraints_on_face: bool = False,
    group: str = "ALL",
    sub_mesh: bool = False,
    sub_mesh_size: float = 0.0,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Configure automatic meshing for an area object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        mesh_type: Meshing mode
            - `NO_MESH`: no meshing
            - `MESH_BY_NUMBER`: divide by counts
            - `MESH_BY_MAX_SIZE`: divide by maximum size
            - `MESH_BY_POINTS_ON_EDGE`: divide by points on edges
            - `COOKIE_CUT_BY_LINES`: cookie-cut using lines
            - `COOKIE_CUT_BY_POINTS`: cookie-cut using points
            - `GENERAL_DIVIDE`: general division
        n1, n2: Division counts for `MESH_BY_NUMBER`
        max_size1, max_size2: Maximum sizes for `MESH_BY_MAX_SIZE`
        point_on_edge_from_line: Include edge points derived from lines
        point_on_edge_from_point: Include edge points derived from points
        extend_cookie_cut_lines: Whether cookie-cut lines should be extended
        rotation: Rotation angle
        max_size_general: General maximum size
        local_axes_on_edge: Preserve local axes on edges
        local_axes_on_face: Preserve local axes on faces
        restraints_on_edge: Preserve restraints on edges
        restraints_on_face: Preserve restraints on faces
        group: Group name
        sub_mesh: Whether to generate submesh
        sub_mesh_size: Submesh size
        item_type: Target scope
        
    Returns:
        `0` on success. Nonzero indicates failure.
        
    Example:
        # Divide by count (4x4)
        set_area_auto_mesh(model, "1", AreaMeshType.MESH_BY_NUMBER, n1=4, n2=4)
        
        # Divide by maximum size
        set_area_auto_mesh(model, "1", AreaMeshType.MESH_BY_MAX_SIZE, max_size1=0.5, max_size2=0.5)
    """
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.SetAutoMesh(
        str(area_name), int(mesh_type), n1, n2, max_size1, max_size2,
        point_on_edge_from_line, point_on_edge_from_point,
        extend_cookie_cut_lines, rotation, max_size_general,
        local_axes_on_edge, local_axes_on_face,
        restraints_on_edge, restraints_on_face,
        group, sub_mesh, sub_mesh_size, int(item_type)
    ), context="AreaObj.SetAutoMesh")


def set_area_auto_mesh_data(
    model,
    area_name: str,
    data: AreaAutoMeshData,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """
    Configure area automatic meshing from a data object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        data: `AreaAutoMeshData` instance
        item_type: Target scope
        
    Returns:
        `0` on success. Nonzero indicates failure.
        
    Example:
        data = AreaAutoMeshData(mesh_type=AreaMeshType.MESH_BY_NUMBER, n1=4, n2=4)
        set_area_auto_mesh_data(model, "1", data)
    """
    invalidate_table_metadata(model)
    return com_ret(model.AreaObj.SetAutoMesh(
        str(area_name), int(data.mesh_type), data.n1, data.n2,
        data.max_size1, data.max_size2,
        data.point_on_edge_from_line, data.point_on_edge_from_point,
        data.extend_cookie_cut_lines, data.rotation, data.max_size_general,
        data.local_axes_on_edge, data.local_axes_on_face,
        data.restraints_on_edge, data.restraints_on_face,
        data.group, data.sub_mesh, data.sub_mesh_size, int(item_type)
    ), context="AreaObj.SetAutoMesh")


@model_operation(read_only=True)
def get_area_auto_mesh(model, area_name: str) -> AreaAutoMeshData:
    """All 17 automatic mesh settings, including zeros and inactive options."""
    name = str(area_name)

    def valid(*v):
        return (all(type(x) is int for x in v[:3]) and v[0] in set(AreaMeshType)
                and valid_numbers(v[3], v[4], v[8], v[9], v[16]) and isinstance(v[14], str)
                and all(type(v[i]) is bool for i in (5, 6, 7, 10, 11, 12, 13, 15)))

    kind, *values = required_fields(
        "AreaObj.GetAutoMesh", name,
        lambda: model.AreaObj.GetAutoMesh(name, 0, 0, 0, 0.0, 0.0, False, False, False, 0.0, 0.0,
                                          False, False, False, False, "", False, 0.0),
        17, validate=valid,
    )
    return AreaAutoMeshData(AreaMeshType(kind), *values)


def is_area_meshed(
    model,
    area_name: str
) -> bool:
    """
    Check whether automatic meshing is enabled for an area object.
    
    Args:
        model: SAP2000 SapModel object
        area_name: Area object name
        
    Returns:
        `True` if automatic meshing is configured, otherwise `False`.
    """
    data = get_area_auto_mesh(model, area_name)
    if data:
        return data.mesh_type != AreaMeshType.NO_MESH
    return False
