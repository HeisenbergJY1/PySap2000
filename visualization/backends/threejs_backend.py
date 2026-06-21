# -*- coding: utf-8 -*-
"""
Three.js backend for Scene3D.
"""

from __future__ import annotations

from pathlib import Path

from ..registry import register_backend
from ..web.threejs import ensure_scene, scene_to_threejs_data, write_threejs_viewer


class ThreeJSBackend:
    def show(self, scene, **options):
        output_dir = options.pop("output_dir", None)
        if output_dir is None:
            raise ValueError("ThreeJS backend requires output_dir for static viewer generation.")
        solid = bool(options.pop("solid", False))
        title = options.pop("title", None)
        result = write_threejs_viewer(ensure_scene(scene), output_dir, solid=solid, title=title)
        return result

    def export(self, scene, *, output_dir, solid: bool = False, title: str | None = None):
        return write_threejs_viewer(ensure_scene(scene), output_dir, solid=solid, title=title)

    def export_data(self, scene, *, solid: bool = False):
        return scene_to_threejs_data(ensure_scene(scene), solid=solid)


def _factory():
    return ThreeJSBackend()


register_backend("threejs", _factory)
