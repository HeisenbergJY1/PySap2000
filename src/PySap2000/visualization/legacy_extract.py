# -*- coding: utf-8 -*-
"""
Legacy-style model extraction kept for report utilities.
"""

from __future__ import annotations

from .extractor import extract_scene
from .testing import AreaData, FrameData, ModelData, RestraintData


def extract_model_data(
    model,
    load_cases=None,
    load_combos=None,
    include_loads: bool = True,
    include_displacements: bool = True,
    include_stress_ratios: bool = True,
):
    del load_cases, load_combos, include_loads, include_displacements, include_stress_ratios

    scene = extract_scene(model)
    data = ModelData(units=scene.metadata.units)
    data.nodes = {node.name: node.xyz for node in scene.nodes}
    data.frames = [
        FrameData(
            name=frame.name,
            start_node=frame.start_node,
            end_node=frame.end_node,
            section=frame.section_name,
            local_axis_angle=frame.local_axis_angle,
            object_kind=frame.object_kind,
        )
        for frame in scene.frames
    ]
    data.areas = [
        AreaData(
            name=area.name,
            points=list(area.points),
            section=area.section_name,
            local_axis_angle=area.local_axis_angle,
        )
        for area in scene.areas
    ]
    data.restraints = [
        RestraintData(
            node=restraint.node,
            ux=restraint.ux,
            uy=restraint.uy,
            uz=restraint.uz,
            rx=restraint.rx,
            ry=restraint.ry,
            rz=restraint.rz,
            local_axes=getattr(restraint,"local_axes",((1.,0.,0.),(0.,1.,0.),(0.,0.,1.))),
        )
        for restraint in scene.restraints
    ]
    data.section_cache = {
        name: {"type": section.section_type, **dict(section.parameters)}
        for name, section in scene.section_catalog.items()
    }
    return data
