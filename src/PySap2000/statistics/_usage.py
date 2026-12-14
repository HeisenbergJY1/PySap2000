"""Validated reads shared by material-quantity calculations (display inputs, SI outputs)."""

from PySap2000._names import normalize_names
from PySap2000._quantities import fail, mass_density, number, section_properties
from PySap2000.com_helper import read_name_list, required_fields, valid_name, valid_numbers
from PySap2000.database_tables import DatabaseTables
from PySap2000.database_tables._required import object_rows
from PySap2000.global_parameters import UnitConversion, Units
from PySap2000.group import Group, GroupObjectType
from PySap2000.section.frame_section import FrameSectionType, frame_material, read_section_type
from PySap2000.structure_core import MaterialSymmetryType, MaterialType

from .material_usage import MaterialQuantity, MaterialUsage


def _material_type(model, material):
    kind, _ = required_fields(
        "PropMaterial.GetTypeOAPI",
        material,
        lambda: model.PropMaterial.GetTypeOAPI(material),
        2,
        validate=lambda kind, symmetry: (
            type(kind) is int and kind in MaterialType._value2member_map_
            and type(symmetry) is int and symmetry in MaterialSymmetryType._value2member_map_
        ),
    )
    return MaterialType(kind)


def _read_section(model, kind, name, section):
    if kind == "Frame":
        shape = read_section_type(model, section)
        if shape == FrameSectionType.VARIABLE:
            raise fail(
                name,
                "PropFrame.GetTypeOAPI",
                "Nonprismatic mass requires segment integration",
                section=section,
                section_type=shape,
                native_return_code=0,
            )
        # Resolve the base material lazily. All members may have overrides.
        return section_properties(model, section)[0], None, shape
    material, area = required_fields(
        "PropCable.GetProp",
        section,
        lambda: model.PropCable.GetProp(section),
        5,
        validate=lambda mat, a, *_: valid_name(mat) and valid_numbers(a) and a >= 0,
    )[:2]
    return area, material, None


def _add_group(mapping, key, mass, volume):
    if volume is None:
        mapping[key] = number(mapping.get(key, 0.0) + mass, key, "group mass in kg")
    else:
        if key not in mapping:
            mapping[key] = MaterialQuantity()
        mapping[key]._add(key, volume, mass)


def calculate(model, kind, requested, group_by, result, *, object_weights=None, material_type=None):
    detailed = isinstance(result, MaterialUsage)
    if group_by not in (None, "section", "material", "group") and not (detailed and group_by == "type"):
        raise ValueError(f"Unknown group_by option: {group_by!r}")
    if requested is not None:
        requested = normalize_names(requested)
        if not requested:
            return result
    with DatabaseTables.read_scope(model):
        available = read_name_list(model, kind + "Obj")
        target = available if requested is None else requested
        if not target:
            return result
        missing = set(target) - set(available)
        if missing:
            raise fail(sorted(missing), kind + "Obj.GetNameList", "Requested objects do not exist")
        scale = UnitConversion.from_units(Units.get_present_units(model))
        lengths = object_rows(model, "Connectivity - " + kind, kind, ("Length",), target)
        section_field = "AnalSect" if kind == "Frame" else "CableSect"
        required = (section_field, "MatProp") if kind == "Frame" else (section_field,)
        assignments = object_rows(
            model,
            kind + " Section Assignments",
            kind,
            required,
            target,
            optional=("MatProp",) if kind == "Cable" else (),
        )
        sections, types, densities = {}, {}, {}
        weights, volumes = {}, {}
        for name in target:
            length = number(lengths[name]["Length"], name, "length")
            assignment = assignments[name]
            section = assignment[section_field]
            if section not in sections:
                sections[section] = _read_section(model, kind, name, section)
            area, material, shape = sections[section]
            override = assignment.get("MatProp")
            if override and override != "Default":
                material = override
            elif kind == "Frame" and material is None:
                material = frame_material(model, section, name, kind=shape)
                sections[section] = (area, material, shape)
            if not material:
                raise fail(name, "section material", "Material name unavailable", section=section)
            if detailed or material_type is not None:
                if material not in types:
                    types[material] = _material_type(model, material)
                if material_type is not None and types[material] != material_type:
                    continue
            if material not in densities:
                densities[material] = mass_density(model, material)
            length_m = scale.length_to_m(length)
            kg_per_m = scale.mass_per_length_to_kg_m(area, densities[material])
            mass = number(kg_per_m * length_m, name, "mass in kg")
            volume = None
            if detailed:
                volume = number(scale.area_to_m2(area) * length_m, name, "volume in m³")
                result._add(name, volume, mass)
                _add_group(result.by_type, types[material], mass, volume)
            else:
                result.total = number(result.total + mass, name, "total mass in kg")
            if group_by == "section":
                _add_group(result.by_section, section, mass, volume)
            elif group_by == "material":
                _add_group(result.by_material, material, mass, volume)
            if object_weights is not None or group_by == "group":
                weights[name] = mass
                if detailed:
                    volumes[name] = volume
        if group_by == "group" and weights:
            object_type = GroupObjectType.FRAME if kind == "Frame" else GroupObjectType.CABLE
            for group in read_name_list(model, "GroupDef"):
                for typ, name in Group(name=group).get_assignments_raw(model):
                    if typ == object_type and name in weights:
                        _add_group(result.by_group, group, weights[name], volumes.get(name))
    if object_weights is not None:
        object_weights.update(weights)
    return result
