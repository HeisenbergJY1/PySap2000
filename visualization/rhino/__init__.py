# -*- coding: utf-8 -*-
"""
Rhino visualization entrypoints.
"""

__all__ = [
    "RhinoBuilder",
    "RhinoSceneBuilder",
    "draw_areas_in_rhino",
    "rhino_utils",
]


def __getattr__(name):
    if name == "RhinoBuilder":
        from .rhino_builder import RhinoBuilder
        return RhinoBuilder
    if name == "RhinoSceneBuilder":
        from .scene_builder import RhinoSceneBuilder
        return RhinoSceneBuilder
    if name == "draw_areas_in_rhino":
        from .draw_areas import draw_areas_in_rhino
        return draw_areas_in_rhino
    if name == "rhino_utils":
        from . import rhino_utils
        return rhino_utils
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")
