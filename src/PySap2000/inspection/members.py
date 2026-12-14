"""Selective member reads. Native lengths, except explicit mass per metre in kg/m."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from .._quantities import mass_density, number, section_properties
from ..com_helper import required_fields, valid_name
from ..contracts import model_operation
from ..frame.property import get_frame_section_info
from ..global_parameters import UnitConversion, Units, UnitSystem
from ..section.frame_section import (
    SECTION_TYPE_NAMES,
    FrameSection,
    FrameSectionType,
    read_section_type,
    read_shape,
)
from ..structure_core import Frame


@dataclass(frozen=True)
class FrameGeometry:
    no: str
    start_point: str
    end_point: str
    section: str
    s_auto: str
    length: float


@dataclass
class SectionEvidence:
    name: str
    property_type: int
    type_name: str
    material: Optional[str] = None
    height: Optional[float] = None
    width: Optional[float] = None
    flange_thickness: Optional[float] = None
    web_thickness: Optional[float] = None
    bottom_flange_width: Optional[float] = None
    bottom_flange_thickness: Optional[float] = None
    fillet_radius: Optional[float] = None
    outer_diameter: Optional[float] = None
    wall_thickness: Optional[float] = None
    back_to_back_distance: Optional[float] = None
    area: Optional[float] = None
    as2: Optional[float] = None
    as3: Optional[float] = None
    torsion: Optional[float] = None
    i22: Optional[float] = None
    i33: Optional[float] = None
    s22: Optional[float] = None
    s33: Optional[float] = None
    z22: Optional[float] = None
    z33: Optional[float] = None
    r22: Optional[float] = None
    r33: Optional[float] = None
    notes: Optional[str] = None
    guid: Optional[str] = None
    weight_per_meter: Optional[float] = None
    unavailable_fields: dict[str, str] = field(default_factory=dict)


_SECTION_PROPERTIES = [
    "area",
    "as2",
    "as3",
    "torsion",
    "i22",
    "i33",
    "s22",
    "s33",
    "z22",
    "z33",
    "r22",
    "r33",
]


@model_operation(read_only=True)
def read_frame_type(model, name: str) -> str:
    """Native object geometry type, not the assigned cross-section type."""
    return required_fields(
        "FrameObj.GetTypeOAPI", name, lambda: model.FrameObj.GetTypeOAPI(name), 1, validate=valid_name
    )[0]


def _frame(model, name, cache=None):
    start, end = Frame.get_endpoints(model, name)
    section, auto = get_frame_section_info(model, name)
    frame = Frame(no=name, start_point=start, end_point=end, section=section, s_auto=auto)
    frame._calculate_length(model, point_cache=cache)
    return frame


def _geometry(row):
    return FrameGeometry(row.no, row.start_point, row.end_point, row.section, row.s_auto, row.length)


@model_operation(read_only=True, calculations=("length",))
def read_frame_geometry(model, name: str) -> FrameGeometry:
    """Endpoints, assignment (possibly blank) and unrounded chord length only."""
    return _geometry(_frame(model, str(name)))


@model_operation(read_only=True, calculations=("length",))
def read_frames(model) -> list[FrameGeometry]:
    """Read all frame geometry in one validated table batch when available.

    The table path reads connectivity, section assignments and shared joint
    coordinates in bounded COM calls instead of issuing two object queries per
    frame plus one coordinate query per joint. Lightweight offline adapters
    without DatabaseTables retain the strict native-object path.
    """
    if getattr(model, "DatabaseTables", None) is not None:
        frames = Frame.get_all(model, include_length=True)
        return [
            FrameGeometry(frame.no, str(frame.start_point), str(frame.end_point),
                          frame.section, frame.s_auto, frame.length)
            for frame in sorted(frames, key=lambda item: str(item.no))
        ]
    cache = {}
    return [_geometry(_frame(model, n, cache)) for n in sorted(Frame.get_name_list(model))]


@model_operation(read_only=True, calculations=("length",))
def read_frame_info(model, name: str) -> Frame:
    """Include axes, releases, section type and GUID, without section mass enrichment."""
    frame = _frame(model, str(name))
    if frame.section.strip().casefold() not in ("", "none", "null"):
        frame._get_section_type(model)
        frame.section_type_name = SECTION_TYPE_NAMES.get(frame.section_type, frame.section_type_name)
    frame._get_local_axes(model)
    frame._get_releases(model)
    frame._get_guid(model)
    return frame


def _variable(model, section, ancestors):
    row = FrameSection(name=section.name)
    row._get_nonprismatic(model)
    section.notes, section.guid = row.notes or None, row.guid
    materials = set()
    for name in sorted(set(row.np_start_secs + row.np_end_secs)):
        if name in ancestors:
            materials.add(None)
            continue
        child = _section(model, name, None, False, ancestors)
        materials.add(child.material)
    if len(materials) == 1 and None not in materials:
        section.material = materials.pop()
    else:
        section.unavailable_fields["material"] = "Mixed, cyclic or unavailable child materials."
    reason = "Nonprismatic section has no single uniform area or mass per metre."
    section.unavailable_fields.update(properties=reason, dimensions=reason, weight_per_meter=reason)


def _section(model, name, source_units, calculate_weight, ancestors):
    kind = read_section_type(model, name)
    section = SectionEvidence(name, kind, SECTION_TYPE_NAMES.get(kind, f"Unknown type ({kind})"))
    if kind == FrameSectionType.VARIABLE:
        _variable(model, section, ancestors | {name})
        return section
    shape = read_shape(model, name, kind, allow_empty_material=True)
    if shape is None:
        section.unavailable_fields["dimensions"] = "Unsupported section shape."
    else:
        for key, value in shape.items():
            if key in SectionEvidence.__dataclass_fields__:
                setattr(section, key, None if value == "" else value)
        if kind == FrameSectionType.BOX:
            section.bottom_flange_thickness = section.flange_thickness
    for key, value in zip(_SECTION_PROPERTIES, section_properties(model, name)):
        setattr(section, key, value)
    if not calculate_weight:
        return section
    if kind == FrameSectionType.SD:
        section.unavailable_fields["weight_per_meter"] = "Composite Section Designer density not verified."
    elif not section.material:
        section.unavailable_fields["weight_per_meter"] = "No verified section material."
    else:
        units = Units.get_present_units(model) if source_units is None else source_units
        try:
            conversion = UnitConversion.from_units(units)
        except ValueError:
            section.unavailable_fields["weight_per_meter"] = "Unrecognized source_units."
        else:
            density = mass_density(model, section.material)
            section.weight_per_meter = number(
                conversion.mass_per_length_to_kg_m(section.area, density), name, "mass per metre in kg/m"
            )
    return section


@model_operation(read_only=True, calculations=("mass_kg_per_m",))
def read_frame_section(
    model, name: str, *, source_units: Optional[UnitSystem] = None, calculate_weight: bool = False
) -> SectionEvidence:
    """Nullable section facts. Do not infer a uniform mass for SD or tapered sections."""
    return _section(model, str(name), source_units, calculate_weight, frozenset())


@model_operation(read_only=True, calculations=("mass_kg_per_m",))
def read_frame_sections(model, *, calculate_weight: bool = False) -> list[SectionEvidence]:
    names = FrameSection.get_name_list(model)
    units = Units.get_present_units(model) if names and calculate_weight else None
    return [
        read_frame_section(model, name, source_units=units, calculate_weight=calculate_weight)
        for name in names
    ]
