# -*- coding: utf-8 -*-
"""
Immutable scene model for visualization backends.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any, Mapping, Optional, Tuple


def _freeze_mapping(value: Optional[Mapping[str, Any]]) -> Mapping[str, Any]:
    if value is None:
        return MappingProxyType({})

    frozen: dict[str, Any] = {}
    for key, item in dict(value).items():
        if isinstance(item, dict):
            frozen[str(key)] = _freeze_mapping(item)
        elif isinstance(item, list):
            frozen[str(key)] = tuple(item)
        else:
            frozen[str(key)] = item
    return MappingProxyType(frozen)


@dataclass(frozen=True)
class SceneMetadata:
    model_name: str = ""
    units: str = "N-m-C"
    source: str = "SAP2000"


@dataclass(frozen=True)
class SceneNode:
    name: str
    x: float
    y: float
    z: float
    groups: Tuple[str, ...] = ()

    @property
    def xyz(self) -> Tuple[float, float, float]:
        return (self.x, self.y, self.z)


@dataclass(frozen=True)
class SectionDefinition:
    name: str
    section_type: str
    parameters: Mapping[str, Any] = field(default_factory=dict)
    material: str = ""

    def __post_init__(self):
        object.__setattr__(self, "parameters", _freeze_mapping(self.parameters))


@dataclass(frozen=True)
class SceneFrame:
    name: str
    start_node: str
    end_node: str
    section_name: str = ""
    section_type: str = ""
    material: str = ""
    group: str = ""
    local_axis_angle: float = 0.0
    section_parameters: Mapping[str, Any] = field(default_factory=dict)

    def __post_init__(self):
        object.__setattr__(self, "section_parameters", _freeze_mapping(self.section_parameters))


@dataclass(frozen=True)
class SceneArea:
    name: str
    points: Tuple[str, ...]
    section_name: str = ""
    group: str = ""
    local_axis_angle: float = 0.0


@dataclass(frozen=True)
class SceneRestraint:
    node: str
    ux: bool = False
    uy: bool = False
    uz: bool = False
    rx: bool = False
    ry: bool = False
    rz: bool = False


@dataclass(frozen=True)
class Scene3D:
    metadata: SceneMetadata = field(default_factory=SceneMetadata)
    nodes: Tuple[SceneNode, ...] = ()
    frames: Tuple[SceneFrame, ...] = ()
    areas: Tuple[SceneArea, ...] = ()
    restraints: Tuple[SceneRestraint, ...] = ()
    section_catalog: Mapping[str, SectionDefinition] = field(default_factory=dict)

    def __post_init__(self):
        object.__setattr__(self, "nodes", tuple(self.nodes))
        object.__setattr__(self, "frames", tuple(self.frames))
        object.__setattr__(self, "areas", tuple(self.areas))
        object.__setattr__(self, "restraints", tuple(self.restraints))

        catalog = {
            name: value if isinstance(value, SectionDefinition) else SectionDefinition(**value)
            for name, value in dict(self.section_catalog).items()
        }
        object.__setattr__(self, "section_catalog", MappingProxyType(catalog))

    @property
    def node_map(self) -> Mapping[str, Tuple[float, float, float]]:
        return MappingProxyType({node.name: node.xyz for node in self.nodes})
