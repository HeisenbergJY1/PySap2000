"""Pure conversion of coherent SAP2000 display units (seconds, force, length)."""

from dataclasses import dataclass
from numbers import Integral

from .units import Units, UnitSystem

_FORCE_N = {
    "N": 1.0,
    "kN": 1000.0,
    "kgf": 9.80665,
    "tonf": 9806.65,
    "lb": 4.4482216152605,
    "kip": 4448.2216152605,
}
_LENGTH_M = {"m": 1.0, "cm": 0.01, "mm": 0.001, "in": 0.0254, "ft": 0.3048}


@dataclass(frozen=True)
class UnitConversion:
    """SI scale factors for one display system. No model or COM reference."""

    force_n: float
    length_m: float

    @classmethod
    def from_units(cls, units: UnitSystem) -> "UnitConversion":
        if isinstance(units, bool) or not isinstance(units, Integral):
            raise ValueError("Expected a SAP2000 unit system")
        system = UnitSystem(units)
        return cls(_FORCE_N[Units.get_force_unit(system)], _LENGTH_M[Units.get_length_unit(system)])

    def length_to_m(self, length: float) -> float:
        return length * self.length_m

    def area_to_m2(self, area: float) -> float:
        return area * self.length_m**2

    def mass_density_to_kg_m3(self, density: float) -> float:
        """Mass per volume has dimensions F·s²/L⁴, not F/L³ (weight density)."""
        return density * self.force_n / self.length_m**4

    def mass_per_length_to_kg_m(self, area: float, mass_density: float) -> float:
        return self.area_to_m2(area) * self.mass_density_to_kg_m3(mass_density)
