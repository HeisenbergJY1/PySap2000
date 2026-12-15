"""Engineering quantities and their coherent SAP2000 dimensions."""

from enum import Enum
from typing import NamedTuple


class Quantity(str, Enum):
    """Distinct engineering meanings can share a physical dimension."""

    LENGTH = "length"
    AREA = "area"
    SECTION_MODULUS = "section_modulus"
    INERTIA = "inertia"
    CURVATURE = "curvature"
    FORCE = "force"
    MOMENT = "moment"
    STRESS = "stress"
    PRESSURE = "pressure"
    DISTRIBUTED_FORCE = "distributed_force"
    DISTRIBUTED_MOMENT = "distributed_moment"
    VOLUME = "gross_volume"
    MASS = "mass"
    MASS_PER_LENGTH = "mass_per_length"
    MASS_PER_AREA = "mass_per_area"
    MASS_DENSITY = "mass_density"
    WEIGHT_DENSITY = "weight_density"
    ACCELERATION = "acceleration"
    TEMPERATURE = "temperature"
    TEMPERATURE_INCREMENT = "temperature_increment"
    TEMPERATURE_GRADIENT = "temperature_gradient"
    THERMAL_EXPANSION = "thermal_expansion"
    ROTATION = "rotation"
    GEOMETRY_ANGLE = "geometry_angle"
    TIME = "time"
    FREQUENCY = "frequency"
    CIRCULAR_FREQUENCY = "circular_frequency"
    EIGENVALUE = "eigenvalue"
    DIMENSIONLESS = "dimensionless"

    @property
    def dimension(self) -> "Dimension":
        return _DIMENSIONS[self]


class Dimension(NamedTuple):
    """Exponents of force, length, seconds and temperature difference."""

    force: int = 0
    length: int = 0
    time: int = 0
    temperature: int = 0


_DIMENSIONS = {
    Quantity.LENGTH: Dimension(length=1),
    Quantity.AREA: Dimension(length=2),
    Quantity.SECTION_MODULUS: Dimension(length=3),
    Quantity.INERTIA: Dimension(length=4),
    Quantity.CURVATURE: Dimension(length=-1),
    Quantity.FORCE: Dimension(force=1),
    Quantity.MOMENT: Dimension(force=1, length=1),
    Quantity.STRESS: Dimension(force=1, length=-2),
    Quantity.PRESSURE: Dimension(force=1, length=-2),
    Quantity.DISTRIBUTED_FORCE: Dimension(force=1, length=-1),
    Quantity.DISTRIBUTED_MOMENT: Dimension(force=1),
    Quantity.VOLUME: Dimension(length=3),
    Quantity.MASS: Dimension(force=1, length=-1, time=2),
    Quantity.MASS_PER_LENGTH: Dimension(force=1, length=-2, time=2),
    Quantity.MASS_PER_AREA: Dimension(force=1, length=-3, time=2),
    Quantity.MASS_DENSITY: Dimension(force=1, length=-4, time=2),
    Quantity.WEIGHT_DENSITY: Dimension(force=1, length=-3),
    Quantity.ACCELERATION: Dimension(length=1, time=-2),
    Quantity.TEMPERATURE: Dimension(temperature=1),
    Quantity.TEMPERATURE_INCREMENT: Dimension(temperature=1),
    Quantity.TEMPERATURE_GRADIENT: Dimension(temperature=1, length=-1),
    Quantity.THERMAL_EXPANSION: Dimension(temperature=-1),
    Quantity.ROTATION: Dimension(),
    Quantity.GEOMETRY_ANGLE: Dimension(),
    Quantity.TIME: Dimension(time=1),
    Quantity.FREQUENCY: Dimension(time=-1),
    Quantity.CIRCULAR_FREQUENCY: Dimension(time=-1),
    Quantity.EIGENVALUE: Dimension(time=-2),
    Quantity.DIMENSIONLESS: Dimension(),
}
