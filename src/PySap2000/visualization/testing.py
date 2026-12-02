# -*- coding: utf-8 -*-
"""
Test fixtures and lightweight data containers for visualization tests.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Tuple


@dataclass
class FrameData:
    name: str = ""
    start_node: str = ""
    end_node: str = ""
    section: str = ""
    stress_ratio: float = 0.0
    local_axis_angle: float = 0.0
    object_kind: str = "frame"


@dataclass
class RestraintData:
    node: str = ""
    ux: bool = False
    uy: bool = False
    uz: bool = False
    rx: bool = False
    ry: bool = False
    rz: bool = False
    local_axes: tuple = ((1.,0.,0.),(0.,1.,0.),(0.,0.,1.))


@dataclass
class AreaData:
    name: str = ""
    points: List[str] = field(default_factory=list)
    section: str = ""
    local_axis_angle: float = 0.0


@dataclass
class PointLoadData:
    node: str = ""
    load_pattern: str = ""
    fx: float = 0.0
    fy: float = 0.0
    fz: float = 0.0


@dataclass
class FramePointLoadData:
    frame: str = ""
    load_pattern: str = ""
    direction: int = 10
    coord_system: str = "Global"
    dist: float = 0.5
    rel_dist: bool = True
    value: float = 0.0


@dataclass
class FrameDistributedLoadData:
    frame: str = ""
    load_pattern: str = ""
    direction: int = 10
    coord_system: str = "Global"
    dist1: float = 0.0
    dist2: float = 1.0
    rel_dist: bool = True
    val1: float = 0.0
    val2: float = 0.0


@dataclass
class AreaUniformLoadData:
    area: str = ""
    load_pattern: str = ""
    direction: int = 10
    coord_system: str = "Global"
    value: float = 0.0
    source: str = "uniform"
    distribution_type: str = ""


@dataclass
class AreaSurfacePressureLoadData:
    area: str = ""
    load_pattern: str = ""
    face: int = -1
    value: float = 0.0
    pattern_name: str = ""


@dataclass
class PatternLoadData:
    joint_forces: List[PointLoadData] = field(default_factory=list)
    frame_point_forces: List[FramePointLoadData] = field(default_factory=list)
    frame_distributed_forces: List[FrameDistributedLoadData] = field(default_factory=list)
    area_uniform_loads: List[AreaUniformLoadData] = field(default_factory=list)
    area_surface_pressures: List[AreaSurfacePressureLoadData] = field(default_factory=list)

    def is_empty(self) -> bool:
        return not (
            self.joint_forces
            or self.frame_point_forces
            or self.frame_distributed_forces
            or self.area_uniform_loads
            or self.area_surface_pressures
        )


@dataclass
class ModelData:
    nodes: Dict[str, Tuple[float, float, float]] = field(default_factory=dict)
    frames: List[FrameData] = field(default_factory=list)
    areas: List[AreaData] = field(default_factory=list)
    restraints: List[RestraintData] = field(default_factory=list)
    point_loads: Dict[str, List[PointLoadData]] = field(default_factory=dict)
    load_patterns: Dict[str, PatternLoadData] = field(default_factory=dict)
    load_pattern_types: Dict[str, int] = field(default_factory=dict)
    displacements: Dict[str, Dict[str, Tuple[float, float, float]]] = field(default_factory=dict)
    stress_ratios: Dict[str, float] = field(default_factory=dict)
    section_cache: Dict[object, dict] = field(default_factory=dict)
    units: str = ""

    def get_pattern_loads(self, pattern_name: str) -> PatternLoadData:
        return self.load_patterns.get(pattern_name, PatternLoadData())

    def get_load_pattern_names(self) -> List[str]:
        return sorted([name for name, loads in self.load_patterns.items() if not loads.is_empty()])
