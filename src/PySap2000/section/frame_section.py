# -*- coding: utf-8 -*-
"""
frame_section.py - Frame section property definitions.
Wraps SAP2000 `PropFrame`.

This module defines frame section properties themselves rather than assigning
them to frame objects. Use the `frame` module for section assignments.

Usage:
    from section import FrameSection, FrameSectionType
    
    # Get a section
    section = FrameSection.get_by_name(model, "W14X22")
    print(f"Type: {section.type_name}, material: {section.material}")
    
    # Create a rectangular section
    rect = FrameSection(
        name="R1",
        property_type=FrameSectionType.RECTANGULAR,
        material="4000Psi",
        height=0.5,
        width=0.3
    )
    rect._create(model)
"""

from dataclasses import dataclass, field
from enum import IntEnum
from numbers import Integral
from typing import ClassVar, Dict, List, Optional

from PySap2000._creation import creation_names, creation_write, invalidate_creation_names
from PySap2000._loaded import LoadedFields, fresh_read
from PySap2000._mutation import invalidate_table_metadata
from PySap2000._quantities import fail, mass_density, number, section_properties
from PySap2000.batch import CreateSkip
from PySap2000.com_helper import (
    com_ret,
    propagate_com_error,
    read_name_list,
    required_fields,
    valid_name,
    valid_numbers,
)
from PySap2000.contracts import model_operation


class FrameSectionType(IntEnum):
    """Frame section type corresponding to SAP2000 `eFramePropType`."""
    I_SECTION = 1
    CHANNEL = 2
    T_SECTION = 3
    ANGLE = 4
    DOUBLE_ANGLE = 5
    BOX = 6
    PIPE = 7
    RECTANGULAR = 8
    CIRCLE = 9
    GENERAL = 10
    DOUBLE_CHANNEL = 11
    SD = 13
    VARIABLE = 14
    COLD_C = 17
    COLD_Z = 19
    COLD_L = 20
    COLD_HAT = 22
    BUILTUP_I_COVERPLATE = 23
    PRECAST_I = 24
    PRECAST_U = 25


SECTION_TYPE_NAMES: Dict[FrameSectionType, str] = {
    FrameSectionType.I_SECTION: "I-section",
    FrameSectionType.CHANNEL: "Channel",
    FrameSectionType.T_SECTION: "T-section",
    FrameSectionType.ANGLE: "Angle",
    FrameSectionType.DOUBLE_ANGLE: "Double angle",
    FrameSectionType.BOX: "Box",
    FrameSectionType.PIPE: "Pipe",
    FrameSectionType.RECTANGULAR: "Rectangular",
    FrameSectionType.CIRCLE: "Circle",
    FrameSectionType.GENERAL: "General",
    FrameSectionType.DOUBLE_CHANNEL: "Double channel",
    FrameSectionType.SD: "Section Designer",
    FrameSectionType.VARIABLE: "Variable",
    FrameSectionType.COLD_C: "Cold-formed C",
    FrameSectionType.COLD_Z: "Cold-formed Z",
    FrameSectionType.COLD_L: "Cold-formed L",
    FrameSectionType.COLD_HAT: "Cold-formed hat",
    FrameSectionType.BUILTUP_I_COVERPLATE: "Built-up I with cover plate",
    FrameSectionType.PRECAST_I: "Precast I girder",
    FrameSectionType.PRECAST_U: "Precast U girder",
}


# Native shape outputs start with FileName, MatProp and end with Color, Notes, GUID.
# GetGeneral and GetSDSection have separate layouts. Use the same signatures for
# mass statistics so the two read paths cannot disagree on the material index.
_WEB = ("height", "width", "flange_thickness", "web_thickness")
_SHAPES = {
    FrameSectionType.RECTANGULAR: ("GetRectangle", ("height", "width")),
    FrameSectionType.CIRCLE: ("GetCircle", ("outer_diameter",)),
    FrameSectionType.PIPE: ("GetPipe", ("outer_diameter", "wall_thickness")),
    FrameSectionType.BOX: ("GetTube_1", (*_WEB, "fillet_radius")),
    FrameSectionType.I_SECTION: ("GetISection_1", (*_WEB, "bottom_flange_width", "bottom_flange_thickness", "fillet_radius")),
    FrameSectionType.ANGLE: ("GetAngle_1", (*_WEB, "fillet_radius")),
    FrameSectionType.CHANNEL: ("GetChannel_2", (*_WEB, "fillet_radius", "mirror_about_2")),
    FrameSectionType.T_SECTION: ("GetTee_1", (*_WEB, "fillet_radius", "mirror_about_3")),
    FrameSectionType.DOUBLE_ANGLE: ("GetDblAngle_2", (*_WEB, "back_to_back_distance", "fillet_radius", "mirror_about_3")),
    FrameSectionType.DOUBLE_CHANNEL: ("GetDblChannel_1", (*_WEB, "back_to_back_distance", "fillet_radius")),
}


def read_section_type(model, name):
    return required_fields("PropFrame.GetTypeOAPI", name, lambda: model.PropFrame.GetTypeOAPI(name), 1,
                           validate=lambda kind: isinstance(kind, Integral) and not isinstance(kind, bool))[0]


def read_shape(model, name, kind, *, allow_empty_material=False):
    """Retain a blank material only when diagnosing unresolved references."""
    def material_ok(value):
        return isinstance(value, str) if allow_empty_material else valid_name(value)

    if kind == FrameSectionType.SD:
        data = required_fields("PropFrame.GetSDSection", name, lambda: model.PropFrame.GetSDSection(name), 8,
                               validate=lambda mat, n, names, types, *_: material_ok(mat) and type(n) is int
                               and all(isinstance(a, (list, tuple)) and len(a) == n for a in (names, types))
                               and all(valid_name(shape) for shape in names))
        return dict(material=data[0], color=data[-3], notes=data[-2] or "", guid=data[-1] or None)
    if kind == FrameSectionType.GENERAL:
        data = required_fields("PropFrame.GetGeneral", name, lambda: model.PropFrame.GetGeneral(name), 19,
                               validate=lambda _, mat, h, w, *_rest: material_ok(mat) and valid_numbers(h, w))
        dimensions = ("height", "width")
    elif kind in _SHAPES:
        method, dimensions = _SHAPES[kind]

        def valid_shape(_, material, *values):
            return material_ok(material) and all(
                isinstance(value, bool) if field.startswith("mirror_") else valid_numbers(value)
                for field, value in zip(dimensions, values)
            )

        data = required_fields("PropFrame." + method, name, lambda: getattr(model.PropFrame, method)(name),
                               len(dimensions) + 5, validate=valid_shape)
    else:
        return None
    return dict(file_name=data[0] or "", material=data[1], color=data[-3], notes=data[-2] or "",
                guid=data[-1] or None, **dict(zip(dimensions, data[2:])))


def frame_material(model, section, obj, *, kind=None):
    if kind is None:
        kind = read_section_type(model, section)
    data = read_shape(model, section, kind)
    if not data:
        raise fail(obj, "section material", "Unsupported section type for quantity calculation",
                   section=section, section_type=kind)
    return data["material"]


@dataclass
class FrameSection(LoadedFields):
    """Frame section property wrapper for SAP2000 `PropFrame`."""
    
    name: str = ""
    property_type: Optional[FrameSectionType] = None
    type_name: str = ""
    material: str = ""
    height: float = 0.0
    width: float = 0.0
    flange_thickness: float = 0.0
    web_thickness: float = 0.0
    bottom_flange_width: float = 0.0
    bottom_flange_thickness: float = 0.0
    fillet_radius: float = 0.0
    outer_diameter: float = 0.0
    wall_thickness: float = 0.0
    back_to_back_distance: float = 0.0
    mirror_about_2: bool = False
    mirror_about_3: bool = False
    color: int = -1
    notes: str = ""
    guid: Optional[str] = None
    file_name: str = ""
    
    # Nonprismatic section properties
    np_num_segments: int = 0                          # Number of nonprismatic segments
    np_start_secs: List[str] = field(default_factory=list)   # Start section name for each segment
    np_end_secs: List[str] = field(default_factory=list)     # End section name for each segment
    np_lengths: List[float] = field(default_factory=list)    # Segment lengths
    np_length_types: List[int] = field(default_factory=list) # Length type (1=variable, 2=absolute)
    np_ei33: List[int] = field(default_factory=list)         # EI33 variation (1=linear, 2=parabolic, 3=cubic)
    np_ei22: List[int] = field(default_factory=list)         # EI22 variation
    
    # Section properties from `GetSectProps`
    area: float = 0.0           # Area [L^2]
    as2: float = 0.0            # Shear area about local-2 [L^2]
    as3: float = 0.0            # Shear area about local-3 [L^2]
    torsion: float = 0.0        # Torsional constant [L^4]
    i22: float = 0.0            # Moment of inertia about local-2 [L^4]
    i33: float = 0.0            # Moment of inertia about local-3 [L^4]
    s22: float = 0.0            # Section modulus about local-2 [L^3]
    s33: float = 0.0            # Section modulus about local-3 [L^3]
    z22: float = 0.0            # Plastic modulus about local-2 [L^3]
    z33: float = 0.0            # Plastic modulus about local-3 [L^3]
    r22: float = 0.0            # Radius of gyration about local-2 [L]
    r33: float = 0.0            # Radius of gyration about local-3 [L]
    
    # Computed unit weight
    _weight_per_meter: Optional[float] = None
    
    _object_type: ClassVar[str] = "PropFrame"
    _identity_field = "name"
    _public_properties = ("weight_per_meter",)
    
    @property
    def weight_per_meter(self) -> Optional[float]:
        """Mass per length in kg/m; None means not calculated."""
        return self._weight_per_meter

    @classmethod
    @model_operation(read_only=True, calculations=('mass_kg_per_m',))
    def get_by_name(cls, model, name: str, *, calculate_weight: bool = True) -> 'FrameSection':
        """Get a section by name, optionally skipping unit-weight calculation."""
        prop = cls(name=name)
        prop._get(model, calculate_weight=calculate_weight)
        return prop

    @classmethod
    @model_operation(read_only=True)
    def get_basic(cls, model, name: str) -> 'FrameSection':
        """Read native section properties only; no density or display-unit calls."""
        return cls.get_by_name(model, name, calculate_weight=False)

    @classmethod
    @model_operation(read_only=True, calculations=('mass_kg_per_m',))
    def get_all(cls, model, *, calculate_weight: bool = True) -> List['FrameSection']:
        """Do not silently omit a section when one required read fails."""
        return [cls.get_by_name(model, name, calculate_weight=calculate_weight)
                for name in cls.get_name_list(model)]

    @staticmethod
    def get_count(model) -> int:
        """Get the total number of sections."""
        return model.PropFrame.Count()
    
    @staticmethod
    @model_operation(read_only=True)
    def get_name_list(model, property_type: FrameSectionType = None) -> List[str]:
        """Get the list of section names."""
        if property_type is not None:
            return read_name_list(model, "PropFrame", property_type.value)
        return read_name_list(model, "PropFrame")

    @fresh_read
    def _get(self, model, *, calculate_weight: bool = True) -> 'FrameSection':
        """Load section data from SAP2000."""
        type_val = read_section_type(model, self.name)
        try:
            self.property_type = FrameSectionType(type_val)
            self.type_name = SECTION_TYPE_NAMES.get(self.property_type, f"Unknown type ({type_val})")
        except ValueError:
            self.property_type = None
            self.type_name = f"Unknown type ({type_val})"
        from PySap2000.global_parameters import Units
        self._mark_loaded("property_type", "type_name")
        self._weight_per_meter = None
        if self.property_type == FrameSectionType.VARIABLE:
            self._get_nonprismatic(model)
            # A start-section material is descriptive, not a uniform line mass.
            calculate_weight = False
            if self.np_start_secs:
                self.material = frame_material(model, self.np_start_secs[0], self.name)
                self._mark_loaded("material")
        else:
            shape = read_shape(model, self.name, type_val)
            if shape is None:
                from PySap2000.exceptions import SectionError
                raise SectionError("Unsupported section type", details={"object": self.name, "section_type": type_val})
            vars(self).update(shape)
            self._mark_loaded(*shape)
        units = Units.get_present_units(model) if calculate_weight else None
        (self.area, self.as2, self.as3, self.torsion, self.i22, self.i33, self.s22, self.s33,
         self.z22, self.z33, self.r22, self.r33) = section_properties(model, self.name)
        self._mark_loaded("area", "as2", "as3", "torsion", "i22", "i33", "s22", "s33",
                          "z22", "z33", "r22", "r33")
        if calculate_weight:
            self._calculate_weight_per_meter(model, area=self.area, units=units)
        return self

    def _calculate_weight_per_meter(self, model, *, area=None, units=None) -> float:
        """Compute kg/m using mass density, without changing display units."""
        from PySap2000.global_parameters import Units, UnitConversion
        if not valid_name(self.material):
            raise fail(self.name, "section material", "Material name unavailable")
        scale = UnitConversion.from_units(Units.get_present_units(model) if units is None else units)
        if area is None:
            area = section_properties(model, self.name)[0]
        weight = scale.mass_per_length_to_kg_m(area, mass_density(model, self.material))
        self._weight_per_meter = number(weight, self.name, "mass per metre in kg/m")
        self._mark_loaded("weight_per_meter")
        return self._weight_per_meter

    def _get_nonprismatic(self, model):
        """
        Load a nonprismatic section.
        
        API: PropFrame.GetNonPrismatic(Name, NumberItems, StartSec[], EndSec[],
             MyLength[], MyType[], EI33[], EI22[], Color, Notes, GUID)
        """
        def valid_segments(count, *fields):
            return (isinstance(count, Integral) and not isinstance(count, bool) and count > 0
                    and all(isinstance(a, (tuple, list)) and len(a) == count for a in fields[:6])
                    and all(valid_name(n) for a in fields[:2] for n in a)
                    and valid_numbers(*fields[2]) and all(type(v) is int for a in fields[3:6] for v in a)
                    and type(fields[6]) is int and all(v is None or isinstance(v, str) for v in fields[7:]))

        values = required_fields(
            "PropFrame.GetNonPrismatic", self.name,
            lambda: model.PropFrame.GetNonPrismatic(self.name, 0, [], [], [], [], [], [], 0, "", ""),
            10, validate=valid_segments,
        )
        self.np_num_segments = values[0]
        (self.np_start_secs, self.np_end_secs, self.np_lengths, self.np_length_types,
         self.np_ei33, self.np_ei22) = map(list, values[1:7])
        self.color, self.notes, self.guid = values[7], values[8] or "", values[9] or None
        self._mark_loaded("np_num_segments", "np_start_secs", "np_end_secs", "np_lengths",
                          "np_length_types", "np_ei33", "np_ei22", "color", "notes", "guid")

    def _create(self, model) -> int:
        """Create the section in SAP2000."""
        from PySap2000.utils.validation import validate_object_name, validate_positive, validate_coordinate, validate_count
        validate_object_name(self.name)
        if self.property_type == FrameSectionType.VARIABLE:
            validate_count(self.np_num_segments, "np_num_segments")
            for key in ("np_start_secs", "np_end_secs", "np_lengths", "np_length_types", "np_ei33", "np_ei22"):
                if len(getattr(self, key)) != self.np_num_segments:
                    raise ValueError(f"{key} must match np_num_segments")
            for value in self.np_lengths:
                validate_positive(value, "segment length")
        elif self.property_type is not None:
            validate_object_name(self.material)
            dimensions = ("outer_diameter",) if self.property_type in (FrameSectionType.CIRCLE, FrameSectionType.PIPE) else ("height", "width")
            for key in dimensions:
                validate_positive(getattr(self, key), key)
            if self.property_type == FrameSectionType.PIPE:
                validate_positive(self.wall_thickness, "wall_thickness")
                if 2 * self.wall_thickness >= self.outer_diameter:
                    raise ValueError("Pipe wall thickness leaves no inner opening")
            elif self.property_type not in (FrameSectionType.RECTANGULAR, FrameSectionType.CIRCLE):
                for key in ("flange_thickness", "web_thickness"):
                    validate_positive(getattr(self, key), key)
                if self.web_thickness >= self.width or self.flange_thickness >= self.height:
                    raise ValueError("Section thickness must be smaller than its outer dimensions")
                if self.property_type in (FrameSectionType.I_SECTION, FrameSectionType.BOX, FrameSectionType.CHANNEL, FrameSectionType.DOUBLE_CHANNEL):
                    bottom = self.bottom_flange_thickness or self.flange_thickness
                    validate_positive(bottom, "bottom flange thickness")
                    if self.flange_thickness + bottom >= self.height:
                        raise ValueError("Flanges leave no web height")
                if self.property_type == FrameSectionType.BOX and 2 * self.web_thickness >= self.width:
                    raise ValueError("Box walls leave no inner width")
            for key in ("fillet_radius", "back_to_back_distance", "bottom_flange_width", "bottom_flange_thickness"):
                if validate_coordinate(getattr(self, key), key) < 0:
                    raise ValueError(f"{key} must be nonnegative")
        from PySap2000.logger import get_logger
        _log = get_logger("frame_section")
        if self.name:
            try:
                existing = creation_names(model, self._object_type)
                if self.name in existing:
                    _log.warning(f"FrameSection '{self.name}' already exists, skipped")
                    return CreateSkip.ALREADY_EXISTS
            except Exception as _com_exc:
                propagate_com_error(_com_exc, context="section/frame_section.py")
                pass
        if self.property_type is None:
            from PySap2000.exceptions import SectionError
            raise SectionError("Section property_type is required")
        if self.property_type == FrameSectionType.RECTANGULAR:
            return self._create_rectangle(model)
        elif self.property_type == FrameSectionType.CIRCLE:
            return self._create_circle(model)
        elif self.property_type == FrameSectionType.PIPE:
            return self._create_pipe(model)
        elif self.property_type == FrameSectionType.BOX:
            return self._create_box(model)
        elif self.property_type == FrameSectionType.I_SECTION:
            return self._create_isection(model)
        elif self.property_type == FrameSectionType.ANGLE:
            return self._create_angle(model)
        elif self.property_type == FrameSectionType.CHANNEL:
            return self._create_channel(model)
        elif self.property_type == FrameSectionType.T_SECTION:
            return self._create_tee(model)
        elif self.property_type == FrameSectionType.DOUBLE_ANGLE:
            return self._create_dbl_angle(model)
        elif self.property_type == FrameSectionType.DOUBLE_CHANNEL:
            return self._create_dbl_channel(model)
        elif self.property_type == FrameSectionType.VARIABLE:
            return self._create_nonprismatic(model)
        else:
            from PySap2000.exceptions import SectionError
            raise SectionError(f"Unsupported section type for creation: {self.property_type.name}")
    
    def _create_rectangle(self, model) -> int:
        invalidate_table_metadata(model)
        return creation_write(lambda: model.PropFrame.SetRectangle(
            self.name, self.material, self.height, self.width,
            self.color, self.notes, self.guid or ""), context="PropFrame.SetRectangle")
    
    def _create_circle(self, model) -> int:
        invalidate_table_metadata(model)
        return creation_write(lambda: model.PropFrame.SetCircle(
            self.name, self.material, self.outer_diameter,
            self.color, self.notes, self.guid or ""), context="PropFrame.SetCircle")
    
    def _create_pipe(self, model) -> int:
        invalidate_table_metadata(model)
        return creation_write(lambda: model.PropFrame.SetPipe(
            self.name, self.material, self.outer_diameter, self.wall_thickness,
            self.color, self.notes, self.guid or ""), context="PropFrame.SetPipe")

    def _create_box(self, model) -> int:
        invalidate_table_metadata(model)
        return creation_write(lambda: model.PropFrame.SetTube_1(
            self.name, self.material, self.height, self.width,
            self.flange_thickness, self.web_thickness, self.fillet_radius,
            self.color, self.notes, self.guid or ""), context="PropFrame.SetTube_1")
    
    def _create_isection(self, model) -> int:
        t2b = self.bottom_flange_width or self.width
        tfb = self.bottom_flange_thickness or self.flange_thickness
        invalidate_table_metadata(model)
        return creation_write(lambda: model.PropFrame.SetISection_1(
            self.name, self.material, self.height, self.width,
            self.flange_thickness, self.web_thickness, t2b, tfb, self.fillet_radius,
            self.color, self.notes, self.guid or ""), context="PropFrame.SetISection_1")

    def _create_angle(self, model) -> int:
        invalidate_table_metadata(model)
        return creation_write(lambda: model.PropFrame.SetAngle_1(
            self.name, self.material, self.height, self.width,
            self.flange_thickness, self.web_thickness, self.fillet_radius,
            self.color, self.notes, self.guid or ""), context="PropFrame.SetAngle_1")

    def _create_channel(self, model) -> int:
        invalidate_table_metadata(model)
        return creation_write(lambda: model.PropFrame.SetChannel_2(
            self.name, self.material, self.height, self.width,
            self.flange_thickness, self.web_thickness, self.fillet_radius, self.mirror_about_2,
            self.color, self.notes, self.guid or ""), context="PropFrame.SetChannel_2")

    def _create_tee(self, model) -> int:
        invalidate_table_metadata(model)
        return creation_write(lambda: model.PropFrame.SetTee_1(
            self.name, self.material, self.height, self.width,
            self.flange_thickness, self.web_thickness, self.fillet_radius, self.mirror_about_3,
            self.color, self.notes, self.guid or ""), context="PropFrame.SetTee_1")

    def _create_dbl_angle(self, model) -> int:
        invalidate_table_metadata(model)
        return creation_write(lambda: model.PropFrame.SetDblAngle_2(
            self.name, self.material, self.height, self.width,
            self.flange_thickness, self.web_thickness, self.back_to_back_distance, self.fillet_radius,
            self.mirror_about_3, self.color, self.notes, self.guid or ""), context="PropFrame.SetDblAngle_2")

    def _create_dbl_channel(self, model) -> int:
        invalidate_table_metadata(model)
        return creation_write(lambda: model.PropFrame.SetDblChannel_1(
            self.name, self.material, self.height, self.width,
            self.flange_thickness, self.web_thickness, self.back_to_back_distance, self.fillet_radius,
            self.color, self.notes, self.guid or ""), context="PropFrame.SetDblChannel_1")
    
    def _create_nonprismatic(self, model) -> int:
        """
        Create a nonprismatic section.
        
        API: PropFrame.SetNonPrismatic(Name, NumberItems, StartSec[], EndSec[],
             MyLength[], MyType[], EI33[], EI22[], Color, Notes, GUID)
        """
        if not self.np_start_secs or not self.np_end_secs:
            from PySap2000.exceptions import SectionError
            raise SectionError("Nonprismatic sections must define `np_start_secs` and `np_end_secs`")
        invalidate_table_metadata(model)
        return creation_write(lambda: model.PropFrame.SetNonPrismatic(
            self.name, self.np_num_segments,
            self.np_start_secs, self.np_end_secs,
            self.np_lengths, self.np_length_types,
            self.np_ei33, self.np_ei22,
            self.color, self.notes, self.guid or ""
        ), context="PropFrame.SetNonPrismatic")
    
    def _delete(self, model) -> int:
        """Delete the section."""
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        return com_ret(model.PropFrame.Delete(self.name), context="PropFrame.Delete")
    
    def _update(self, model) -> int:
        """Update the section."""
        return self._create(model)

    @property
    def standard_name(self) -> str:
        """
        Get a normalized section name.

        Generated from section type and dimensions:
        - `H` - I-section (`height x width x web x flange`)
        - `C` - channel (`height x width x web x flange`)
        - `T` - tee (`height x width x web x flange`)
        - `L` - angle (`height x width x thickness`)
        - `2L` - double angle (`height x width x thickness x spacing`)
        - `B` - box (`height x width x web x flange`)
        - `P` - pipe (`diameter x wall`)
        - `R` - rectangular (`height x width`)
        - `D` - circular (`diameter`)
        - `2C` - double channel (`height x width x thickness x spacing`)
        
        Returns:
            Normalized section name, or the original name if it cannot be normalized.
            
        Example:
            section = FrameSection.get_by_name(model, "FSEC1")
            print(section.standard_name)  # "H400x200x8x13"
        """
        if self.property_type == FrameSectionType.I_SECTION:
            return f"H{self.height:.0f}x{self.width:.0f}x{self.web_thickness:.0f}x{self.flange_thickness:.0f}"
        
        elif self.property_type == FrameSectionType.CHANNEL:
            return f"C{self.height:.0f}x{self.width:.0f}x{self.web_thickness:.0f}x{self.flange_thickness:.0f}"
        
        elif self.property_type == FrameSectionType.T_SECTION:
            return f"T{self.height:.0f}x{self.width:.0f}x{self.web_thickness:.0f}x{self.flange_thickness:.0f}"
        
        elif self.property_type == FrameSectionType.ANGLE:
            # Angle thickness is stored in `flange_thickness`.
            return f"L{self.height:.0f}x{self.width:.0f}x{self.flange_thickness:.0f}"
        
        elif self.property_type == FrameSectionType.DOUBLE_ANGLE:
            return f"2L{self.height:.0f}x{self.width:.0f}x{self.flange_thickness:.0f}x{self.back_to_back_distance:.0f}"
        
        elif self.property_type == FrameSectionType.BOX:
            return f"B{self.height:.0f}x{self.width:.0f}x{self.web_thickness:.0f}x{self.flange_thickness:.0f}"
        
        elif self.property_type == FrameSectionType.PIPE:
            return f"P{self.outer_diameter:.0f}x{self.wall_thickness:.0f}"
        
        elif self.property_type == FrameSectionType.RECTANGULAR:
            return f"R{self.height:.0f}x{self.width:.0f}"
        
        elif self.property_type == FrameSectionType.CIRCLE:
            return f"D{self.outer_diameter:.0f}"
        
        elif self.property_type == FrameSectionType.DOUBLE_CHANNEL:
            return f"2C{self.height:.0f}x{self.width:.0f}x{self.flange_thickness:.0f}x{self.back_to_back_distance:.0f}"
        
        # Fall back to the original name if normalization is not possible.
        return self.name
