# -*- coding: utf-8 -*-
"""
Unified scene extraction for visualization backends.
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Dict, Iterable, List

from PySap2000.area.group import get_area_groups
from PySap2000.geometry.model_extractor import ModelExtractor
from PySap2000.global_parameters.units import UnitSystem, Units
from PySap2000.point.support import get_point_restraint
from PySap2000.structure_core.area import Area
from PySap2000.structure_core.point import Point

from .scene import (
    Scene3D,
    SceneArea,
    SceneFrame,
    SceneMetadata,
    SceneNode,
    SceneRestraint,
    SectionDefinition,
)


STANDARD_UNITS = UnitSystem.N_M_C
STANDARD_UNITS_LABEL = "N-m-C"


def _user_groups(groups: Iterable[str] | None) -> tuple[str, ...]:
    if not groups:
        return ()
    return tuple(g for g in groups if g and g != "ALL" and not str(g).startswith("~"))


@contextmanager
def _standard_units(model):
    original_units = None
    try:
        original_units = Units.get_present_units(model)
        if original_units != STANDARD_UNITS:
            Units.set_present_units(model, STANDARD_UNITS)
        yield
    finally:
        if original_units is not None and original_units != STANDARD_UNITS:
            try:
                Units.set_present_units(model, original_units)
            except Exception:
                pass


def extract_scene(
    model,
    *,
    group: str | None = None,
    include_loads: bool = False,
    include_results: bool = False,
) -> Scene3D:
    """
    Extract a normalized, immutable scene for visualization.

    Loads/results are intentionally excluded from V1 unified display.
    """
    del include_loads, include_results

    with _standard_units(model):
        extractor = ModelExtractor(model, unit_scale=1.0)
        geometry_model = extractor.extract_all_elements_batch(group_name=group)
        element_connectivity = _extract_element_connectivity(model, geometry_model.elements)

        nodes: list[SceneNode] = []
        for point in Point.get_all(model):
            try:
                groups = _user_groups(point.get_group_assign(model))
            except Exception:
                groups = ()
            nodes.append(
                SceneNode(
                    name=str(point.no),
                    x=float(point.x),
                    y=float(point.y),
                    z=float(point.z),
                    groups=groups,
                )
            )

        frames = []
        for element in geometry_model.elements:
            if not hasattr(element, "section_name"):
                continue
            start_node, end_node = element_connectivity.get(element.name, ("", ""))
            frames.append(
                SceneFrame(
                    name=element.name,
                    start_node=start_node,
                    end_node=end_node,
                    section_name=element.section_name,
                    section_type=element.section_type,
                    material=element.material,
                    group=element.group,
                    local_axis_angle=float(getattr(element, "local_axis_angle", 0.0)),
                    section_parameters=getattr(element, "section_params", {}) or {},
                )
            )

        areas = _extract_areas(model, group=group)
        restraints = _extract_restraints(model)

        catalog = {
            section_name: SectionDefinition(
                name=section_name,
                section_type=section_type,
                parameters=section_params or {},
                material=material or "",
            )
            for section_name, (section_type, section_params, material) in _collect_sections(extractor, frames).items()
        }

        return Scene3D(
            metadata=SceneMetadata(model_name=geometry_model.model_name, units=STANDARD_UNITS_LABEL),
            nodes=tuple(nodes),
            frames=tuple(frames),
            areas=tuple(areas),
            restraints=tuple(restraints),
            section_catalog=catalog,
        )


def _collect_sections(extractor: ModelExtractor, frames: List[SceneFrame]):
    section_info = {}
    for frame in frames:
        if not frame.section_name or frame.section_name in section_info:
            continue
        section_type, params, material = extractor._get_section_info(frame.section_name)  # noqa: SLF001
        section_info[frame.section_name] = (
            section_type,
            extractor._scale_section_params(params),  # noqa: SLF001
            material,
        )
    return section_info


def _extract_element_connectivity(model, elements) -> Dict[str, tuple[str, str]]:
    result: Dict[str, tuple[str, str]] = {}
    for element in elements:
        point_i = ""
        point_j = ""
        try:
            data = model.FrameObj.GetPoints(str(element.name), "", "")
            if isinstance(data, (list, tuple)) and len(data) >= 2:
                point_i = str(data[0])
                point_j = str(data[1])
        except Exception:
            pass
        if not point_i or not point_j:
            try:
                data = model.CableObj.GetPoints(str(element.name), "", "")
                if isinstance(data, (list, tuple)) and len(data) >= 2:
                    point_i = str(data[0])
                    point_j = str(data[1])
            except Exception:
                pass
        result[str(element.name)] = (point_i, point_j)
    return result


def _extract_areas(model, *, group: str | None = None) -> list[SceneArea]:
    result: list[SceneArea] = []
    try:
        areas = Area.get_all(model)
    except Exception:
        areas = []

    for area in areas:
        points = tuple(str(point_name) for point_name in (area.points or []))
        if len(points) < 3:
            continue
        try:
            local_axes = model.AreaObj.GetLocalAxes(str(area.no), 0.0, False)
            local_axis_angle = float(local_axes[0]) if isinstance(local_axes, (list, tuple)) and local_axes else 0.0
        except Exception:
            local_axis_angle = 0.0
        try:
            groups = _user_groups(get_area_groups(model, str(area.no)))
        except Exception:
            groups = ()
        if group and group not in groups:
            continue
        result.append(
            SceneArea(
                name=str(area.no),
                points=points,
                section_name=area.section or "",
                group=groups[0] if groups else "",
                local_axis_angle=local_axis_angle,
            )
        )
    return result


def _extract_restraints(model) -> list[SceneRestraint]:
    result: list[SceneRestraint] = []
    try:
        points = Point.get_all(model)
    except Exception:
        points = []
    for point in points:
        name = str(point.no)
        try:
            restraint = get_point_restraint(model, name)
        except Exception:
            restraint = None
        if restraint and any(restraint):
            result.append(
                SceneRestraint(
                    node=name,
                    ux=bool(restraint[0]) if len(restraint) > 0 else False,
                    uy=bool(restraint[1]) if len(restraint) > 1 else False,
                    uz=bool(restraint[2]) if len(restraint) > 2 else False,
                    rx=bool(restraint[3]) if len(restraint) > 3 else False,
                    ry=bool(restraint[4]) if len(restraint) > 4 else False,
                    rz=bool(restraint[5]) if len(restraint) > 5 else False,
                )
            )
    return result
