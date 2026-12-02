"""Legacy area import using the same safe scene importer as all other geometry."""

from ..extractor import extract_scene
from .scene_builder import import_scene
from .scene_geometry import DisplayOptions
from ._compat import extract_compat_scene


def draw_areas_in_rhino(
    model=None,
    unit_scale=None,
    group_name=None,
    layer_name="SAP2000_Areas",
    color=(0, 180, 0),
    organize_by_section=False,
    *,
    document=None,
):
    """Import areas; automatic units by default, legacy scaling when explicit.

    User geometry is never deleted by layer name. Current layer and redraw state
    are managed by the shared document adapter. Returns created GUIDs as before.
    """
    if model is None:
        from PySap2000 import Application

        with Application() as app:
            return draw_areas_in_rhino(
                app.model,
                unit_scale,
                group_name,
                layer_name,
                color,
                organize_by_section,
                document=document,
            )
    scene = extract_compat_scene(
        model,
        extract_scene,
        unit_scale=unit_scale,
        document=document,
        group=group_name,
        kinds={"area"},
    )
    result = import_scene(
        scene,
        document=document,
        layer_name=layer_name,
        options=DisplayOptions(kinds={"area"}, solid=True),
        organize_by_group=False,
        organize_by_type=False,
        organize_by_section=organize_by_section,
        color_override=color,
    )
    return result["guids"]


__all__ = ["draw_areas_in_rhino"]
