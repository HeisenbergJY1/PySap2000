# -*- coding: utf-8 -*-
"""
Rhino visualization entrypoints.
"""

__all__ = [
    "RhinoBuilder",
    "DisplayOptions",
    "RhinoPreview",
    "preview_scene",
    "clear_preview",
    "import_scene",
    "import_current_sap_scene",
    "clear_imported",
    "RhinoSceneBuilder",
    "draw_sap_points_in_rhino",
    "extract_group_frame_info",
    "draw_areas_in_rhino",
    "run_group_frame_info",
    "rhino_utils",
]


def __getattr__(name):
    if name == "DisplayOptions":
        from .scene_geometry import DisplayOptions
        return DisplayOptions
    if name in {"RhinoPreview","preview_scene","clear_preview"}:
        from . import display
        return getattr(display,name)
    if name in {"import_scene","clear_imported"}:
        from . import scene_builder
        return getattr(scene_builder,name)
    if name == "import_current_sap_scene":
        from .sap_scene import import_current_sap_scene
        return import_current_sap_scene
    if name == "RhinoBuilder":
        from .rhino_builder import RhinoBuilder
        return RhinoBuilder
    if name == "RhinoSceneBuilder":
        from .scene_builder import RhinoSceneBuilder
        return RhinoSceneBuilder
    if name == "draw_sap_points_in_rhino":
        from .draw_points import draw_sap_points_in_rhino
        return draw_sap_points_in_rhino
    if name == "extract_group_frame_info":
        from .group_frame_info import extract_group_frame_info
        return extract_group_frame_info
    if name == "draw_areas_in_rhino":
        from .draw_areas import draw_areas_in_rhino
        return draw_areas_in_rhino
    if name == "run_group_frame_info":
        from .group_frame_info import run_group_frame_info
        return run_group_frame_info
    if name == "rhino_utils":
        import importlib
        return importlib.import_module(".rhino_utils",__name__)
    raise AttributeError(f"module '{__name__}' has no attribute '{name}'")
