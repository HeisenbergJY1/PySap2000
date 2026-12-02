"""Shared legacy coordinate adaptation; document writes stay in the scene importer."""

from dataclasses import replace
import math


def extract_compat_scene(
    model, extract, *, unit_scale=None, document=None, group=None, kinds=None
):
    """Default to automatic units; explicit scale retains raw SAP-to-document semantics."""
    original = None
    if unit_scale is not None:
        if (
            isinstance(unit_scale, bool)
            or not math.isfinite(unit_scale)
            or unit_scale <= 0
        ):
            raise ValueError(
                "unit_scale must be positive and finite, or None for automatic units"
            )
        from PySap2000.global_parameters.units import Units, UNIT_DESCRIPTIONS

        original = UNIT_DESCRIPTIONS[Units.get_present_units(model)].split("-")[1]
    options = {"group": group} if group else {}
    if kinds is not None:
        options["kinds"] = kinds
    scene = extract(model, **options)
    if original is None:
        return scene
    import Rhino
    from .host import active_document

    doc = active_document(document)
    metres = {"m": 1.0, "mm": 0.001, "cm": 0.01, "in": 0.0254, "ft": 0.3048}
    doc_metres = Rhino.RhinoMath.UnitScale(doc.ModelUnitSystem, Rhino.UnitSystem.Meters)
    if doc_metres <= 0 or not math.isfinite(doc_metres):
        raise ValueError("Set valid Rhino document units before applying unit_scale")
    factor = unit_scale * doc_metres / metres[original]
    return replace(
        scene,
        nodes=tuple(
            replace(n, x=n.x * factor, y=n.y * factor, z=n.z * factor)
            for n in scene.nodes
        ),
    )
