"""Read-only unit labels for reports and explicit numerical conversion."""

from types import MappingProxyType
from typing import Mapping

from .quantities import Quantity as Q


SI_UNITS: Mapping[Q, str] = MappingProxyType({
    Q.LENGTH: "m",
    Q.AREA: "m^2",
    Q.SECTION_MODULUS: "m^3",
    Q.INERTIA: "m^4",
    Q.CURVATURE: "1/m",
    Q.FORCE: "N",
    Q.MOMENT: "N*m",
    Q.STRESS: "Pa",
    Q.PRESSURE: "Pa",
    Q.DISTRIBUTED_FORCE: "N/m",
    Q.DISTRIBUTED_MOMENT: "N*m/m",
    Q.VOLUME: "m^3",
    Q.MASS: "kg",
    Q.MASS_PER_LENGTH: "kg/m",
    Q.MASS_PER_AREA: "kg/m^2",
    Q.MASS_DENSITY: "kg/m^3",
    Q.WEIGHT_DENSITY: "N/m^3",
    Q.ACCELERATION: "m/s^2",
    Q.TEMPERATURE: "degC",
    Q.TEMPERATURE_INCREMENT: "delta_degC",
    Q.TEMPERATURE_GRADIENT: "delta_degC/m",
    Q.THERMAL_EXPANSION: "1/delta_degC",
    Q.ROTATION: "rad",
    Q.GEOMETRY_ANGLE: "rad",
    Q.TIME: "s",
    Q.FREQUENCY: "Hz",
    Q.CIRCULAR_FREQUENCY: "rad/s",
    Q.EIGENVALUE: "1/s^2",
    Q.DIMENSIONLESS: "1",
})

ENGINEERING_UNITS: Mapping[Q, str] = MappingProxyType({
    **SI_UNITS,
    Q.LENGTH: "mm",
    Q.AREA: "mm^2",
    Q.SECTION_MODULUS: "mm^3",
    Q.INERTIA: "mm^4",
    Q.CURVATURE: "1/mm",
    Q.FORCE: "kN",
    Q.MOMENT: "kN*m",
    Q.STRESS: "MPa",
    Q.PRESSURE: "kN/m^2",
    Q.DISTRIBUTED_FORCE: "kN/m",
    Q.DISTRIBUTED_MOMENT: "kN*m/m",
    Q.WEIGHT_DENSITY: "kN/m^3",
    Q.TEMPERATURE_GRADIENT: "delta_degC/mm",
    Q.GEOMETRY_ANGLE: "deg",
})
