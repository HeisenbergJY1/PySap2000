# -*- coding: utf-8 -*-
"""
Shared geometry helpers for visualization backends.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple, TYPE_CHECKING

if TYPE_CHECKING:
    import numpy as np


from PySap2000.geometry.section_profile import NonPrismaticProfile, SDProfile, create_profile_from_sap_section, rotate_profile_points

from .scene import Scene3D, SceneArea, SceneFrame, SectionDefinition


def compute_local_axes(start: np.ndarray, end: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    import numpy as np
    axis = end - start
    length = np.linalg.norm(axis)
    if length < 1e-10:
        return (
            np.array([1.0, 0.0, 0.0], dtype=float),
            np.array([0.0, 1.0, 0.0], dtype=float),
            np.array([0.0, 0.0, 1.0], dtype=float),
        )
    local_x = axis / length
    up = np.array([0.0, 0.0, 1.0], dtype=float) if abs(local_x[2]) < 0.9 else np.array([1.0, 0.0, 0.0], dtype=float)
    local_y = np.cross(up, local_x)
    local_y /= max(np.linalg.norm(local_y), 1e-10)
    local_z = np.cross(local_x, local_y)
    local_z /= max(np.linalg.norm(local_z), 1e-10)
    return local_x, local_y, local_z


def scene_node_map(scene: Scene3D) -> Dict[str, np.ndarray]:
    import numpy as np
    return {node.name: np.asarray(node.xyz, dtype=float) for node in scene.nodes}


def frame_profile_shapes(frame: SceneFrame, section: Optional[SectionDefinition], num_segments: int = 16):
    params = dict(section.parameters) if section else dict(frame.section_parameters)
    section_type = section.section_type if section else frame.section_type
    profile = create_profile_from_sap_section(section_type, params)
    return normalize_profile_shapes(profile, frame.local_axis_angle, num_segments)


def normalize_profile_shapes(profile, local_axis_angle: float, num_segments: int):
    shapes: List[dict] = []

    if isinstance(profile, SDProfile) and profile.shapes:
        for shape in profile.get_all_shapes():
            outer = rotate_profile_points(shape.points, local_axis_angle) if local_axis_angle else shape.points
            inner = rotate_profile_points(shape.inner_points, local_axis_angle) if local_axis_angle and shape.inner_points else shape.inner_points
            shapes.append({"outer": outer, "inner": inner, "kind": "sd"})
        return shapes

    if isinstance(profile, NonPrismaticProfile):
        for endpoint in (profile.start_profile, profile.end_profile):
            if isinstance(endpoint, SDProfile):
                raise ValueError("Section Designer nonprismatic geometry is not supported")
            inner = getattr(endpoint, "get_inner_profile_points", None)
            if inner is not None and inner(num_segments):
                raise ValueError("Hollow nonprismatic geometry is not supported; use an axis line")
        start = profile.get_start_profile_points(num_segments)
        end = profile.get_end_profile_points(num_segments)
        if local_axis_angle:
            start = rotate_profile_points(start, local_axis_angle)
            end = rotate_profile_points(end, local_axis_angle)
        shapes.append({"start": start, "end": end, "kind": "nonprismatic"})
        return shapes

    outer = profile.get_profile_points(num_segments)
    inner = profile.get_inner_profile_points(num_segments) if hasattr(profile, "get_inner_profile_points") else None
    if local_axis_angle:
        outer = rotate_profile_points(outer, local_axis_angle)
        if inner:
            inner = rotate_profile_points(inner, local_axis_angle)
    shapes.append({"outer": outer, "inner": inner, "kind": "prismatic"})
    return shapes


def area_vertices(scene: Scene3D, area: SceneArea) -> Optional[np.ndarray]:
    import numpy as np
    node_map = scene_node_map(scene)
    vertices = [node_map.get(point_name) for point_name in area.points]
    if any(vertex is None for vertex in vertices):
        return None
    return np.asarray(vertices, dtype=float)
