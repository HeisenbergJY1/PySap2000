"""Prismatic and nonprismatic frame mass across all materials."""

from dataclasses import dataclass, field
from typing import Iterable, Optional, Union

from PySap2000.contracts import model_operation


NameFilter = Union[str, int, Iterable[Union[str, int]]]


@dataclass
class FrameMass:
    """Frame mass in kg. Only the requested grouping is populated."""

    total: float = 0.0
    by_section: dict[str, float] = field(default_factory=dict)
    by_material: dict[str, float] = field(default_factory=dict)
    by_group: dict[str, float] = field(default_factory=dict)

    @classmethod
    @model_operation(read_only=True, calculations=("mass_kg",))
    def calculate(
        cls,
        model,
        group_by: Optional[str] = None,
        frame_names: Optional[NameFilter] = None,
    ) -> "FrameMass":
        """Include every material. Select frame names and optionally group by section, material or group."""
        from ._usage import calculate

        return calculate(model, "Frame", frame_names, group_by, cls())
