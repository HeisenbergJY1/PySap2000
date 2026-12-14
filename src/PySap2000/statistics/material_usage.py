"""Volume and mass of prismatic frames classified by assigned material type."""

from dataclasses import dataclass, field
from typing import ClassVar, Optional, Type, TypeVar

from PySap2000._quantities import number
from PySap2000.contracts import model_operation
from PySap2000.structure_core import MaterialType

from .frame_mass import NameFilter


@dataclass
class MaterialQuantity:
    """Gross geometric volume in m³ and corresponding material mass in kg."""

    volume_m3: float = 0.0
    mass_kg: float = 0.0

    def _add(self, name, volume_m3, mass_kg):
        self.volume_m3 = number(self.volume_m3 + volume_m3, name, "total volume in m³")
        self.mass_kg = number(self.mass_kg + mass_kg, name, "total mass in kg")


_Usage = TypeVar("_Usage", bound="MaterialUsage")


@dataclass
class MaterialUsage(MaterialQuantity):
    """Frame totals and subtotals by SAP2000 material type.

    The assignment override takes precedence over the section's material.
    Each frame contributes its full section area times its table length to
    one effective material. Composite constituents are not separated.
    """

    by_type: dict[MaterialType, MaterialQuantity] = field(default_factory=dict)
    by_section: dict[str, MaterialQuantity] = field(default_factory=dict)
    by_material: dict[str, MaterialQuantity] = field(default_factory=dict)
    by_group: dict[str, MaterialQuantity] = field(default_factory=dict)
    _material_type: ClassVar[Optional[MaterialType]] = None

    @classmethod
    @model_operation(read_only=True, calculations=("volume_m3", "mass_kg"))
    def calculate(
        cls: Type[_Usage],
        model,
        group_by: Optional[str] = None,
        frame_names: Optional[NameFilter] = None,
    ) -> _Usage:
        """Always report by type. Optionally also group by section, material or group.

        A single name selects one frame. None selects all frames and an empty
        iterable selects none. Overlapping SAP groups do not inflate the totals.
        """
        from ._usage import calculate

        return calculate(model, "Frame", frame_names, group_by, cls(), material_type=cls._material_type)


class ConcreteUsage(MaterialUsage):
    """Gross volume in m³ and mass in kg of frames assigned MaterialType.CONCRETE."""

    _material_type = MaterialType.CONCRETE
