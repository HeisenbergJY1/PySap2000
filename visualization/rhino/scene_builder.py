# -*- coding: utf-8 -*-
"""
Rhino scene builder for Scene3D.
"""

from __future__ import annotations

try:
    import rhinoscriptsyntax as rs
    RHINO_AVAILABLE = True
except ImportError:
    RHINO_AVAILABLE = False

from ..shared_geometry import frame_profile_shapes, scene_node_map


class RhinoSceneBuilder:
    def __init__(self):
        if not RHINO_AVAILABLE:
            raise ImportError("Rhino backend requires Rhino Python / rhinoscriptsyntax.")
        self.created_guids = []
        self.layer_structure = {}

    def build_scene(
        self,
        scene,
        layer_name: str = "SAP2000_Model",
        num_segments: int = 8,
        organize_by_group: bool = True,
        organize_by_type: bool = True,
        create_solid: bool = True,
    ) -> dict:
        rs.EnableRedraw(False)
        self.created_guids = []
        self.layer_structure = {}
        self._ensure_layer(layer_name)

        node_map = scene_node_map(scene)
        stats = {"total": len(scene.frames) + len(scene.areas), "frame": 0, "area": 0, "success": 0, "failed": 0}

        for frame in scene.frames:
            stats["frame"] += 1
            layer_path = self._get_layer_path(layer_name, frame.group, "Frame", organize_by_group, organize_by_type)
            self._ensure_layer(layer_path)
            rs.CurrentLayer(layer_path)
            try:
                start_pt = list(node_map[frame.start_node])
                end_pt = list(node_map[frame.end_node])
                if create_solid:
                    guid = self._build_frame_solid(scene, frame, start_pt, end_pt, num_segments)
                else:
                    guid = rs.AddLine(start_pt, end_pt)
                if guid:
                    rs.ObjectName(guid, frame.name)
                    rs.ObjectColor(guid, (0, 0, 255))
                    self.created_guids.append(guid)
                    stats["success"] += 1
                else:
                    stats["failed"] += 1
            except Exception:
                stats["failed"] += 1

        for area in scene.areas:
            stats["area"] += 1
            layer_path = self._get_layer_path(layer_name, area.group, "Area", organize_by_group, organize_by_type)
            self._ensure_layer(layer_path)
            rs.CurrentLayer(layer_path)
            try:
                pts = [list(node_map[point]) for point in area.points if point in node_map]
                if len(pts) < 3:
                    stats["failed"] += 1
                    continue
                guid = rs.AddSrfPt(pts) if create_solid else rs.AddPolyline(pts + [pts[0]])
                if guid:
                    rs.ObjectName(guid, area.name)
                    rs.ObjectColor(guid, (102, 153, 255))
                    self.created_guids.append(guid)
                    stats["success"] += 1
                else:
                    stats["failed"] += 1
            except Exception:
                stats["failed"] += 1

        rs.EnableRedraw(True)
        rs.ZoomExtents()
        return {"guids": self.created_guids, "layers": list(self.layer_structure.keys()), "stats": stats}

    def _get_layer_path(self, root_layer: str, group: str, kind: str, by_group: bool, by_type: bool) -> str:
        parts = [root_layer]
        if by_group and group:
            parts.append(group)
        if by_type:
            parts.append(kind)
        return "::".join(parts)

    def _ensure_layer(self, layer_path: str):
        if layer_path in self.layer_structure:
            return
        if not rs.IsLayer(layer_path):
            rs.AddLayer(layer_path)
        self.layer_structure[layer_path] = True

    def _build_frame_solid(self, scene, frame, start_pt, end_pt, num_segments):
        section = scene.section_catalog.get(frame.section_name)
        shapes = frame_profile_shapes(frame, section, num_segments=num_segments)
        solids = []
        for shape in shapes:
            if shape["kind"] == "nonprismatic":
                solid = self._build_nonprismatic(start_pt, end_pt, shape["start"], shape["end"])
            else:
                solid = self._extrude_profile_along_axis(shape["outer"], shape.get("inner"), start_pt, end_pt)
            if solid:
                solids.append(solid)
        if not solids:
            return None
        return solids[0]

    def _build_nonprismatic(self, start_pt, end_pt, start_profile, end_profile):
        if len(start_profile) != len(end_profile):
            target = max(len(start_profile), len(end_profile))
            start_profile = self._resample_profile(start_profile, target)
            end_profile = self._resample_profile(end_profile, target)
        direction, local_y, local_z = self._compute_local_axes(start_pt, end_pt)
        start_3d = self._profile_2d_to_3d(start_profile, start_pt, local_y, local_z)
        end_3d = self._profile_2d_to_3d(end_profile, end_pt, local_y, local_z)
        start_3d.append(start_3d[0])
        end_3d.append(end_3d[0])
        curve_start = rs.AddPolyline(start_3d)
        curve_end = rs.AddPolyline(end_3d)
        if not curve_start or not curve_end:
            return None
        try:
            loft = rs.AddLoftSrf([curve_start, curve_end])
            if loft and isinstance(loft, list):
                return loft[0]
            return loft
        finally:
            rs.DeleteObject(curve_start)
            rs.DeleteObject(curve_end)

    def _compute_local_axes(self, start_pt, end_pt):
        direction = rs.VectorCreate(end_pt, start_pt)
        direction = rs.VectorUnitize(direction)
        if abs(direction[2]) < 0.9:
            local_y = rs.VectorCrossProduct(direction, [0, 0, 1])
        else:
            local_y = rs.VectorCrossProduct(direction, [1, 0, 0])
        local_y = rs.VectorUnitize(local_y)
        local_z = rs.VectorCrossProduct(direction, local_y)
        local_z = rs.VectorUnitize(local_z)
        return direction, local_y, local_z

    def _extrude_profile_along_axis(self, outer_pts, inner_pts, start_pt, end_pt):
        _, local_y, local_z = self._compute_local_axes(start_pt, end_pt)
        outer_3d = self._profile_2d_to_3d(outer_pts, start_pt, local_y, local_z)
        outer_3d.append(outer_3d[0])
        outer_curve = rs.AddPolyline(outer_3d)
        if not outer_curve:
            return None
        path = rs.AddLine(start_pt, end_pt)
        if not path:
            rs.DeleteObject(outer_curve)
            return None
        solid = rs.ExtrudeCurve(outer_curve, path)
        rs.DeleteObject(outer_curve)
        if inner_pts and solid:
            inner_3d = self._profile_2d_to_3d(inner_pts, start_pt, local_y, local_z)
            inner_3d.append(inner_3d[0])
            inner_curve = rs.AddPolyline(inner_3d)
            if inner_curve:
                inner_solid = rs.ExtrudeCurve(inner_curve, path)
                rs.DeleteObject(inner_curve)
                if inner_solid:
                    try:
                        result = rs.BooleanDifference(solid, inner_solid, delete_input=True)
                        if result:
                            solid = result[0] if isinstance(result, list) else result
                    except Exception:
                        pass
        rs.DeleteObject(path)
        return solid

    def _profile_2d_to_3d(self, points_2d, origin, local_y, local_z):
        points_3d = []
        for y, z in points_2d:
            points_3d.append([
                origin[0] + local_y[0] * y + local_z[0] * z,
                origin[1] + local_y[1] * y + local_z[1] * z,
                origin[2] + local_y[2] * y + local_z[2] * z,
            ])
        return points_3d

    def _resample_profile(self, points: list, target_count: int) -> list:
        import math
        if len(points) == target_count or not points:
            return points
        cumulative = [0.0]
        for idx in range(1, len(points)):
            dy = points[idx][0] - points[idx - 1][0]
            dz = points[idx][1] - points[idx - 1][1]
            cumulative.append(cumulative[-1] + math.sqrt(dy * dy + dz * dz))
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
