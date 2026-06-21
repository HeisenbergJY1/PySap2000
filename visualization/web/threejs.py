# -*- coding: utf-8 -*-
"""
Three.js export helpers for Scene3D.
"""

from __future__ import annotations

import json
import math
import shutil
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

from PySap2000.geometry.element_geometry import Model3D
from PySap2000.geometry.section_profile import NonPrismaticProfile, SDProfile, create_profile_from_sap_section, rotate_profile_points

from ..adapters import model3d_to_scene
from ..scene import Scene3D


SCENE_SCHEMA = "pysap2000.threejs.scene.v1"
SCENE_VERSION = 1


@dataclass(frozen=True)
class ThreeJSExportResult:
    index_path: Path
    scene_path: Path
    assets_dir: Path
    data: dict[str, Any]

    @property
    def output_dir(self) -> Path:
        return self.index_path.parent


def ensure_scene(scene_or_model) -> Scene3D:
    if isinstance(scene_or_model, Scene3D):
        return scene_or_model
    if isinstance(scene_or_model, Model3D):
        return model3d_to_scene(scene_or_model)
    from ..extractor import extract_scene

    return extract_scene(scene_or_model)


def scene_to_threejs_data(scene: Scene3D, *, solid: bool = False) -> dict[str, Any]:
    node_map = scene.node_map
    nodes = [
        {
            "id": node.name,
            "position": _point(node.xyz),
            "groups": list(node.groups),
        }
        for node in scene.nodes
    ]

    frames = []
    for frame in scene.frames:
        start = node_map.get(frame.start_node)
        end = node_map.get(frame.end_node)
        if start is None or end is None:
            continue
        frames.append(
            {
                "id": frame.name,
                "startNode": frame.start_node,
                "endNode": frame.end_node,
                "vertices": [_point(start), _point(end)],
                "sectionName": frame.section_name,
                "sectionType": frame.section_type,
                "material": frame.material,
                "group": frame.group,
                "localAxisAngle": frame.local_axis_angle,
                "profile": _frame_profile(scene, frame),
            }
        )

    areas = []
    for area in scene.areas:
        vertices = [node_map.get(point_name) for point_name in area.points]
        if any(vertex is None for vertex in vertices):
            continue
        areas.append(
            {
                "id": area.name,
                "points": list(area.points),
                "vertices": [_point(vertex) for vertex in vertices if vertex is not None],
                "sectionName": area.section_name,
                "group": area.group,
                "localAxisAngle": area.local_axis_angle,
            }
        )

    restraints = []
    for restraint in scene.restraints:
        position = node_map.get(restraint.node)
        if position is None:
            continue
        dof = {
            "ux": restraint.ux,
            "uy": restraint.uy,
            "uz": restraint.uz,
            "rx": restraint.rx,
            "ry": restraint.ry,
            "rz": restraint.rz,
        }
        restraints.append(
            {
                "node": restraint.node,
                "position": _point(position),
                "dof": dof,
                "kind": "fixed" if all(dof.values()) else "pinned" if any(dof.values()) else "free",
            }
        )

    return {
        "schema": SCENE_SCHEMA,
        "version": SCENE_VERSION,
        "metadata": {
            "modelName": scene.metadata.model_name,
            "units": scene.metadata.units,
            "source": scene.metadata.source,
        },
        "mode": "solid" if solid else "wireframe",
        "counts": {
            "nodes": len(nodes),
            "frames": len(frames),
            "areas": len(areas),
            "restraints": len(restraints),
        },
        "bounds": _bounds([node["position"] for node in nodes]),
        "viewer": {
            "upAxis": "z",
            "geometryStrategy": "profile-extrusion",
            "defaultMode": "solid" if solid else "wireframe",
            "layers": {
                "nodes": True,
                "frames": True,
                "areas": True,
                "restraints": True,
            },
            "features": {
                "selection": True,
                "propertiesPanel": True,
                "modeToggle": True,
            },
        },
        "nodes": nodes,
        "frames": frames,
        "areas": areas,
        "restraints": restraints,
        "styles": {
            "background": "#f7f8fb",
            "node": "#d92d20",
            "frame": "#2563eb",
            "area": "#60a5fa",
            "restraint": "#16a34a",
        },
    }


def write_threejs_viewer(
    scene: Scene3D,
    output_dir: str | Path,
    *,
    index_name: str = "index.html",
    scene_name: str = "scene.json",
    title: str | None = None,
    solid: bool = False,
) -> ThreeJSExportResult:
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    assets_dir = out_dir / "assets"
    assets_dir.mkdir(exist_ok=True)

    data = scene_to_threejs_data(scene, solid=solid)
    scene_path = out_dir / scene_name
    scene_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    _copy_assets(assets_dir)
    index_path = out_dir / index_name
    index_path.write_text(
        _viewer_html(title or scene.metadata.model_name or "PySap2000 Viewer", scene_name, data),
        encoding="utf-8",
    )

    return ThreeJSExportResult(index_path=index_path, scene_path=scene_path, assets_dir=assets_dir, data=data)


def _copy_assets(assets_dir: Path) -> None:
    package = resources.files(__package__) / "assets"
    for asset_name in ("viewer.js", "three.module.min.js"):
        with resources.as_file(package / asset_name) as source:
            shutil.copyfile(source, assets_dir / asset_name)


def _viewer_html(title: str, scene_name: str, data: dict[str, Any]) -> str:
    safe_title = _escape_html(title)
    safe_scene = _escape_html(scene_name)
    inline_json = _script_json(data)
    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{safe_title}</title>
  <style>
    html, body, #viewer-root {{
      width: 100%;
      height: 100%;
      margin: 0;
    }}
    body {{
      overflow: hidden;
      font-family: Arial, sans-serif;
      background: #f7f8fb;
    }}
    #viewer-root {{
      position: relative;
    }}
  </style>
</head>
<body>
  <div id="viewer-root" data-scene-url="{safe_scene}"></div>
  <script id="scene-data" type="application/json">{inline_json}</script>
  <script type="module" src="assets/viewer.js"></script>
</body>
</html>
"""


def _bounds(points: list[list[float]]) -> dict[str, list[float]]:
    if not points:
        return {"min": [0.0, 0.0, 0.0], "max": [0.0, 0.0, 0.0], "center": [0.0, 0.0, 0.0], "size": [1.0, 1.0, 1.0]}
    mins = [min(point[idx] for point in points) for idx in range(3)]
    maxs = [max(point[idx] for point in points) for idx in range(3)]
    size = [maxs[idx] - mins[idx] for idx in range(3)]
    center = [(mins[idx] + maxs[idx]) / 2.0 for idx in range(3)]
    return {"min": mins, "max": maxs, "center": center, "size": size}


def _point(value) -> list[float]:
    return [_clean_float(value[0]), _clean_float(value[1]), _clean_float(value[2])]


def _frame_profile(scene: Scene3D, frame) -> dict[str, Any]:
    section = scene.section_catalog.get(frame.section_name)
    params = dict(section.parameters) if section else dict(frame.section_parameters)
    section_type = (section.section_type if section else frame.section_type) or ""
    profile = create_profile_from_sap_section(section_type, params)
    local_axis_angle = float(frame.local_axis_angle or 0.0)

    if isinstance(profile, NonPrismaticProfile):
        start = profile.get_start_profile_points()
        end = profile.get_end_profile_points()
        if local_axis_angle:
            start = rotate_profile_points(start, local_axis_angle)
            end = rotate_profile_points(end, local_axis_angle)
        return {
            "kind": "nonprismatic",
            "start": [[float(y), float(z)] for y, z in start],
            "end": [[float(y), float(z)] for y, z in end],
        }

    if isinstance(profile, SDProfile):
        shapes = []
        for shape in profile.get_all_shapes():
            outer = shape.points
            inner = shape.inner_points or []
            if local_axis_angle:
                outer = rotate_profile_points(outer, local_axis_angle)
                if inner:
                    inner = rotate_profile_points(inner, local_axis_angle)
            shapes.append(
                {
                    "outer": [[float(y), float(z)] for y, z in outer],
                    "inner": [[float(y), float(z)] for y, z in inner] if inner else [],
                }
            )
        return {"kind": "sd", "shapes": shapes}

    outer = profile.get_profile_points()
    inner = profile.get_inner_profile_points() if hasattr(profile, "get_inner_profile_points") else []
    if local_axis_angle:
        outer = rotate_profile_points(outer, local_axis_angle)
        if inner:
            inner = rotate_profile_points(inner, local_axis_angle)
    return {
        "kind": "prismatic",
        "outer": [[float(y), float(z)] for y, z in outer],
        "inner": [[float(y), float(z)] for y, z in inner] if inner else [],
    }


def _clean_float(value) -> float:
    number = float(value)
    if math.isfinite(number):
        return number
    return 0.0


def _escape_html(value: str) -> str:
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _script_json(data: dict[str, Any]) -> str:
    return (
        json.dumps(data, ensure_ascii=False)
        .replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )
