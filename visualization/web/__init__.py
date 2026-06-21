# -*- coding: utf-8 -*-
"""
Web visualization entrypoints.
"""

from __future__ import annotations

from .threejs import ThreeJSExportResult, scene_to_threejs_data, write_threejs_viewer

__all__ = [
    "ThreeJSExportResult",
    "scene_to_threejs_data",
    "write_threejs_viewer",
    "WebExporter",
    "WebExporterSolid",
    "MeshGenerator",
]


def __getattr__(name):
    if name == "WebExporter":
        from .web_exporter import WebExporter

        return WebExporter
    if name == "WebExporterSolid":
        from .web_exporter_solid import WebExporterSolid

        return WebExporterSolid
    if name == "MeshGenerator":
        from .mesh_generator import MeshGenerator

        return MeshGenerator
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")
