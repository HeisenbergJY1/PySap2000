# -*- coding: utf-8 -*-
"""
Rhino backend for Scene3D.
"""

from __future__ import annotations

from ..registry import register_backend


class RhinoBackend:
    def __init__(self):
        from ..rhino.scene_builder import RhinoSceneBuilder
        self.builder = RhinoSceneBuilder()

    def show(self, scene, **options):
        return self.builder.build_scene(scene, **options)


def _factory():
    return RhinoBackend()


register_backend("rhino", _factory)
