"""Compatibility helpers used by SpanCoreLink category-import commands."""

from collections import Counter
from PySap2000.geometry.element_geometry import Model3D
from .rhino_builder import RhinoBuilder


def build_elements_by_category(
    category_elements, category_colors, root_layer, create_solid, *, document=None, source_id=None
):
    """Use the public scene importer; keep the historical (guids, stats) result."""
    guids = []
    stats = Counter(total=0, success=0, failed=0)
    builder = RhinoBuilder(document)
    for category, elements in category_elements.items():
        model = Model3D(elements=list(elements), model_name=str(category))
        layer = root_layer + "::" + str(category).replace("::", "_")
        result = builder.build_model(
            model,
            layer_name=layer,
            create_solid=create_solid,
            organize_by_group=False,
            organize_by_type=False,
            source_id=(source_id or "legacy-categories:" + root_layer) + ":" + str(category),
            color_override=category_colors.get(category, (128, 128, 128)),
        )
        guids.extend(result["guids"])
        stats.update({key: result["stats"].get(key, 0) for key in ("total", "success", "failed")})
    return guids, dict(stats)


def delete_old_layer(layer_name, *, document=None):
    """Clear library-owned geometry below a layer; retain unrelated Rhino objects."""
    from .scene_builder import clear_imported

    return clear_imported(document=document, layer_name=layer_name, include_children=True)
