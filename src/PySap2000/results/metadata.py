"""Units and coordinate-system context attached to primary result rows."""
from dataclasses import dataclass, replace
from typing import Optional
from PySap2000.global_parameters.units import UnitSystem, Units
from ._read_context import current_context


@dataclass(frozen=True)
class ResultMetadata:
    unit_system: Optional[UnitSystem] = None
    coordinate_system: str = "local"
    source: str = ""

    @property
    def force_unit(self) -> str:
        return Units.get_force_unit(self.unit_system) if self.unit_system is not None else ""

    @property
    def length_unit(self) -> str:
        return Units.get_length_unit(self.unit_system) if self.unit_system is not None else ""

    @property
    def moment_unit(self) -> str:
        return f"{self.force_unit}*{self.length_unit}" if self.unit_system is not None else ""

    def to_dict(self) -> dict:
        return {"unit_system": int(self.unit_system) if self.unit_system is not None else None,
                "coordinate_system": self.coordinate_system, "source": self.source,
                "force_unit": self.force_unit, "length_unit": self.length_unit,
                "moment_unit": self.moment_unit, "rotation_unit": "rad"}


def capture_result_metadata(model, source: str) -> ResultMetadata:
    """Capture units once per query or read scope, retaining the reader source."""
    context = current_context(model)
    unit_context = context.units if context is not None else None
    metadata = unit_context.metadata if unit_context is not None else None
    if metadata is None:
        getter = getattr(model, "GetPresentUnits", None)
        units = UnitSystem(getter()) if callable(getter) else None
        metadata = ResultMetadata(unit_system=units)
        if unit_context is not None:
            unit_context.metadata = metadata
    return replace(metadata, source=source)
