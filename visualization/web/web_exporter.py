# -*- coding: utf-8 -*-
"""
Backward-compatible web exporter backed by the Three.js viewer pipeline.
"""

from __future__ import annotations

from pathlib import Path

from .threejs import ensure_scene, write_threejs_viewer


class WebExporter:
    """Export a Model3D or Scene3D into a static Three.js viewer."""

    def export(self, model_3d, output_path: str = "sap_model.html"):
        output = Path(output_path)
        output_dir = output.parent if str(output.parent) else Path(".")
        scene = ensure_scene(model_3d)
        result = write_threejs_viewer(scene, output_dir, index_name=output.name, solid=False)
        return str(result.index_path)
