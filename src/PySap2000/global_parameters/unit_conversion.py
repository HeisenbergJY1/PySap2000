"""Pure conversion of coherent SAP2000 display units (seconds, force, length)."""

import math
from dataclasses import dataclass
from functools import lru_cache
from numbers import Integral, Real
from typing import Optional, Union

from .quantities import Quantity as Q
from .unit_profiles import ENGINEERING_UNITS, SI_UNITS
from .units import UnitSystem, _UNIT_COMPONENTS

_FORCE_N = {
    "N": 1.0,
    "kN": 1000.0,
    "kgf": 9.80665,
    "tonf": 9806.65,
    "lb": 4.4482216152605,
    "kip": 4448.2216152605,
}
_LENGTH_M = {"m": 1.0, "cm": 0.01, "mm": 0.001, "in": 0.0254, "ft": 0.3048}
_C_PER_F = 5 / 9
_RAD_PER_DEG = math.pi / 180


def _unit_scales():
    """SI magnitudes per explicit unit. Resolve symbols only within their quantity."""
    scales = {q: {label: 1.0} for q, label in SI_UNITS.items()}
    scales[Q.LENGTH].update(_LENGTH_M)
    scales[Q.FORCE].update(_FORCE_N)
    for label, length in _LENGTH_M.items():
        # Express decimal powers directly to avoid rounding mm^4 twice.
        exponent = {"m": 0, "cm": -2, "mm": -3}.get(label)
        scales[Q.CURVATURE]["1/" + label] = 1 / length
        scales[Q.ACCELERATION][label + "/s^2"] = length
        scales[Q.TEMPERATURE_GRADIENT]["delta_degC/" + label] = 1 / length
        scales[Q.TEMPERATURE_GRADIENT]["delta_degF/" + label] = _C_PER_F / length
        for q in (Q.AREA, Q.VOLUME, Q.SECTION_MODULUS, Q.INERTIA):
            power = q.dimension.length
            scales[q][f"{label}^{power}"] = (
                10.0 ** (exponent * power) if exponent is not None else length ** power
            )
        for force_label, force in _FORCE_N.items():
            scales[Q.MOMENT][f"{force_label}*{label}"] = force * length
            scales[Q.DISTRIBUTED_FORCE][f"{force_label}/{label}"] = force / length
            scales[Q.DISTRIBUTED_MOMENT][f"{force_label}*{label}/{label}"] = force
            scales[Q.WEIGHT_DENSITY][f"{force_label}/{label}^3"] = force / length**3
            for q in (Q.STRESS, Q.PRESSURE):
                scales[q][f"{force_label}/{label}^2"] = force / length**2
    for q in (Q.STRESS, Q.PRESSURE):
        scales[q].update(kPa=1e3, MPa=1e6, GPa=1e9)
    for q in (Q.ROTATION, Q.GEOMETRY_ANGLE):
        scales[q]["deg"] = _RAD_PER_DEG
    scales[Q.TEMPERATURE]["degF"] = _C_PER_F
    scales[Q.TEMPERATURE_INCREMENT]["delta_degF"] = _C_PER_F
    scales[Q.THERMAL_EXPANSION]["1/delta_degF"] = 1 / _C_PER_F
    return scales


_SCALES = _unit_scales()


def _require_finite(value):
    try:
        if isinstance(value, Real) and not isinstance(value, bool) and math.isfinite(value):
            return
    except OverflowError:
        pass
    raise ValueError("Expected a finite real value")


@dataclass(frozen=True)
class UnitConversion:
    """SI scale factors for one display system. No model or COM reference."""

    force_n: float
    length_m: float
    fahrenheit: bool = False

    @classmethod
    def from_units(cls, units: Union[UnitSystem, int]) -> "UnitConversion":
        if isinstance(units, bool) or not isinstance(units, Integral):
            raise ValueError("Expected a SAP2000 unit system")
        force, length, temperature = _UNIT_COMPONENTS[UnitSystem(units)]
        return cls(_FORCE_N[force], _LENGTH_M[length], temperature == "F")

    def convert(self, value: float, quantity: Union[Q, str], unit: Optional[str] = None) -> float:
        """Convert a SAP2000 display value to an explicit label or the engineering default."""
        return self._convert(value, quantity, unit, inverse=False)

    def to_native(self, value: float, quantity: Union[Q, str], unit: Optional[str] = None) -> float:
        """Convert an explicit or engineering value back to SAP2000 display units."""
        return self._convert(value, quantity, unit, inverse=True)

    @lru_cache(maxsize=2048)
    def _scales(self, quantity: Q, unit: str):
        try:
            external = _SCALES[quantity][unit]
        except KeyError:
            raise ValueError(f"Unsupported unit {unit!r} for {quantity.value}") from None
        # Time is always in seconds. SAP2000 reports geometry angles in degrees
        # and rotations in radians. Only an absolute temperature has an origin.
        d = quantity.dimension
        native = (self.force_n ** d.force * self.length_m ** d.length
                  * (_C_PER_F if self.fahrenheit else 1.) ** d.temperature)
        if quantity is Q.GEOMETRY_ANGLE:
            native = _RAD_PER_DEG
        native_zero = 32. if self.fahrenheit and quantity is Q.TEMPERATURE else 0.
        return native, native_zero, external, 32. if unit == "degF" else 0.

    def _convert(self, value, quantity, unit, *, inverse):
        _require_finite(value)
        if not isinstance(quantity, Q):
            quantity = Q(quantity)
        if unit is None:
            unit = ENGINEERING_UNITS[quantity]
        if not isinstance(unit, str):
            raise ValueError("Expected a unit label")
        source, origin, target, offset = self._scales(quantity, unit)
        if inverse:
            source, target, origin, offset = target, source, offset, origin
        if source == target and origin == offset:
            return value
        factor = source / target
        result = (value - origin) * factor + offset if origin or offset else value * factor
        _require_finite(result)
        return result

    def length_to_m(self, length: float) -> float:
        return length * self.length_m

    def area_to_m2(self, area: float) -> float:
        return area * self.length_m**2

    def mass_density_to_kg_m3(self, density: float) -> float:
        """Mass per volume has dimensions F·s²/L⁴, not F/L³ (weight density)."""
        return density * self.force_n / self.length_m**4

    def mass_per_length_to_kg_m(self, area: float, mass_density: float) -> float:
        return self.area_to_m2(area) * self.mass_density_to_kg_m3(mass_density)
