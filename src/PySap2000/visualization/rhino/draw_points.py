"""Legacy point import, delegated to the source-aware scene pipeline (Python 3.9)."""

from dataclasses import replace

from ..extractor import extract_scene
from .scene_builder import import_scene
from .scene_geometry import DisplayOptions
from ._compat import extract_compat_scene


def point_name_sort_key(point_name):
    text = str(point_name)
    try:
        return (0, int(text))
    except ValueError:
        return (1, text.casefold())


def draw_sap_points_in_rhino(
    model=None,
    layer_root="SAP2000_Nodes",
    clear_existing=True,
    unit_scale=None,
    show_points=False,
    *,
    document=None,
):
    """Import numbered nodes safely. None means automatic SAP/Rhino unit conversion.

    An explicit unit_scale retains the legacy raw-SAP-coordinate multiplier.
    Only same-source managed objects are replaced, never arbitrary layer contents.
    """
    if model is None:
        from PySap2000 import Application

        with Application() as app:
            return draw_sap_points_in_rhino(
                app.model,
                layer_root,
                clear_existing,
                unit_scale,
                show_points,
                document=document,
            )
    scene = extract_compat_scene(
        model, extract_scene, unit_scale=unit_scale, document=document, kinds={"point"}
    )
    scene = replace(
        scene,
        nodes=tuple(sorted(scene.nodes, key=lambda n: point_name_sort_key(n.name))),
    )
    result = import_scene(
        scene,
        document=document,
        layer_name=layer_root,
        options=DisplayOptions(
            kinds={"point"}, labels=True, point_geometry=show_points
        ),
        organize_by_group=False,
        organize_by_type=False,
        organize_by_geometry=True,
        replace_existing=clear_existing,
    )
    label_ids = result["geometry_guids"].get("text", [])
    point_ids = result["geometry_guids"].get("point", [])
    stats = dict(result["stats"], labels=len(label_ids), points=len(point_ids))
    return dict(
        label_ids=label_ids,
        point_ids=point_ids,
        layers=result["layers"],
        stats=stats,
        issues=result["issues"],
        status=result.get("status", "success"),
    )


__all__ = ["draw_sap_points_in_rhino", "point_name_sort_key"]
