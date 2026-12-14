"""Read-only observations. No report codes, acceptance policy, or transport types."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from ..exceptions import COMError


class Check(str, Enum):
    COINCIDENT_POINTS = "coincident_points"
    ISOLATED_POINTS = "isolated_points"
    ZERO_LENGTH_FRAMES = "zero_length_frames"
    SHORT_FRAMES = "short_frames"
    OVERLAPPING_FRAMES = "overlapping_frames"
    MISSING_ENDPOINTS = "missing_endpoints"
    TOO_FEW_VERTICES = "too_few_vertices"
    DEGENERATE_AREAS = "degenerate_areas"
    REPEATED_VERTICES = "repeated_vertices"
    UNCONNECTED_INTERSECTIONS = "unconnected_intersections"
    NO_POINT_RESTRAINTS = "no_point_restraints"
    DETACHED_RESTRAINTS = "detached_restraints"
    DISCONNECTED_COMPONENTS = "disconnected_components"
    INCOMPLETE_CONNECTIVITY = "incomplete_connectivity"
    FRAME_ASSIGNMENTS = "frame_assignments"
    AREA_ASSIGNMENTS = "area_assignments"
    SECTION_MATERIALS = "section_materials"
    SECTION_DIMENSIONS = "section_dimensions"
    MATERIAL_PROPERTIES = "material_properties"
    UNASSIGNED_SECTIONS = "unassigned_sections"
    PATTERN_REFERENCES = "pattern_references"
    EMPTY_LOAD_CASES = "empty_load_cases"
    COMBINATION_REFERENCES = "combination_references"
    MULTIPLE_SELF_WEIGHT_PATTERNS = "multiple_self_weight_patterns"
    UNREFERENCED_PATTERNS = "unreferenced_patterns"
    EMPTY_COMBINATIONS = "empty_combinations"
    NO_ENABLED_CASES = "no_enabled_cases"
    UNFINISHED_CASES = "unfinished_cases"


PROPERTY_CHECKS = frozenset(
    {
        Check.FRAME_ASSIGNMENTS,
        Check.AREA_ASSIGNMENTS,
        Check.SECTION_MATERIALS,
        Check.SECTION_DIMENSIONS,
        Check.MATERIAL_PROPERTIES,
        Check.UNASSIGNED_SECTIONS,
    }
)

LOAD_CHECKS = frozenset(
    {
        Check.PATTERN_REFERENCES,
        Check.EMPTY_LOAD_CASES,
        Check.COMBINATION_REFERENCES,
        Check.MULTIPLE_SELF_WEIGHT_PATTERNS,
        Check.UNREFERENCED_PATTERNS,
        Check.EMPTY_COMBINATIONS,
        Check.NO_ENABLED_CASES,
        Check.UNFINISHED_CASES,
    }
)
DEFINITION_CHECKS = PROPERTY_CHECKS | LOAD_CHECKS
SPATIAL_CHECKS = frozenset(Check) - DEFINITION_CHECKS


@dataclass(frozen=True)
class Finding:
    object_type: str
    object_names: tuple[str, ...]
    evidence: dict[str, Any]


@dataclass(frozen=True)
class Gap:
    """An observation was unavailable, not necessarily a defect in the model."""

    reason: str
    operation: Optional[str] = None
    object_name: Optional[str] = None
    native_return_code: Optional[int] = None
    malformed: bool = False

    @classmethod
    def from_error(cls, label: str, error: COMError) -> Gap:
        details = error.details
        return cls(
            f"{label}: {error.message}",
            details.get("operation"),
            details.get("object"),
            details.get("native_return_code"),
            bool(details.get("malformed")),
        )


@dataclass
class Assessment:
    """Counts refer to observed objects, not Cartesian products or a safety verdict."""

    assessed_count: int = 0
    findings: list[Finding] = field(default_factory=list)
    gaps: list[Gap] = field(default_factory=list)

    @property
    def complete(self) -> bool:
        return self.assessed_count > 0 and not self.gaps


@dataclass
class InspectionResult:
    """Detached result from one operation. Targets exclude added incident vertices."""

    targets: dict[str, tuple[str, ...]]
    checks: dict[Check, Assessment]
    unsupported: tuple[str, ...] = ()

    @property
    def partial(self) -> bool:
        return bool(self.unsupported) or any(not a.complete for a in self.checks.values())
