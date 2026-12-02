"""Required state readbacks used after successful object writes."""
from PySap2000.com_helper import readback_data


def fields(result, names, context):
    return dict(zip(names, readback_data(result, len(names), context=context)))


def guid_state(api, name):
    state = fields(api.GetGUID(name), ("guid",), "GetGUID")
    if not isinstance(state["guid"], str) or not state["guid"]:
        raise ValueError("GetGUID returned an empty or invalid GUID")
    return state


def group_state(api, name):
    count, groups = readback_data(api.GetGroupAssign(name), 2, context="GetGroupAssign")
    if not isinstance(groups, (list, tuple)) or len(groups) != count:
        raise ValueError("GetGroupAssign returned invalid groups")
    return {"groups": list(groups)}


def modifier_state(api, name, count):
    values, = readback_data(api.GetModifiers(name), 1, context="GetModifiers")
    if not isinstance(values, (tuple, list)) or len(values) != count:
        raise ValueError("GetModifiers returned invalid modifiers")
    return list(values)


def cable_state(api, name):
    from PySap2000.cable.enums import CableType
    from PySap2000.structure_core.cable import CableParameters
    raw = readback_data(api.GetCableData(name), 7, context="GetCableData")
    kind, segments, weight, load, deformed, frames, parameters = raw
    if not isinstance(parameters, (list, tuple)) or len(parameters) != 11:
        raise ValueError("GetCableData returned invalid parameters")
    try:
        value_index = {1: 0, 2: 1, 3: 0, 4: 1, 5: 2, 6: 7, 7: 8, 8: 9, 9: 10}[kind]
    except KeyError as exc:
        raise ValueError(f"Unsupported cable type returned by SAP2000: {kind}") from exc
    value = parameters[value_index]
    state = dict(cable_type=CableType(kind), num_segs=segments, added_weight=weight,
                 projected_load=load, use_deformed_geom=deformed, model_using_frames=frames,
                 parameters=CableParameters(*parameters), cable_value=value)
    return state


def link_fd_state(api, name):
    value, = readback_data(api.GetPropertyFD(name), 1, context="GetPropertyFD")
    return {"fd_property_name": value if value and value != "None" else None}


def area_advanced_state(api, name):
    from PySap2000.structure_core.area import AreaLocalAxesAdvanced, PlaneRefVectorOption
    values = list(readback_data(api.GetLocalAxesAdvanced(name), 7, context="GetLocalAxesAdvanced"))
    values[2] = PlaneRefVectorOption(values[2])
    for i in (4, 5, 6): values[i] = tuple(values[i])
    return {"local_axes_advanced": AreaLocalAxesAdvanced(*values)}


def area_mesh_state(api, name):
    from PySap2000.structure_core.area import AreaAutoMesh, AreaMeshType
    values = list(readback_data(api.GetAutoMesh(name), 17, context="GetAutoMesh"))
    values[0] = AreaMeshType(values[0])
    return {"auto_mesh": AreaAutoMesh(*values)}


def area_spring_state(api, name):
    from PySap2000.structure_core.area import (AreaSpring, AreaSpringType,
        AreaSimpleSpringType, AreaSpringLocalOneType)
    data = readback_data(api.GetSpring(name), 14, context="GetSpring")
    count = data[0]
    if not isinstance(count, int) or count < 0:
        raise ValueError("GetSpring returned an invalid count")
    for column in data[1:]:
        if not isinstance(column, (list, tuple)) or len(column) != count:
            raise ValueError("GetSpring returned inconsistent columns")
    springs = []
    for i in range(count):
        springs.append(AreaSpring(AreaSpringType(data[1][i]), data[2][i],
            AreaSimpleSpringType(data[3][i]), data[4][i], data[5][i],
            AreaSpringLocalOneType(data[6][i]), data[7][i], data[8][i],
            (data[9][i], data[10][i], data[11][i]), data[13][i]))
    return {"springs": springs}


def area_thickness_state(api, name):
    from PySap2000.structure_core.area import AreaThicknessType
    kind, pattern, scale, values = readback_data(api.GetThickness(name), 4, context="GetThickness")
    return dict(thickness_type=AreaThicknessType(kind), thickness_pattern=pattern,
                thickness_pattern_sf=scale, thickness=list(values))


def area_offset_state(api, name):
    from PySap2000.structure_core.area import AreaOffsetType
    kind, pattern, scale, values = readback_data(api.GetOffsets(name), 4, context="GetOffsets")
    return dict(offset_type=AreaOffsetType(kind), offset_pattern=pattern,
                offset_pattern_sf=scale, offsets=list(values))
