# -*- coding: utf-8 -*-
"""
link_section.py - Link property definitions.
Wraps SAP2000 `PropLink`.

Usage:
    from section import LinkSection, LinkSectionType
    
    # Get a link property
    link = LinkSection.get_by_name(model, "L1")
    print(f"Type: {link.type_name}")
    
    # Create a linear link
    link = LinkSection(
        name="L1",
        section_type=LinkSectionType.LINEAR
    )
"""

from dataclasses import dataclass, field
from enum import IntEnum
from typing import ClassVar, Dict, List, Optional

from PySap2000._creation import creation_names, creation_write, invalidate_creation_names
from PySap2000._mutation import invalidate_table_metadata
from PySap2000.batch import CreateSkip
from PySap2000.com_helper import (
    boolean,
    com_ret,
    integer,
    optional_text,
    propagate_com_error,
    read_name_list,
    required_fields,
    required_values,
    valid_numbers,
    vector,
)
from PySap2000.contracts import model_operation


class LinkSectionType(IntEnum):
    """Link property type corresponding to SAP2000 `eLinkPropType`."""
    LINEAR = 1                    # Linear
    DAMPER = 2                    # Damper
    GAP = 3                       # Gap
    HOOK = 4                      # Hook
    PLASTIC_WEN = 5               # Plastic (Wen)
    RUBBER_ISOLATOR = 6           # Rubber isolator
    FRICTION_ISOLATOR = 7         # Friction isolator
    MULTILINEAR_ELASTIC = 8       # Multilinear elastic
    MULTILINEAR_PLASTIC = 9       # Multilinear plastic
    TC_FRICTION_ISOLATOR = 10     # T/C friction isolator





# Human-readable link type names
LINK_TYPE_NAMES: Dict[LinkSectionType, str] = {
    LinkSectionType.LINEAR: "Linear",
    LinkSectionType.DAMPER: "Damper",
    LinkSectionType.GAP: "Gap",
    LinkSectionType.HOOK: "Hook",
    LinkSectionType.PLASTIC_WEN: "Plastic (Wen)",
    LinkSectionType.RUBBER_ISOLATOR: "Rubber isolator",
    LinkSectionType.FRICTION_ISOLATOR: "Friction isolator",
    LinkSectionType.MULTILINEAR_ELASTIC: "Multilinear elastic",
    LinkSectionType.MULTILINEAR_PLASTIC: "Multilinear plastic",
    LinkSectionType.TC_FRICTION_ISOLATOR: "T/C friction isolator",
}


@dataclass
class LinkSection:
    """
    Link property wrapper for SAP2000 `PropLink`.
    
    Attributes:
        name: Property name
        section_type: Property type
        type_name: Human-readable property type name
        dof: Active DOF flags `[U1, U2, U3, R1, R2, R3]`
        fixed: Fixed DOF flags
        stiffness: Effective stiffness `Ke`
        damping: Effective damping `Ce`
        dj2: Distance from U2 shear spring to the J end
        dj3: Distance from U3 shear spring to the J end
    """
    
    # Identifier
    name: str = ""
    
    # Type
    section_type: Optional[LinkSectionType] = None
    type_name: str = ""
    
    # Common properties
    dof: List[bool] = field(default_factory=lambda: [False] * 6)
    fixed: List[bool] = field(default_factory=lambda: [False] * 6)
    stiffness: List[float] = field(default_factory=lambda: [0.0] * 6)
    damping: List[float] = field(default_factory=lambda: [0.0] * 6)
    dj2: float = 0.0
    dj3: float = 0.0
    
    # Nonlinear properties
    nonlinear: List[bool] = field(default_factory=lambda: [False] * 6)
    k_initial: List[float] = field(default_factory=lambda: [0.0] * 6)
    
    # Damper properties
    c_nonlinear: List[float] = field(default_factory=lambda: [0.0] * 6)
    c_exponent: List[float] = field(default_factory=lambda: [1.0] * 6)
    
    # Gap / hook properties
    opening: List[float] = field(default_factory=lambda: [0.0] * 6)
    
    # Weight and mass properties
    weight: float = 0.0
    mass: float = 0.0
    r1: float = 0.0
    r2: float = 0.0
    r3: float = 0.0
    
    # Coupling flags
    stiffness_coupled: bool = False
    damping_coupled: bool = False
    
    notes: str = ""
    guid: Optional[str] = None
    
    _object_type: ClassVar[str] = "PropLink"

    @classmethod
    def get_by_name(cls, model, name: str) -> 'LinkSection':
        """Get a link property by name."""
        prop = cls(name=name)
        prop._get(model)
        return prop
    
    @classmethod
    def get_all(cls, model) -> List['LinkSection']:
        """Get all link properties."""
        names = cls.get_name_list(model)
        return [cls.get_by_name(model, n) for n in names]
    
    @staticmethod
    def get_count(model) -> int:
        """Get the total number of link properties."""
        return model.PropLink.Count()
    
    @staticmethod
    @model_operation(read_only=True)
    def get_name_list(model) -> List[str]:
        """Get the list of link property names."""
        return read_name_list(model, "PropLink")

    def _get(self, model) -> 'LinkSection':
        """Load link property data from SAP2000."""
        kind, = required_values("PropLink.GetTypeOAPI", self.name, lambda: model.PropLink.GetTypeOAPI(self.name), integer)
        readers = {LinkSectionType.LINEAR: self._get_linear, LinkSectionType.DAMPER: self._get_damper,
                   LinkSectionType.GAP: self._get_gap, LinkSectionType.HOOK: self._get_hook}
        if kind not in readers:
            from PySap2000.exceptions import SectionError
            raise SectionError("Unsupported link definition", details={"operation": "PropLink.GetTypeOAPI",
                               "object": self.name, "type": kind, "native_return_code": 0})
        self.section_type = LinkSectionType(kind)
        self.type_name = LINK_TYPE_NAMES[self.section_type]
        readers[kind](model)
        self._get_weight_and_mass(model)
        return self
    
    def _get_linear(self, model):
        def valid(dof, fixed, k, c, dj2, dj3, coupled_k, coupled_c, notes, guid):
            return (vector(6, boolean)(dof) and vector(6, boolean)(fixed) and valid_numbers(dj2, dj3)
                    and boolean(coupled_k) and boolean(coupled_c) and optional_text(notes) and optional_text(guid)
                    and vector(21 if coupled_k else 6)(k) and vector(21 if coupled_c else 6)(c))
        values = required_fields("PropLink.GetLinear", self.name, lambda: model.PropLink.GetLinear(self.name),
                                 10, validate=valid)
        self.dof, self.fixed, self.stiffness, self.damping = map(list, values[:4])
        (self.dj2, self.dj3, self.stiffness_coupled, self.damping_coupled, self.notes, self.guid) = values[4:]
    
    def _get_damper(self, model):
        values = required_values(
            "PropLink.GetDamper", self.name, lambda: model.PropLink.GetDamper(self.name),
            vector(6, boolean), vector(6, boolean), vector(6, boolean), *([vector(6)] * 5),
            valid_numbers, valid_numbers, optional_text, optional_text,
        )
        (self.dof, self.fixed, self.nonlinear, self.stiffness, self.damping,
         self.k_initial, self.c_nonlinear, self.c_exponent) = map(list, values[:8])
        self.dj2, self.dj3, self.notes, self.guid = values[8:]
    
    def _get_gap(self, model):
        values = required_values(
            "PropLink.GetGap", self.name, lambda: model.PropLink.GetGap(self.name),
            vector(6, boolean), vector(6, boolean), vector(6, boolean), *([vector(6)] * 4),
            valid_numbers, valid_numbers, optional_text, optional_text,
        )
        (self.dof, self.fixed, self.nonlinear, self.stiffness, self.damping,
         self.k_initial, self.opening) = map(list, values[:7])
        self.dj2, self.dj3, self.notes, self.guid = values[7:]
    
    def _get_hook(self, model):
        values = required_values(
            "PropLink.GetHook", self.name, lambda: model.PropLink.GetHook(self.name),
            vector(6, boolean), vector(6, boolean), vector(6, boolean), *([vector(6)] * 4),
            valid_numbers, valid_numbers, optional_text, optional_text,
        )
        (self.dof, self.fixed, self.nonlinear, self.stiffness, self.damping,
         self.k_initial, self.opening) = map(list, values[:7])
        self.dj2, self.dj3, self.notes, self.guid = values[7:]
    
    def _get_weight_and_mass(self, model):
        self.weight, self.mass, self.r1, self.r2, self.r3 = required_values(
            "PropLink.GetWeightAndMass", self.name, lambda: model.PropLink.GetWeightAndMass(self.name),
            *([valid_numbers] * 5),
        )

    def _create(self, model) -> int:
        """Create the link property in SAP2000."""
        from PySap2000.logger import get_logger
        _log = get_logger("link_section")
        if self.name:
            try:
                existing = creation_names(model, self._object_type)
                if self.name in existing:
                    _log.warning(f"LinkSection '{self.name}' already exists, skipped")
                    return CreateSkip.ALREADY_EXISTS
            except Exception as _com_exc:
                propagate_com_error(_com_exc, context="section/link_section.py")
                pass
        if self.section_type == LinkSectionType.LINEAR:
            invalidate_table_metadata(model)
            return creation_write(lambda: model.PropLink.SetLinear(
                self.name, self.dof, self.fixed, self.stiffness, self.damping,
                self.dj2, self.dj3, self.stiffness_coupled, self.damping_coupled,
                self.notes, self.guid or ""
            ), context="PropLink.SetLinear")
        elif self.section_type == LinkSectionType.DAMPER:
            invalidate_table_metadata(model)
            return creation_write(lambda: model.PropLink.SetDamper(
                self.name, self.dof, self.fixed, self.nonlinear,
                self.stiffness, self.damping, self.k_initial,
                self.c_nonlinear, self.c_exponent, self.dj2, self.dj3,
                self.notes, self.guid or ""
            ), context="PropLink.SetDamper")
        elif self.section_type == LinkSectionType.GAP:
            invalidate_table_metadata(model)
            return creation_write(lambda: model.PropLink.SetGap(
                self.name, self.dof, self.fixed, self.nonlinear,
                self.stiffness, self.damping, self.k_initial, self.opening,
                self.dj2, self.dj3, self.notes, self.guid or ""
            ), context="PropLink.SetGap")
        elif self.section_type == LinkSectionType.HOOK:
            invalidate_table_metadata(model)
            return creation_write(lambda: model.PropLink.SetHook(
                self.name, self.dof, self.fixed, self.nonlinear,
                self.stiffness, self.damping, self.k_initial, self.opening,
                self.dj2, self.dj3, self.notes, self.guid or ""
            ), context="PropLink.SetHook")
        else:
            return -1
    
    def _delete(self, model) -> int:
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        return com_ret(model.PropLink.Delete(self.name), context="PropLink.Delete")

