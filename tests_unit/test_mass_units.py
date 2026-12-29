"""Unit-aware COM doubles: SAP displays area, density and length in the same system."""

from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from PySap2000 import COMError
from PySap2000.global_parameters import UnitSystem
from PySap2000.section import FrameSection
from PySap2000.statistics import CableUsage, SteelUsage
from PySap2000.structure_core import Frame

# Independent reference: newtons/force unit and metres/length unit in eUnits order.
SCALES = [
    (4.4482216152605, 0.0254),
    (4.4482216152605, 0.3048),
    (4448.2216152605, 0.0254),
    (4448.2216152605, 0.3048),
    (1000.0, 0.001),
    (1000.0, 1.0),
    (9.80665, 0.001),
    (9.80665, 1.0),
    (1.0, 0.001),
    (1.0, 1.0),
    (9806.65, 0.001),
    (9806.65, 1.0),
    (1000.0, 0.01),
    (9.80665, 0.01),
    (1.0, 0.01),
    (9806.65, 0.01),
]


def quantity_model(unit, rho=7850.0):
    force, length = SCALES[int(unit) - 1]
    area = 0.02 / length**2
    density = rho * length**4 / force
    tables = {}
    for kind, field in [("Frame", "AnalSect"), ("Cable", "CableSect")]:
        tables["Connectivity - " + kind] = ([kind, "Length"], ["1", str(10 / length)])
        tables[kind + " Section Assignments"] = (
            [kind, field, "MatProp"],
            ["1", "S1", "Default"],
        )

    def table(key, *args):
        fields, values = tables[key]
        return 1, fields, 1, values, 0

    return SimpleNamespace(
        GetPresentUnits=Mock(return_value=int(unit)),
        SetPresentUnits=Mock(return_value=0),
        PropFrame=SimpleNamespace(
            GetTypeOAPI=Mock(return_value=(8, 0)),
            GetRectangle=Mock(
                return_value=("", "Steel", 0.2 / length, 0.1 / length, 0, "", "", 0)
            ),
            GetSectProps=Mock(return_value=(area,) + (0.0,) * 11 + (0,)),
        ),
        PropMaterial=SimpleNamespace(
            GetTypeOAPI=Mock(return_value=(1, 0, 0)),
            GetWeightAndMass=Mock(return_value=(123.0, density, 0)),
        ),
        PropCable=SimpleNamespace(
            GetProp=Mock(return_value=("Steel", area, 0, "", "", 0))
        ),
        FrameObj=SimpleNamespace(GetNameList=lambda *a: (1, ["1"], 0)),
        CableObj=SimpleNamespace(GetNameList=lambda *a: (1, ["1"], 0)),
        DatabaseTables=SimpleNamespace(
            GetAvailableTables=lambda *a: (4, list(tables), list(tables), [1] * 4, 0),
            GetTableForDisplayArray=table,
        ),
    )


@pytest.mark.parametrize("unit", list(UnitSystem), ids=lambda unit: unit.name)
def test_read_only_mass_for_all_display_units(unit):
    model = quantity_model(unit)
    section = FrameSection.get_by_name(model, "S1")
    assert section.weight_per_meter == pytest.approx(157.0)
    assert section.area == pytest.approx(0.02 / SCALES[unit - 1][1] ** 2)
    model.PropFrame.GetSectProps.assert_called_once()
    assert Frame.calculate_weights_batch(model) == {"1": pytest.approx(1570.0)}
    assert SteelUsage.calculate(model).total == pytest.approx(1570.0)
    assert CableUsage.calculate(model).total == pytest.approx(1570.0)
    model.SetPresentUnits.assert_not_called()


@pytest.mark.parametrize("unit", list(UnitSystem), ids=lambda unit: unit.name)
def test_concrete_volume_and_mass_for_all_display_units(unit):
    from PySap2000.statistics import ConcreteUsage, FrameMass, MaterialUsage
    from PySap2000.structure_core import MaterialType

    model = quantity_model(unit, rho=2400)
    # A material's display name ("Steel" in this model) is not its type.
    model.PropMaterial.GetTypeOAPI.return_value = (2, 0, 0)
    assert SteelUsage.calculate(model).total == 0
    model.PropMaterial.GetWeightAndMass.assert_not_called()
    for cls in (ConcreteUsage, MaterialUsage):
        usage = cls.calculate(model)
        assert usage.volume_m3 == pytest.approx(0.2)
        assert usage.mass_kg == pytest.approx(480)
        assert usage.by_type[MaterialType.CONCRETE].volume_m3 == pytest.approx(0.2)
        assert usage.by_type[MaterialType.CONCRETE].mass_kg == pytest.approx(480)
    assert FrameMass.calculate(model).total == pytest.approx(480)
    assert Frame.calculate_weights_batch(model) == {"1": pytest.approx(480)}
    model.SetPresentUnits.assert_not_called()


@pytest.mark.parametrize("bad", [None, True, False, 17, 6.0])
def test_bad_unit_does_not_result_in_mass(bad):
    model = quantity_model(UnitSystem.KN_M_C)
    model.GetPresentUnits.return_value = bad
    with pytest.raises(COMError) as error:
        FrameSection.get_by_name(model, "S1")
    assert error.value.details["operation"] == "GetPresentUnits"
    model.SetPresentUnits.assert_not_called()


def test_zero_is_not_missing_and_truncated_area_is_not_retried():
    model = quantity_model(UnitSystem.KN_M_C, rho=0.0)
    assert FrameSection.get_by_name(model, "S1").weight_per_meter == 0.0
    model.PropFrame.GetSectProps.reset_mock()
    model.PropFrame.GetSectProps.return_value = (0.02, 0)
    with pytest.raises(COMError) as error:
        FrameSection.get_by_name(model, "S1")
    assert error.value.details["operation"] == "PropFrame.GetSectProps"
    model.PropFrame.GetSectProps.assert_called_once()
    model.SetPresentUnits.assert_not_called()


@pytest.mark.parametrize("density", [None, False, -1.0, float("nan"), float("inf")])
def test_invalid_density_is_not_a_zero_mass(density):
    model = quantity_model(UnitSystem.KN_MM_C)
    model.PropMaterial.GetWeightAndMass.return_value = (12.0, density, 0)
    for read in (
        lambda: FrameSection.get_by_name(model, "S1"),
        lambda: Frame.calculate_weights_batch(model),
    ):
        with pytest.raises(COMError) as error:
            read()
        assert error.value.details["operation"] == "PropMaterial.GetWeightAndMass"
        assert error.value.details["object"] == "Steel"
    model.SetPresentUnits.assert_not_called()


def test_section_designer_rejects_truncated_shape_arrays():
    model = quantity_model(UnitSystem.N_M_C)
    model.PropFrame.GetTypeOAPI.return_value = (13, 0)
    model.PropFrame.GetSDSection = Mock(
        return_value=("Steel", 2, ["only_one"], [1, 2], 0, 0, "", "", 0)
    )
    with pytest.raises(COMError) as error:
        FrameSection.get_basic(model, "SD")
    assert error.value.details["operation"] == "PropFrame.GetSDSection"


def test_cable_material_override_takes_precedence_over_section_default():
    model = quantity_model(UnitSystem.KN_M_C)
    table = model.DatabaseTables.GetTableForDisplayArray

    def override(key, *args):
        version, fields, count, values, code = table(key, *args)
        if key == "Cable Section Assignments":
            values = ["1", "S1", "Override"]
        return version, fields, count, values, code

    model.DatabaseTables.GetTableForDisplayArray = override
    assert CableUsage.calculate(model, group_by="material").by_material == {
        "Override": pytest.approx(1570.0)
    }
    model.PropMaterial.GetWeightAndMass.assert_called_once_with("Override")


def test_tapered_frame_is_not_a_uniform_prism_even_with_material_override():
    model = quantity_model(UnitSystem.N_M_C)
    model.PropFrame.GetTypeOAPI.return_value = (14, 0)
    table = model.DatabaseTables.GetTableForDisplayArray

    def override(key, *args):
        version, fields, count, values, code = table(key, *args)
        if key == "Frame Section Assignments":
            values = ["1", "S1", "Override"]
        return version, fields, count, values, code

    model.DatabaseTables.GetTableForDisplayArray = override
    frame = Frame(no="1", weight=42.0)
    with pytest.raises(COMError) as error:
        Frame.calculate_weights_batch(model, [frame])
    assert error.value.details["section"] == "S1"
    assert frame.weight == 42.0
    model.PropMaterial.GetWeightAndMass.assert_not_called()
    model.SetPresentUnits.assert_not_called()


def test_zero_mass_group_is_distinct_from_an_unselected_group():
    model = quantity_model(UnitSystem.N_M_C, rho=0.0)
    model.GroupDef = SimpleNamespace(
        GetNameList=lambda *a: (2, ["matched", "other"], 0),
        GetAssignments=lambda name, *a: (1, [2 if name == "matched" else 3], ["1"], 0),
    )
    assert SteelUsage.calculate(model, group_by="group").by_group == {"matched": 0.0}


def test_box_creation_and_read_use_requested_radius_not_flange_thickness():
    from PySap2000.section import FrameSectionType

    model = quantity_model(UnitSystem.N_M_C)
    prop = model.PropFrame
    prop.GetNameList = Mock(return_value=(0, [], 0))
    prop.SetTube_1 = Mock(return_value=0)
    section = FrameSection(
        name="BOX",
        material="Steel",
        property_type=FrameSectionType.BOX,
        height=0.4,
        width=0.3,
        web_thickness=0.01,
        flange_thickness=0.012,
        fillet_radius=0.024,
    )
    assert section._create(model) == 0
    assert prop.SetTube_1.call_args.args[6] == pytest.approx(0.024)
    prop.GetTypeOAPI.return_value = (6, 0)
    prop.GetTube_1 = Mock(return_value=("", *prop.SetTube_1.call_args.args[1:], 0))
    assert FrameSection.get_basic(model, "BOX").fillet_radius == pytest.approx(0.024)


@pytest.mark.parametrize("unit", list(UnitSystem), ids=lambda unit: unit.name)
def test_nonprismatic_member_with_overwrite_in_all_units(unit):
    from PySap2000.statistics import MaterialUsage

    model = quantity_model(unit)
    force, step = SCALES[int(unit) - 1]
    table = model.DatabaseTables.GetTableForDisplayArray

    def assignments(key, *args):
        version, fields, count, values, code = table(key, *args)
        if key == "Frame Section Assignments":
            values = ["1", "S1", "Other"]
        return version, fields, count, values, code

    model.DatabaseTables.GetTableForDisplayArray = assignments
    model.PropFrame.GetTypeOAPI.side_effect = lambda n: (14 if n == "S1" else 8, 0)
    model.PropFrame.GetNonPrismatic = Mock(
        return_value=(
            2,
            ["A", "B"],
            ["B", "C"],
            [4 / step, 1.0],
            [2, 1],
            [2, 3],
            [1, 2],
            0,
            "",
            "",
            0,
        )
    )
    model.PropFrame.GetSectProps.side_effect = lambda n: (
        {"A": 0.04, "B": 0.03, "C": 0.01}[n] / step**2,
        *([0.0] * 11),
        0,
    )
    model.FrameObj.GetSectionNonPrismatic = Mock(return_value=("S1", 0.0, 0.0, 0))
    model.FrameObj.GetEndLengthOffset = Mock(return_value=(False, 0.0, 0.0, 0.0, 0))
    model.PropMaterial.GetWeightAndMass.return_value = (0.0, 8000 * step**4 / force, 0)
    assert SteelUsage.calculate(model, group_by="material").by_material == {
        "Other": pytest.approx(2080.0)
    }
    model.PropMaterial.GetWeightAndMass.assert_called_once_with("Other")
    assert Frame.calculate_weights_batch(model)["1"] == pytest.approx(2080.0)
    assert MaterialUsage.calculate(model).volume_m3 == pytest.approx(0.26)
    model.PropFrame.GetRectangle.assert_not_called()
    model.SetPresentUnits.assert_not_called()


def test_partial_taper_offsets_rescaled_absolute_and_mixed_material():
    from PySap2000.global_parameters import UnitConversion
    from PySap2000.statistics import (
        FrameSegment,
        FrameSpan,
        effective_frame_material,
        frame_quantity,
    )

    scale = UnitConversion.from_units(UnitSystem.N_M_C)

    def mass(length, segments, span=None):
        return frame_quantity(
            "F", scale, length, 1000.0, segments=segments, span=span or FrameSpan()
        ).mass_kg

    taper = FrameSegment(0.01, 0.03, 1.0, True)
    fixed = FrameSegment(0.04, 0.04, 3.0, False)
    assert mass(2.0, [taper], FrameSpan(8.0, 0.25)) == pytest.approx(35.0)
    assert mass(5.0, [taper], FrameSpan(0.0, 0.0, 1.0, 2.0)) == pytest.approx(110.0)
    assert mass(4.0, [fixed, taper, fixed]) == pytest.approx(160.0)
    assert mass(
        9.0, [fixed, taper, FrameSegment(0.03, 0.03, 2.0, True)]
    ) == pytest.approx(280.0)
    assert effective_frame_material("Default", ["A", "B"]) is None
    assert effective_frame_material("Other", ["A", "B"]) == "Other"
    for args in [
        (2.0, [taper], FrameSpan(4.0, 0.75)),
        (4.0, [fixed]),
        (1.0, [FrameSegment(0.01, 0.02, 0.0, True)]),
    ]:
        with pytest.raises(COMError):
            mass(*args)
