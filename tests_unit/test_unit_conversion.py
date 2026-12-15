"""Pure display-unit conversion with independent physical reference values."""
import math

import pytest

from PySap2000.global_parameters import (
    ENGINEERING_UNITS, SI_UNITS, Quantity as Q, UnitConversion, Units, UnitSystem,
)


@pytest.mark.parametrize("system", list(UnitSystem))
def test_profiles_cover_every_quantity_and_round_trip(system):
    conversion = UnitConversion.from_units(system)
    force, length, temp = Units.get_unit_description(system).split("-")
    assert Units.get_force_unit(system) == force
    assert Units.get_length_unit(system) == length
    assert Units.get_temp_unit(system) == "°" + temp
    assert conversion.fahrenheit == (system.value <= 4)
    for profile in (ENGINEERING_UNITS, SI_UNITS):
        assert set(profile) == set(Q)
        for quantity, label in profile.items():
            converted = conversion.convert(-7.5, quantity, label)
            assert conversion.to_native(converted, quantity, label) == pytest.approx(-7.5)
            if profile is ENGINEERING_UNITS:
                assert conversion.convert(-7.5, quantity) == converted
                assert conversion.to_native(converted, quantity) == pytest.approx(-7.5)
    with pytest.raises(TypeError):
        ENGINEERING_UNITS[Q.LENGTH] = "ft"


@pytest.mark.parametrize("quantity,native,engineering", [
    (Q.LENGTH, 3.5, 3500), (Q.AREA, .02, 20000),
    (Q.VOLUME, .02, .02), (Q.SECTION_MODULUS, .02, 2e7),
    (Q.INERTIA, 1e-6, 1e6), (Q.CURVATURE, 2, .002),
    (Q.FORCE, -5, -5), (Q.MOMENT, 120, 120),
    (Q.STRESS, 250000, 250), (Q.PRESSURE, 250000, 250000),
    (Q.DISTRIBUTED_FORCE, 8, 8), (Q.DISTRIBUTED_MOMENT, 8, 8),
    (Q.MASS, 7.85, 7850), (Q.MASS_PER_LENGTH, .157, 157),
    (Q.MASS_PER_AREA, .12, 120), (Q.MASS_DENSITY, 7.85, 7850),
    (Q.WEIGHT_DENSITY, 78, 78), (Q.ACCELERATION, 9.81, 9.81),
    (Q.ROTATION, .3, .3), (Q.GEOMETRY_ANGLE, 30, 30),
])
def test_engineering_profile_keeps_engineering_purposes_distinct(quantity, native, engineering):
    conversion = UnitConversion.from_units(UnitSystem.KN_M_C)
    assert conversion.convert(native, quantity) == pytest.approx(engineering)
    assert conversion.to_native(engineering, quantity) == pytest.approx(native)


def test_explicit_labels_and_legacy_methods():
    metric = UnitConversion.from_units(6)
    assert metric.convert(3.5, Q.LENGTH, "mm") == 3500
    assert metric.convert(250000, Q.STRESS, "MPa") == 250
    assert metric.convert(120, Q.MOMENT, "kN*m") == 120
    assert metric.to_native(3500, Q.LENGTH, "mm") == 3.5
    assert metric.convert(180, Q.GEOMETRY_ANGLE, "rad") == pytest.approx(math.pi)
    assert metric.convert(math.pi, Q.ROTATION, "deg") == pytest.approx(180)
    assert metric.mass_per_length_to_kg_m(.02, 7.85) == pytest.approx(157)
    assert UnitConversion(1000, 1).length_to_m(2) == 2
    assert UnitConversion.from_units(9).convert(1e6, Q.MOMENT, "kN*m") == pytest.approx(1)
    assert UnitConversion.from_units(4).convert(1, Q.MOMENT, "N*m") == pytest.approx(1355.81794833)
    assert metric.convert(1, "length", "cm") == 100


def test_fahrenheit_only_absolute_temperatures_have_an_offset():
    imperial = UnitConversion.from_units(UnitSystem.LB_IN_F)
    assert Units.get_temp_unit(UnitSystem.LB_IN_F) == "°F"
    assert Units.get_temp_unit(UnitSystem.KN_M_C) == "°C"
    assert imperial.convert(32, Q.TEMPERATURE) == 0
    assert imperial.to_native(0, Q.TEMPERATURE) == 32
    assert imperial.convert(18, Q.TEMPERATURE_INCREMENT) == pytest.approx(10)
    assert imperial.convert(18, Q.TEMPERATURE_GRADIENT) == pytest.approx(10 / 25.4)
    assert imperial.convert(6.5e-6, Q.THERMAL_EXPANSION) == pytest.approx(11.7e-6)
    assert UnitConversion.from_units(6).convert(100, Q.TEMPERATURE, "degF") == pytest.approx(212)


@pytest.mark.parametrize("bad", [True, "3", None, math.nan, math.inf, -math.inf, 10**400])
def test_reject_invalid_numbers_even_on_identity(bad):
    conversion = UnitConversion.from_units(6)
    for method in (conversion.convert, conversion.to_native):
        with pytest.raises(ValueError):
            method(bad, Q.FORCE)


def test_reject_overflow_unknown_or_incompatible_units():
    conversion = UnitConversion.from_units(6)
    with pytest.raises(ValueError, match="finite"):
        conversion.convert(1e308, Q.LENGTH)
    for quantity, label in [(Q.LENGTH, "kg"), (Q.TEMPERATURE_INCREMENT, "degC"),
                            (Q.MASS_DENSITY, "kN/m^3"), ("invalid", "mm"), (Q.LENGTH, "")]:
        for method in (conversion.convert, conversion.to_native):
            with pytest.raises(ValueError):
                method(1., quantity, label)
