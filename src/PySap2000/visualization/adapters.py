# -*- coding: utf-8 -*-
"""
Adapters between legacy model data and Scene3D.
"""

from __future__ import annotations

from collections import Counter

from PySap2000.geometry.element_geometry import CableElement3D, FrameElement3D, Model3D

from .scene import (
    Scene3D,
    SceneArea,
    SceneFrame,
    SceneMetadata,
    SceneNode,
    SceneRestraint,
    SectionDefinition,
)


def model_data_to_scene(model_data) -> Scene3D:
    nodes = tuple(
        SceneNode(name=name, x=float(coord[0]), y=float(coord[1]), z=float(coord[2]))
        for name, coord in model_data.nodes.items()
    )
    frames = tuple(
        SceneFrame(
            name=frame.name,
            start_node=frame.start_node,
            end_node=frame.end_node,
            section_name=frame.section,
            section_type=(model_data.section_cache.get(
                (getattr(frame, "object_kind", "frame"), frame.section),
                model_data.section_cache.get(frame.section, {}),
            ) or {}).get("type", ""),
            local_axis_angle=float(getattr(frame, "local_axis_angle", 0.0)),
            section_parameters=model_data.section_cache.get(
                (getattr(frame, "object_kind", "frame"), frame.section),
                model_data.section_cache.get(frame.section, {}),
            ) or {},
            object_kind=getattr(frame, "object_kind", "frame"),
        )
        for frame in model_data.frames
    )
    areas = tuple(
        SceneArea(
            name=area.name,
            points=tuple(area.points),
            section_name=area.section,
            local_axis_angle=float(getattr(area, "local_axis_angle", 0.0)),
        )
        for area in getattr(model_data, "areas", [])
    )
    restraints = tuple(
        SceneRestraint(
            node=restraint.node,
            ux=restraint.ux,
            uy=restraint.uy,
            uz=restraint.uz,
            rx=restraint.rx,
            ry=restraint.ry,
            rz=restraint.rz,
            local_axes=getattr(restraint,"local_axes",((1.,0.,0.),(0.,1.,0.),(0.,0.,1.))),
        )
        for restraint in getattr(model_data, "restraints", [])
    )
    catalog = {
        name: SectionDefinition(name=name[1] if isinstance(name, tuple) else name,
                                section_type=info.get("type", "RECT"), parameters=info)
        for name, info in getattr(model_data, "section_cache", {}).items()
    }
    return Scene3D(
        metadata=SceneMetadata(model_name="Legacy Viewer Model", units=getattr(model_data, "units", "N-m-C") or "N-m-C"),
        nodes=nodes,
        frames=frames,
        areas=areas,
        restraints=restraints,
        section_catalog=catalog,
    )


def model3d_to_scene(model_3d: Model3D) -> Scene3D:
    nodes: list[SceneNode] = []
    frames: list[SceneFrame] = []
    section_catalog: dict[tuple[str, str], SectionDefinition] = {}
    point_lookup: dict[tuple[float, float, float], str] = {}

    def _node_name_for(point) -> str:
        key = (round(float(point.x), 9), round(float(point.y), 9), round(float(point.z), 9))
        name = point_lookup.get(key)
        if name is not None:
            return name
        name = f"N{len(point_lookup) + 1}"
        point_lookup[key] = name
        nodes.append(SceneNode(name=name, x=float(point.x), y=float(point.y), z=float(point.z)))
        return name

    for element in getattr(model_3d, "elements", []):
        if not isinstance(element, (FrameElement3D, CableElement3D)):
            continue
        start_node = _node_name_for(element.point_i)
        end_node = _node_name_for(element.point_j)
        section_parameters = dict(getattr(element, "section_params", {}) or {})
        section_type = str(getattr(element, "section_type", "") or "")
        section_name = str(getattr(element, "section_name", "") or "")
        object_kind = "cable" if isinstance(element, CableElement3D) else "frame"
        section_key = (object_kind, section_name)
        if section_name and section_key not in section_catalog:
            section_catalog[section_key] = SectionDefinition(
                name=section_name,
                section_type=section_type or ("Circle" if object_kind == "cable" else ""),
                parameters=section_parameters,
                material=str(getattr(element, "material", "") or ""),
            )
        frames.append(
            SceneFrame(
                name=str(getattr(element, "name", "") or ""),
                start_node=start_node,
                end_node=end_node,
                section_name=section_name,
                section_type=section_type or ("Circle" if isinstance(element, CableElement3D) else ""),
                material=str(getattr(element, "material", "") or ""),
                group=str(getattr(element, "group", "") or ""),
                local_axis_angle=float(getattr(element, "local_axis_angle", 0.0) or 0.0),
                section_parameters=section_parameters,
                object_kind=object_kind,
            )
        )

    section_counts = Counter(name for _, name in section_catalog)
    section_catalog = {
        name if section_counts[name] == 1 else (kind, name): section
        for (kind, name), section in section_catalog.items()
    }
    return Scene3D(
        metadata=SceneMetadata(
            model_name=str(getattr(model_3d, "model_name", "") or "Legacy Model"),
            units=str(getattr(model_3d, "units", "") or "m"),
            source="Model3D",
            model_id=str(getattr(model_3d,"model_id","") or "legacy-model:{}".format(id(model_3d))),
        ),
        nodes=tuple(nodes),
        frames=tuple(frames),
        areas=(),
        restraints=(),
        section_catalog=section_catalog,
    )
