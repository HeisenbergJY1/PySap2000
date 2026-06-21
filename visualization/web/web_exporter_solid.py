# -*- coding: utf-8 -*-
"""
Backward-compatible solid web exporter backed by the Three.js viewer pipeline.
"""

from __future__ import annotations

from pathlib import Path

from .threejs import ensure_scene, write_threejs_viewer


class WebExporterSolid:
    def __init__(self, num_segments: int = 16):
        self.num_segments = num_segments

    def export(self, model_3d, output_path: str = "sap_model.html"):
        output = Path(output_path)
        output_dir = output.parent if str(output.parent) else Path(".")
        scene = ensure_scene(model_3d)
        result = write_threejs_viewer(scene, output_dir, index_name=output.name, solid=True)
        return str(result.index_path)
