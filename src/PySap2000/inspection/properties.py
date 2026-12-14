"""Section assignments, direct usage and supported material/shape sanity checks."""

from __future__ import annotations

from ..com_helper import read_name_list, valid_numbers
from .reads import (
    read_assignment,
    read_material_properties,
    read_section,
)
from .types import Check


def assignment(model, kind, name):
    values = read_assignment(model, kind, name)
    return [v for v in values if v.strip().casefold() not in ("", "none", "null")]


def _normalized(values, conversion):
    # MPa, kN/m³ and kg/m³ respectively (seconds are invariant).
    values = values.copy()
    for key in ("elastic_modulus", "shear_modulus"):
        if key in values:
            values[key] *= conversion.force_n / conversion.length_m**2 / 1e6
    values["weight_density"] *= conversion.force_n / conversion.length_m**3 / 1000
    values["mass_density"] = conversion.mass_density_to_kg_m3(values["mass_density"])
    return values


def check_properties(run):
    local = run.local
    detail = [Check.SECTION_MATERIALS, Check.SECTION_DIMENSIONS] + (
        [Check.MATERIAL_PROPERTIES] if local else []
    )
    if local:
        run.gap((Check.UNASSIGNED_SECTIONS,), "Unused sections require all scope.")
    materials = None
    if run.wants(Check.SECTION_MATERIALS, Check.MATERIAL_PROPERTIES):
        materials = run.read(
            (Check.SECTION_MATERIALS, Check.MATERIAL_PROPERTIES),
            "Material catalog",
            lambda model: set(read_name_list(model, "PropMaterial")),
        )
    referenced = set()
    for kind, rule in [("frame", Check.FRAME_ASSIGNMENTS), ("area", Check.AREA_ASSIGNMENTS)]:
        if local and not run.targets[kind]:
            continue
        if not run.wants(rule, *detail) and (local or not run.wants(Check.UNASSIGNED_SECTIONS)):
            continue
        catalog = run.read(
            (rule, *detail, Check.UNASSIGNED_SECTIONS),
            f"{kind} section catalog",
            lambda model, kind=kind: set(read_name_list(model, "Prop" + kind.title())),
        )
        used = set()
        complete = True
        if run.wants(rule, Check.UNASSIGNED_SECTIONS) or local:
            for name in sorted(run.targets[kind]):
                refs = run.read(
                    (rule, Check.UNASSIGNED_SECTIONS, *(detail if local else ())),
                    f"{kind} {name} assignment",
                    assignment,
                    kind,
                    name,
                )
                if refs is None:
                    complete = False
                    continue
                used.update(refs)
                if catalog is None and refs:
                    continue
                run.assessed(rule)
                if not refs or any(ref not in catalog for ref in refs):
                    run.found(rule, kind, [name], assigned_sections=refs)
                    if local:
                        run.gap(detail, f"{kind} {name} has no resolvable section.")
        if catalog is None:
            continue
        if not local and complete and run.wants(Check.UNASSIGNED_SECTIONS):
            run.assessed(Check.UNASSIGNED_SECTIONS, len(catalog))
            for name in sorted(catalog - used):
                run.found(Check.UNASSIGNED_SECTIONS, kind + "_section", [name], direct_assignments=0)
        if not run.wants(*detail):
            continue
        for name in sorted(catalog & used if local else catalog):
            obj = kind + "_section"
            shape = run.read(
                detail, f"{obj} {name}: unsupported or unreadable shape", read_section, kind, name
            )
            if shape is None:
                continue
            material, dims = shape
            referenced.add(material)
            if materials is not None:
                run.assessed(Check.SECTION_MATERIALS)
                if material not in materials:
                    run.found(Check.SECTION_MATERIALS, obj, [name], material=material)
                    if local:
                        run.gap((Check.MATERIAL_PROPERTIES,), f"Unresolved material: {material}")
            if not run.wants(Check.SECTION_DIMENSIONS):
                continue
            mm = run.conversion.length_m * 1000
            if not valid_numbers(*(v * mm for v in dims.values())):
                run.gap((Check.SECTION_DIMENSIONS,), f"Dimension overflow: {obj} {name}")
            elif not dims:
                run.gap((Check.SECTION_DIMENSIONS,), f"No supported dimensions: {obj} {name}")
            else:
                run.assessed(Check.SECTION_DIMENSIONS)
                if any(value <= 0 for value in dims.values()):
                    run.found(
                        Check.SECTION_DIMENSIONS,
                        obj,
                        [name],
                        dimensions_mm={k: v * mm for k, v in dims.items()},
                    )
    if run.wants(Check.MATERIAL_PROPERTIES) and materials is not None:
        for name in sorted(materials & referenced if local else materials):
            values = run.read(
                (Check.MATERIAL_PROPERTIES,),
                f"Material {name}: unsupported or unreadable values",
                read_material_properties,
                name,
            )
            if values is None:
                continue
            values = _normalized(values, run.conversion)
            if not valid_numbers(*values.values()):
                run.gap((Check.MATERIAL_PROPERTIES,), f"Material {name}: conversion overflow.")
                continue
            run.assessed(Check.MATERIAL_PROPERTIES)
            if (
                values["elastic_modulus"] <= 0
                or ("shear_modulus" in values and values["shear_modulus"] <= 0)
                or ("poisson_ratio" in values and not -1 < values["poisson_ratio"] < 0.5)
                or values["weight_density"] < 0
                or values["mass_density"] < 0
            ):
                run.found(Check.MATERIAL_PROPERTIES, "material", [name], values=values)
