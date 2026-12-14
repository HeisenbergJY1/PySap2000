"""Mixed frame materials with overrides, shared sections and overlapping SAP groups."""

from types import SimpleNamespace
from unittest.mock import Mock, call

import pytest

from PySap2000 import COMError, config, get_operation_contract
from PySap2000.global_parameters import UnitSystem
from PySap2000.statistics import ConcreteUsage, FrameMass, MaterialUsage, SteelUsage, get_cable_usage, get_steel_usage
from PySap2000.structure_core import Frame, MaterialType


@pytest.fixture
def model():
    # Several members share a section. The first member overrides its base material.
    members = [
        ("F1", "2", "C"),
        ("F2", "3", "Default"),
        ("F3", "5", "C"),
        ("F4", "7", "Cold"),
        ("F5", "1", "Zero"),
    ]
    materials = {
        "C": (MaterialType.CONCRETE, 2400),
        "Base": (MaterialType.STEEL, 7850),
        "Cold": (MaterialType.COLD_FORMED, 7850),
        "Zero": (MaterialType.NO_DESIGN, 0),
    }
    tables = {
        "Connectivity - Frame": (["Frame", "Length"], [(name, length) for name, length, _ in members]),
        "Frame Section Assignments": (
            ["Frame", "AnalSect", "MatProp"],
            [(name, "R", override) for name, _, override in members],
        ),
    }
    groups = {
        "Mixed": (4, [2, 2, 2, 3], ["F1", "F2", "F5", "F1"], 0),
        "Concrete": (2, [2, 2], ["F1", "F3"], 0),
        "Other": (1, [2], ["F5"], 0),
    }

    def read_table(key, *args):
        fields, rows = tables[key]
        return 1, fields, len(rows), [value for row in rows for value in row], 0

    return SimpleNamespace(
        GetPresentUnits=Mock(return_value=int(UnitSystem.N_M_C)),
        SetPresentUnits=Mock(return_value=0),
        FrameObj=SimpleNamespace(GetNameList=Mock(return_value=(5, [m[0] for m in members], 0))),
        DatabaseTables=SimpleNamespace(
            GetAvailableTables=Mock(return_value=(2, list(tables), list(tables), [1, 1], 0)),
            GetTableForDisplayArray=Mock(side_effect=read_table),
        ),
        PropFrame=SimpleNamespace(
            GetTypeOAPI=Mock(return_value=(8, 0)),
            GetSectProps=Mock(return_value=(0.1,) + (0.0,) * 11 + (0,)),
            GetRectangle=Mock(return_value=("", "Base", 0.5, 0.2, 0, "", "", 0)),
        ),
        PropMaterial=SimpleNamespace(
            GetTypeOAPI=Mock(side_effect=lambda name: (int(materials[name][0]), 0, 0)),
            GetWeightAndMass=Mock(side_effect=lambda name: (0.0, materials[name][1], 0)),
        ),
        GroupDef=SimpleNamespace(
            GetNameList=Mock(return_value=(3, list(groups), 0)),
            GetAssignments=Mock(side_effect=lambda group, *args: groups[group]),
        ),
    )


def test_only_steel_is_steel_even_if_another_material_has_the_same_density(model):
    assert get_steel_usage(model, frame_names="F2") == pytest.approx(2355)
    model.PropMaterial.GetWeightAndMass.reset_mock()
    assert get_steel_usage(model, group_by="material") == {"Base": pytest.approx(2355)}
    model.PropMaterial.GetWeightAndMass.assert_called_once_with("Base")
    assert SteelUsage.calculate(model, group_by="section").by_section == {"R": pytest.approx(2355)}
    assert get_steel_usage(model, frame_names=["F1", "F4"]) == 0
    assert get_steel_usage(model, group_by="group") == {"Mixed": pytest.approx(2355)}
    model.SetPresentUnits.assert_not_called()


def test_all_frame_masses_do_not_require_a_material_type_lookup(model):
    report = FrameMass.calculate(model, group_by="material")
    assert report.total == pytest.approx(9530)
    assert report.by_material == pytest.approx({"Base": 2355, "C": 1680, "Cold": 5495, "Zero": 0})
    frames = [Frame(no=name) for name in ["F1", "F2", "F3", "F4", "F5"]]
    expected = {"F1": 480, "F2": 2355, "F3": 1200, "F4": 5495, "F5": 0}
    assert Frame.calculate_weights_batch(model, frames) == pytest.approx(expected)
    assert {frame.no: frame.weight for frame in frames} == pytest.approx(expected)
    model.PropMaterial.GetTypeOAPI.assert_not_called()
    model.SetPresentUnits.assert_not_called()


def test_material_totals_and_per_call_caches(model):
    report = MaterialUsage.calculate(model, group_by="material")
    assert report.volume_m3 == pytest.approx(1.8)
    assert report.mass_kg == pytest.approx(9530)
    assert {k: v.mass_kg for k, v in report.by_type.items()} == pytest.approx({
        MaterialType.STEEL: 2355, MaterialType.CONCRETE: 1680,
        MaterialType.COLD_FORMED: 5495, MaterialType.NO_DESIGN: 0,
    })
    assert report.by_type[MaterialType.NO_DESIGN].volume_m3 == pytest.approx(0.1)
    assert report.by_material["C"].volume_m3 == pytest.approx(0.7)
    assert report.by_material["C"].mass_kg == pytest.approx(1680)
    assert not report.by_group and not report.by_section
    model.GetPresentUnits.assert_called_once()
    model.PropFrame.GetTypeOAPI.assert_called_once_with("R")
    model.PropFrame.GetRectangle.assert_called_once_with("R")
    model.PropFrame.GetSectProps.assert_called_once_with("R")
    for getter in (model.PropMaterial.GetWeightAndMass, model.PropMaterial.GetTypeOAPI):
        assert getter.call_args_list == [call("C"), call("Base"), call("Cold"), call("Zero")]
    assert model.DatabaseTables.GetTableForDisplayArray.call_count == 2
    model.PropMaterial.GetTypeOAPI.side_effect = lambda name: (1, 0, 0)
    changed = MaterialUsage.calculate(model)
    assert set(changed.by_type) == {MaterialType.STEEL}
    assert changed.by_type[MaterialType.STEEL].mass_kg == pytest.approx(9530)
    model.SetPresentUnits.assert_not_called()


def test_concrete_uses_only_override_and_counts_each_matching_frame_once(model):
    report = ConcreteUsage.calculate(model, group_by="section", frame_names=["F3", "F3", "F1", "F4"])
    assert report.mass_kg == pytest.approx(1680)
    assert report.volume_m3 == pytest.approx(0.7)
    assert report.by_section["R"].mass_kg == pytest.approx(1680)
    assert report.by_section["R"].volume_m3 == pytest.approx(0.7)
    assert set(report.by_type) == {MaterialType.CONCRETE}
    model.PropFrame.GetRectangle.assert_not_called()
    model.PropMaterial.GetWeightAndMass.assert_called_once_with("C")
    empty = ConcreteUsage.calculate(model, frame_names="F2", group_by="material")
    assert empty.volume_m3 == empty.mass_kg == 0
    assert empty.by_type == empty.by_material == {}


def test_group_overlap_does_not_change_totals_or_mix_object_types(model):
    report = MaterialUsage.calculate(model, group_by="group")
    assert report.mass_kg == pytest.approx(9530)
    assert report.by_group["Mixed"].mass_kg == pytest.approx(2835)
    assert report.by_group["Mixed"].volume_m3 == pytest.approx(0.6)
    assert report.by_group["Other"].mass_kg == 0
    assert report.by_group["Other"].volume_m3 == pytest.approx(0.1)
    report = ConcreteUsage.calculate(model, group_by="group")
    assert report.volume_m3 == pytest.approx(0.7)
    assert {k: v.volume_m3 for k, v in report.by_group.items()} == pytest.approx({
        "Mixed": 0.2, "Concrete": 0.7,
    })


@pytest.mark.parametrize("cls", [SteelUsage, MaterialUsage, ConcreteUsage])
@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("reply", [(1, 0, 8), (1, 0), (True, 0, 0), (1, False, 0), (99, 0, 0), (1, 99, 0)])
def test_invalid_material_type_read_is_never_interpreted_as_exclusion(model, monkeypatch, cls, strict, reply):
    monkeypatch.setattr(config, "strict_mode", strict)
    model.PropMaterial.GetTypeOAPI.side_effect = lambda name: reply
    with pytest.raises(COMError) as error:
        cls.calculate(model)
    assert error.value.details["operation"] == "PropMaterial.GetTypeOAPI"
    assert error.value.details["native_return_code"] == reply[-1]
    assert error.value.details["object"] == "C"
    model.PropMaterial.GetWeightAndMass.assert_not_called()
    model.SetPresentUnits.assert_not_called()


@pytest.mark.parametrize("cls", [FrameMass, MaterialUsage, ConcreteUsage, SteelUsage])
def test_duplicate_group_member_cannot_inflate_quantities(model, cls):
    model.GroupDef.GetAssignments.side_effect = lambda *args: (2, [2, 2], ["F2", "F2"], 0)
    with pytest.raises(COMError) as error:
        cls.calculate(model, group_by="group")
    assert error.value.details["operation"] == "GroupDef.GetAssignments"
    assert error.value.details["object"] == "Mixed"


@pytest.mark.parametrize("cls", [FrameMass, MaterialUsage, ConcreteUsage, SteelUsage])
def test_read_contract_and_empty_filter(cls):
    contract = get_operation_contract(cls.calculate)
    assert contract.read_only and "mass_kg" in contract.calculations
    if cls in (ConcreteUsage, MaterialUsage):
        assert "volume_m3" in contract.calculations
    assert cls.calculate(None, frame_names=[]) == cls()
    with pytest.raises(ValueError, match="group_by"):
        cls.calculate(None, group_by="invalid")


@pytest.mark.parametrize("getter", [get_steel_usage, get_cable_usage])
def test_convenience_contracts(getter):
    contract = get_operation_contract(getter)
    assert contract.read_only and contract.calculations == ("mass_kg",)
