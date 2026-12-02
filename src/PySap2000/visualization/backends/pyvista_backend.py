# -*- coding: utf-8 -*-
"""
PyVista backend for Scene3D rendering.
"""

from __future__ import annotations

import os
from typing import List, Tuple

import numpy as np

from ..registry import register_backend
from ..shared_geometry import compute_local_axes, frame_profile_shapes, scene_node_map


def _profile_value_key(value):
    from collections.abc import Mapping
    if isinstance(value, Mapping):
        return tuple(sorted((str(key), _profile_value_key(item)) for key, item in value.items()))
    if isinstance(value, (tuple, list)):
        return tuple(_profile_value_key(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(_profile_value_key(item) for item in value)
    return value


class PyVistaBackend:
    def __init__(self):
        try:
            import pyvista as pv
        except ImportError as exc:
            raise ImportError("PyVista backend requires 'pyvista'. Install with pysap2000[vis].") from exc
        self.pv = pv

    def create_plotter(self, **kwargs):
        plotter = self.pv.Plotter(**kwargs)
        plotter.set_background("white")
        try:
            plotter.enable_anti_aliasing("msaa")
        except Exception:
            pass
        return plotter

    def create_widget(self, scene, parent=None, **kwargs):
        try:
            from pyvistaqt import QtInteractor
        except ImportError as exc:
            raise ImportError("Qt widget support requires 'pyvistaqt'. Install with pysap2000[vis].") from exc
        widget = QtInteractor(parent=parent, **kwargs)
        self.populate_plotter(widget, scene)
        return widget

    def show(self, scene, *, solid: bool = False, **plotter_kwargs):
        plotter = self.create_plotter(**plotter_kwargs)
        self.populate_plotter(plotter, scene, solid=solid)
        plotter.show()
        return plotter

    def screenshot(
        self,
        scene,
        filename: str,
        *,
        solid: bool = False,
        window_size: Tuple[int, int] = (1920, 1080),
        **plotter_kwargs,
    ) -> str:
        plotter = self.create_plotter(off_screen=True, window_size=window_size, **plotter_kwargs)
        self.populate_plotter(plotter, scene, solid=solid)
        plotter.screenshot(filename)
        plotter.close()
        return os.path.abspath(filename)

    def populate_plotter(self, plotter, scene, *, solid: bool = False):
        if solid:
            self._add_frame_solids(plotter, scene)
        else:
            self._add_frame_lines(plotter, scene)
        self._add_areas(plotter, scene, solid=solid)
        self._add_nodes(plotter, scene)
        self._add_restraints(plotter, scene)
        plotter.add_axes()
        plotter.view_isometric()

    def _add_nodes(self, plotter, scene):
        if not scene.nodes:
            return
        cloud = self.pv.PolyData(np.asarray([node.xyz for node in scene.nodes], dtype=float))
        plotter.add_mesh(cloud, color="#FF0000", point_size=6.0, render_points_as_spheres=True, label="Nodes")

    def _add_frame_lines(self, plotter, scene):
        mesh = self.build_frame_lines(scene)
        if mesh is None:
            return
        plotter.add_mesh(mesh, color="#0066CC", line_width=3.0, label="Frames")

    def _add_frame_solids(self, plotter, scene):
        mesh = self.build_frame_solid_mesh(scene)
        if mesh is None or mesh.n_points == 0:
            return
        plotter.add_mesh(mesh, color="#0066CC", smooth_shading=False, label="Frames (solid)")

    def _add_areas(self, plotter, scene, *, solid: bool = False):
        mesh = self.build_area_mesh(scene)
        if mesh is None or mesh.n_points == 0:
            return
        plotter.add_mesh(
            mesh,
            color="#D7E7FF",
            opacity=0.18 if solid else 0.22,
            show_edges=not solid,
            edge_color="#0066CC",
            line_width=0.8,
            label="Areas",
        )

    def _add_restraints(self, plotter, scene):
        node_map = scene_node_map(scene)
        model_extent = self._model_extent(scene)
        support_size = max(model_extent * 0.025, 0.05)
        for restraint in scene.restraints:
            node = node_map.get(restraint.node)
            if node is None:
                continue
            all_fixed = restraint.ux and restraint.uy and restraint.uz and restraint.rx and restraint.ry and restraint.rz
            translational = restraint.ux or restraint.uy or restraint.uz
            if all_fixed:
                mesh = self._support_cross(node, support_size)
                plotter.add_mesh(mesh, color="#00CC00", line_width=2.5, label="Fixed Support")
            elif translational:
                mesh = self._support_rectangles(node, support_size)
                plotter.add_mesh(mesh, color="#00CC00", line_width=2.5, label="Pinned Support")

    def build_frame_lines(self, scene):
        node_map = scene_node_map(scene)
        points = []
        lines = []
        pt_idx = 0
        for frame in scene.frames:
            pi = node_map.get(frame.start_node)
            pj = node_map.get(frame.end_node)
            if pi is None or pj is None:
                continue
            points.append(pi)
            points.append(pj)
            lines.extend([2, pt_idx, pt_idx + 1])
            pt_idx += 2
        if not points:
            return None
        return self.pv.PolyData(np.asarray(points), lines=np.asarray(lines))

    def build_frame_solid_mesh(self, scene):
        node_map = scene_node_map(scene)
        meshes = []
        profiles = {}
        for frame in scene.frames:
            pi = node_map.get(frame.start_node)
            pj = node_map.get(frame.end_node)
            if pi is None or pj is None:
                continue
            section = scene.section_for_frame(frame)
            # Catalog definitions are immutable; equivalent inline definitions
            # share work by content even though each frame owns a frozen copy.
            key = (id(section) if section is not None else _profile_value_key(frame.section_parameters),
                   frame.section_type if section is None else section.section_type,
                   frame.local_axis_angle)
            if key not in profiles:
                profiles[key] = frame_profile_shapes(frame, section)
            for shape in profiles[key]:
                if shape["kind"] == "nonprismatic":
                    mesh = self._extrude_taper(shape["start"], shape["end"], pi, pj)
                else:
                    mesh = self._extrude_profile(shape["outer"], pi, pj)
                if mesh is not None:
                    meshes.append(mesh)
        if not meshes:
            return self.pv.PolyData()
        # Merge the complete input list in one VTK operation. Repeated pairwise
        # merging copies an ever-growing output for each member.
        return meshes[0].merge(meshes[1:]) if len(meshes) > 1 else meshes[0]

    def build_area_mesh(self, scene):
        meshes = []
        node_map = scene_node_map(scene)
        for area in scene.areas:
            pts = [node_map.get(name) for name in area.points]
            if any(pt is None for pt in pts):
                continue
            poly = self.pv.PolyData(np.asarray(pts, dtype=float))
            faces = np.hstack([[len(pts)], np.arange(len(pts), dtype=np.int64)])
            poly.faces = faces
            try:
                mesh = poly.triangulate()
            except Exception:
                continue
            if mesh.n_points > 0:
                meshes.append(mesh)
        if not meshes:
            return None
        # Merge the complete input list in one VTK operation. Repeated pairwise
        # merging copies an ever-growing output for each member.
        return meshes[0].merge(meshes[1:]) if len(meshes) > 1 else meshes[0]

    def _extrude_profile(self, profile_pts, point_i, point_j):
        n = len(profile_pts)
        if n < 3:
            return None
        _, local_y, local_z = compute_local_axes(point_i, point_j)
        vertices_i = []
        vertices_j = []
        for py, pz in profile_pts:
            offset = py * local_y + pz * local_z
            vertices_i.append(point_i + offset)
            vertices_j.append(point_j + offset)
        vertices = np.vstack([vertices_i, vertices_j])
        faces = []
        for idx in range(n):
            next_idx = (idx + 1) % n
            faces.extend([3, idx, idx + n, next_idx])
            faces.extend([3, next_idx, idx + n, next_idx + n])
        for idx in range(1, n - 1):
            faces.extend([3, 0, idx + 1, idx])
            faces.extend([3, n, n + idx, n + idx + 1])
        return self.pv.PolyData(vertices, np.asarray(faces))

    def _extrude_taper(self, start_profile, end_profile, point_i, point_j):
        if len(start_profile) < 3 or len(end_profile) < 3:
            return None
        if len(start_profile) != len(end_profile):
            target = max(len(start_profile), len(end_profile))
            start_profile = self._resample_profile(start_profile, target)
            end_profile = self._resample_profile(end_profile, target)
        _, local_y, local_z = compute_local_axes(point_i, point_j)
        vertices_i = [point_i + py * local_y + pz * local_z for py, pz in start_profile]
        vertices_j = [point_j + py * local_y + pz * local_z for py, pz in end_profile]
        vertices = np.vstack([vertices_i, vertices_j])
        n = len(start_profile)
        faces = []
        for idx in range(n):
            next_idx = (idx + 1) % n
            faces.extend([3, idx, idx + n, next_idx])
            faces.extend([3, next_idx, idx + n, next_idx + n])
        for idx in range(1, n - 1):
            faces.extend([3, 0, idx + 1, idx])
            faces.extend([3, n, n + idx, n + idx + 1])
        return self.pv.PolyData(vertices, np.asarray(faces))

    def _resample_profile(self, points: List[Tuple[float, float]], target_count: int):
        if len(points) == target_count or not points:
            return points
        cumulative = [0.0]
        for idx in range(1, len(points)):
            dy = points[idx][0] - points[idx - 1][0]
            dz = points[idx][1] - points[idx - 1][1]
            cumulative.append(cumulative[-1] + float(np.hypot(dy, dz)))
        total = cumulative[-1]
        if total < 1e-10:
            return [points[0]] * target_count
        result = []
        for sample_idx in range(target_count):
            target = sample_idx / target_count * total
            for idx in range(1, len(points)):
                if cumulative[idx] >= target:
                    segment_length = cumulative[idx] - cumulative[idx - 1]
                    if segment_length < 1e-10:
                        result.append(points[idx])
                    else:
                        ratio = (target - cumulative[idx - 1]) / segment_length
                        result.append(
                            (
                                points[idx - 1][0] + ratio * (points[idx][0] - points[idx - 1][0]),
                                points[idx - 1][1] + ratio * (points[idx][1] - points[idx - 1][1]),
                            )
                        )
                    break
            else:
                result.append(points[-1])
        return result

    def _model_extent(self, scene) -> float:
        if not scene.nodes:
            return 1.0
        coords = np.asarray([node.xyz for node in scene.nodes], dtype=float)
        extent = coords.max(axis=0) - coords.min(axis=0)
        return float(max(extent.max(), 1.0))

    def _support_cross(self, center: np.ndarray, size: float):
        segments = [
            [center + np.array([-size, 0.0, 0.0]), center + np.array([size, 0.0, 0.0])],
            [center + np.array([0.0, -size, 0.0]), center + np.array([0.0, size, 0.0])],
            [center + np.array([0.0, 0.0, -size]), center + np.array([0.0, 0.0, size])],
        ]
        return self._polyline_segments(segments)

    def _support_rectangles(self, center: np.ndarray, size: float):
        half = size * 0.8
        rect_xy = [
            center + np.array([-half, -half, 0.0]),
            center + np.array([half, -half, 0.0]),
            center + np.array([half, half, 0.0]),
            center + np.array([-half, half, 0.0]),
            center + np.array([-half, -half, 0.0]),
        ]
        rect_yz = [
            center + np.array([0.0, -half, -half]),
            center + np.array([0.0, half, -half]),
            center + np.array([0.0, half, half]),
            center + np.array([0.0, -half, half]),
            center + np.array([0.0, -half, -half]),
        ]
        segments = [[rect_xy[idx], rect_xy[idx + 1]] for idx in range(len(rect_xy) - 1)]
        segments.extend([[rect_yz[idx], rect_yz[idx + 1]] for idx in range(len(rect_yz) - 1)])
        return self._polyline_segments(segments)

    def _polyline_segments(self, segments):
        points = []
        lines = []
        index = 0
        for start, end in segments:
            points.append(start)
            points.append(end)
            lines.extend([2, index, index + 1])
            index += 2
        return self.pv.PolyData(np.asarray(points, dtype=float), lines=np.asarray(lines))


def build_area_mesh(model_data):
    from ..adapters import model_data_to_scene

    return PyVistaBackend().build_area_mesh(model_data_to_scene(model_data))


def build_solid_mesh(model_data):
    from ..adapters import model_data_to_scene

    return PyVistaBackend().build_frame_solid_mesh(model_data_to_scene(model_data))


def _factory():
    return PyVistaBackend()


register_backend("pyvista", _factory)
