"""Standalone read-only model diagnostics, independent of any host or protocol."""

from . import members, reads
from .inspector import ModelInspector
from .types import (
    DEFINITION_CHECKS,
    LOAD_CHECKS,
    PROPERTY_CHECKS,
    SPATIAL_CHECKS,
    Assessment,
    Check,
    Finding,
    Gap,
    InspectionResult,
)

__all__ = [
    "DEFINITION_CHECKS",
    "LOAD_CHECKS",
    "PROPERTY_CHECKS",
    "SPATIAL_CHECKS",
    "Assessment",
    "Check",
    "Finding",
    "Gap",
    "InspectionResult",
    "ModelInspector",
    "members",
    "reads",
]
