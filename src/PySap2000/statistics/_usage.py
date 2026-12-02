"""Validated reads shared by material-quantity calculations (all values in N-m-C)."""
import math

from PySap2000.com_helper import com_ret
from PySap2000.database_tables import DatabaseTables
from PySap2000.exceptions import COMError


def fail(obj, operation, message, **details):
    return COMError(message, details={"object": obj, "operation": operation, **details})


def read(operation, obj, callback, min_fields):
    try:
        raw = callback()
        code = com_ret(raw, context=operation)
        if code:
            raise fail(obj, operation, "Cannot read required quantity data", return_code=code)
        if not isinstance(raw, (tuple, list)) or len(raw) < min_fields + 1:
            raise fail(obj, operation, "Malformed quantity data")
        return raw[:-1]
    except COMError as exc:
        exc.details.update(object=obj, operation=operation)
        raise
    except Exception as exc:
        raise fail(obj, operation, "Cannot read required quantity data", error=str(exc)) from exc


def number(value, obj, operation):
    try:
        result = float(value)
        if not math.isfinite(result) or result < 0:
            raise ValueError("expected a finite nonnegative value")
        return result
    except (TypeError, ValueError, OverflowError) as exc:
        raise fail(obj, operation, "Invalid quantity value", value=value) from exc


def names(model, kind):
    values = read(kind + "Obj.GetNameList", kind,
                  lambda: getattr(model, kind + "Obj").GetNameList(0, []), 2)
    count, items = values[:2]
    if not isinstance(count, int) or count < 0 or not isinstance(items, (list, tuple)) or count != len(items):
        raise fail(kind, kind + "Obj.GetNameList", "Invalid object-name list")
    return list(items)


def rows(model, key, required, objects):
    try:
        table = DatabaseTables.get_table_for_display(model, key, list(required))
        if table is None:
            raise fail(objects, key, "Required table unavailable")
        table.validate()
        missing = set(required) - set(table.field_keys)
        if missing:
            raise fail(objects, key, "Required table fields unavailable", fields=sorted(missing))
        return table.iter_dicts(required)
    except COMError as exc:
        exc.details.update(object=objects, operation=key)
        raise
    except Exception as exc:
        raise fail(objects, key, "Cannot read required table", error=str(exc)) from exc


def frame_material(model, section, obj):
    kind = read("PropFrame.GetTypeOAPI", obj, lambda: model.PropFrame.GetTypeOAPI(section), 1)[0]
    methods = {8: "GetRectangle", 9: "GetCircle", 7: "GetPipe", 6: "GetTube_1",
               1: "GetISection_1", 4: "GetAngle_1", 2: "GetChannel_2",
               3: "GetTee_1", 5: "GetDblAngle_2", 11: "GetDblChannel_1",
               10: "GetGeneral", 13: "GetSDSection"}
    if kind not in methods:
        raise fail(obj, "section material", "Unsupported section type for quantity calculation",
                   section=section, section_type=kind)
    method = methods[kind]
    # GetSDSection starts at MatProp; shape getters and GetGeneral start at FileName.
    material_index, fields = (0, 8) if kind == 13 else (1, 19) if kind == 10 else (1, 2)
    return read("PropFrame." + method, obj,
                lambda: getattr(model.PropFrame, method)(section), fields)[material_index]


def calculate(model, kind, requested, group_by, result, *, object_weights=None):
    from PySap2000.global_parameters.units import Units, UnitSystem
    if requested is not None and len(requested) == 0:
        return result
    with Units.temporary(model, UnitSystem.N_M_C), DatabaseTables.read_scope(model):
        available = names(model, kind)
        target = available if requested is None else list(dict.fromkeys(str(n) for n in requested))
        if not target:
            return result
        missing = set(target) - set(available)
        if missing:
            raise fail(sorted(missing), kind + "Obj.GetNameList", "Requested objects do not exist")
        lengths = rows(model, "Connectivity - " + kind, (kind, "Length"), target)
        section_field = "AnalSect" if kind == "Frame" else "CableSect"
        assignment_key = kind + " Section Assignments"
        required = (kind, section_field, "MatProp") if kind == "Frame" else (kind, section_field)
        assignments = rows(model, assignment_key, required, target)
        lengths = {row[kind]: row["Length"] for row in lengths}
        assignments = {row[kind]: row for row in assignments}
        sections, materials, weights = {}, {}, {}
        for name in target:
            if name not in lengths or name not in assignments:
                raise fail(name, "quantity tables", "Object missing from required table")
            length = number(lengths[name], name, "length")
            assignment = assignments[name]
            section = assignment[section_field]
            if not section:
                raise fail(name, assignment_key, "Object has no section")
            if section not in sections:
                if kind == "Frame":
                    area = read("PropFrame.GetSectProps", name,
                                lambda: model.PropFrame.GetSectProps(section), 12)[0]
                    sections[section] = (number(area, name, "section area"), None)
                else:
                    material, area = read("PropCable.GetProp", name,
                                          lambda: model.PropCable.GetProp(section), 5)[:2]
                    sections[section] = (number(area, name, "section area"), material)
            area, material = sections[section]
            override = assignment.get("MatProp")
            if kind == "Frame":
                if override and override != "Default":
                    material = override
                else:
                    if material is None:
                        material = frame_material(model, section, name)
                        sections[section] = (area, material)
            if not material:
                raise fail(name, "section material", "Material name unavailable", section=section)
            if material not in materials:
                raw = read("PropMaterial.GetWeightAndMass", name,
                           lambda: model.PropMaterial.GetWeightAndMass(material), 2)
                materials[material] = number(raw[1], name, "mass density")
            mass = area * materials[material] * length
            weights[name] = mass
            result.total += mass
            mapping = result.by_section if group_by == "section" else result.by_material if group_by == "material" else None
            if mapping is not None:
                key = section if group_by == "section" else material
                mapping[key] = mapping.get(key, 0.) + mass
        if group_by == "group":
            groups = read("GroupDef.GetNameList", target, lambda: model.GroupDef.GetNameList(0, []), 2)[1]
            for group in groups:
                raw = read("GroupDef.GetAssignments", target, lambda: model.GroupDef.GetAssignments(group, 0, [], []), 3)
                count, types, members = raw[:3]
                if len(types) != count or len(members) != count:
                    raise fail(target, "GroupDef.GetAssignments", "Malformed group membership", group=group)
                object_type = 2 if kind == "Frame" else 3
                mass = sum(weights.get(name, 0.) for typ, name in zip(types, members) if typ == object_type)
                if mass > 0:
                    result.by_group[group] = mass
    if object_weights is not None:
        object_weights.update(weights)
    return result
