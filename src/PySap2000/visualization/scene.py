# -*- coding: utf-8 -*-
"""
Immutable scene model for visualization backends.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import uuid4
from PySap2000.geometry._axes import validate_basis
from types import MappingProxyType
from typing import Any, Literal, Mapping, Optional, Tuple, Union
from PySap2000.utils.validation import validate_coordinate


FrameObjectKind = Literal["frame", "cable"]
SectionCatalogKey = Union[str, tuple[FrameObjectKind, str]]


def _freeze_value(value):
    if isinstance(value, Mapping):
        return MappingProxyType({str(key): _freeze_value(item) for key, item in value.items()})
    if isinstance(value, (tuple, list)):
        return tuple(_freeze_value(item) for item in value)
    if isinstance(value, (set, frozenset)):
        return frozenset(_freeze_value(item) for item in value)
    return value


def _freeze_mapping(value: Optional[Mapping[str, Any]]) -> Mapping[str, Any]:
    return _freeze_value(value if value is not None else {})


@dataclass(frozen=True)
class SceneMetadata:
    model_name: str = ""
    units: str = "N-m-C"
    source: str = "SAP2000"
    model_id: str = field(default_factory=lambda: uuid4().hex)
    scope: str = ""  # Empty means full-model coverage of the included object kinds.
    object_kinds: frozenset = frozenset({"point", "frame", "cable", "area", "restraint"})

    def __post_init__(self):
        kinds = frozenset(self.object_kinds)
        if not kinds <= {"point", "frame", "cable", "area", "restraint"}:
            raise ValueError("Unknown scene object kind")
        object.__setattr__(self, "object_kinds", kinds)


@dataclass(frozen=True)
class SceneNode:
    name: str
    x: float
    y: float
    z: float
    groups: Tuple[str, ...] = ()

    def __post_init__(self):
        for axis in "xyz":
            validate_coordinate(getattr(self, axis), axis)
        object.__setattr__(self, "groups", tuple(self.groups))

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
    object_kind: FrameObjectKind = "frame"
    local_axes: Optional[Tuple[Tuple[float, float, float], ...]] = None
    groups: Tuple[str, ...] = ()

    def __post_init__(self):
        if self.object_kind not in ("frame", "cable"):
            raise ValueError("SceneFrame object_kind must be 'frame' or 'cable'")
        object.__setattr__(self, "section_parameters", _freeze_mapping(self.section_parameters))
        object.__setattr__(self, "local_axes", validate_basis(self.local_axes))
        object.__setattr__(self, "groups", tuple(dict.fromkeys(self.groups or ((self.group,) if self.group else ()))))

    @property
    def object_identity(self) -> tuple[FrameObjectKind, str]:
        """Native object name qualified by its SAP2000 category."""
        return (self.object_kind, self.name)


@dataclass(frozen=True)
class SceneArea:
    name: str
    points: Tuple[str, ...]
    section_name: str = ""
    group: str = ""
    local_axis_angle: float = 0.0
    groups: Tuple[str, ...] = ()

    def __post_init__(self):
        object.__setattr__(self, "points", tuple(self.points))
        object.__setattr__(self, "groups", tuple(dict.fromkeys(self.groups or ((self.group,) if self.group else ()))))


@dataclass(frozen=True)
class SceneRestraint:
    node: str
    ux: bool = False
    uy: bool = False
    uz: bool = False
    rx: bool = False
    ry: bool = False
    rz: bool = False

    local_axes: Optional[Tuple[Tuple[float, float, float], ...]] = ((1., 0., 0.), (0., 1., 0.), (0., 0., 1.))

    def __post_init__(self):
        object.__setattr__(self, "local_axes", validate_basis(self.local_axes))



@dataclass(frozen=True)
class Scene3D:
    metadata: SceneMetadata = field(default_factory=SceneMetadata)
    nodes: Tuple[SceneNode, ...] = ()
    frames: Tuple[SceneFrame, ...] = ()
    areas: Tuple[SceneArea, ...] = ()
    restraints: Tuple[SceneRestraint, ...] = ()
    section_catalog: Mapping[SectionCatalogKey, SectionDefinition] = field(default_factory=dict)

    def __post_init__(self):
        object.__setattr__(self, "nodes", tuple(self.nodes))
        object.__setattr__(self, "frames", tuple(self.frames))
        object.__setattr__(self, "areas", tuple(self.areas))
        object.__setattr__(self, "restraints", tuple(self.restraints))

        node_names = {node.name for node in self.nodes}
        for label, values in (("node", self.nodes), ("area", self.areas)):
            if len({item.name for item in values}) != len(values):
                raise ValueError(f"Duplicate {label} names in scene")
        if len({frame.object_identity for frame in self.frames}) != len(self.frames):
            raise ValueError("Duplicate frame names in scene")
        for frame in self.frames:
            if frame.start_node not in node_names or frame.end_node not in node_names:
                raise ValueError(f"Frame {frame.name} references a missing node")
        for area in self.areas:
            if len(area.points) < 3 or any(name not in node_names for name in area.points):
                raise ValueError(f"Area {area.name} has invalid node references")
        for restraint in self.restraints:
            if restraint.node not in node_names:
                raise ValueError(f"Restraint references missing node {restraint.node}")

        catalog = {
            name: value if isinstance(value, SectionDefinition) else SectionDefinition(**value)
            for name, value in dict(self.section_catalog).items()
        }
        object.__setattr__(self, "section_catalog", MappingProxyType(catalog))

    def section_for_frame(self, frame: SceneFrame) -> Optional[SectionDefinition]:
        """Resolve typed properties, retaining native-name lookup for old scenes.

        Extraction qualifies catalog keys as ``(object_kind, section_name)``
        only when frame and cable property names collide. Display names remain
        native, and callers should use this helper for either catalog shape.
        """
        section = self.section_catalog.get((frame.object_kind, frame.section_name))
        return section if section is not None else self.section_catalog.get(frame.section_name)

    @property
    def node_map(self) -> Mapping[str, Tuple[float, float, float]]:
        return MappingProxyType({node.name: node.xyz for node in self.nodes})
