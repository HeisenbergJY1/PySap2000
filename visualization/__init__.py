# -*- coding: utf-8 -*-
"""
Unified visualization entrypoints for PySap2000.
"""

from __future__ import annotations

from .database_scene import extract_scene_from_database_tables
from .extractor import extract_scene
from .registry import available_backends, get_backend, register_backend
from .scene import Scene3D

# Register built-in backends on import.
from . import backends as _backends  # noqa: F401

__all__ = [
    "Scene3D",
    "available_backends",
    "extract_scene_from_database_tables",
    "extract_scene",
    "get_backend",
    "register_backend",
    "visualize",
    "WebExporter",
    "WebExporterSolid",
    "MeshGenerator",
    "RhinoBuilder",
]


def visualize(scene_or_model, backend: str = "pyvista", **options):
    scene = scene_or_model if isinstance(scene_or_model, Scene3D) else extract_scene(scene_or_model)
    return get_backend(backend).show(scene, **options)


def __getattr__(name):
    if name == "WebExporter":
        from .web import WebExporter
        return WebExporter
    if name == "WebExporterSolid":
        from .web import WebExporterSolid
        return WebExporterSolid
    if name == "MeshGenerator":
        from .web import MeshGenerator
        return MeshGenerator
    if name == "RhinoBuilder":
        from .rhino import RhinoBuilder
        return RhinoBuilder
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")
