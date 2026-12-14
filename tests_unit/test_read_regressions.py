"""Regression samples for native reads whose outputs include arrays."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySap2000 import config
from PySap2000.area.property import get_area_property_type
from PySap2000.point.local_axes import get_point_local_axes_advanced
from PySap2000.exceptions import COMError

AXES = (True, 3, "Global", [1, 2], ["A", "B"], [1., 0., 0.],
        12, 3, "Global", [2, 3], ["A", "C"], [0., 1., 0.], 0)


def test_area_type_comes_from_property_definition():
    model = SimpleNamespace(AreaObj=Mock(), PropArea=Mock())
    model.AreaObj.GetProperty.return_value = ("SHELL", 0)
    model.PropArea.GetTypeOAPI.return_value = (1, 0)
    assert get_area_property_type(model, "A1") == 1
    model.PropArea.GetTypeOAPI.assert_called_once_with("SHELL")


def test_unassigned_area_has_no_property_type(monkeypatch):
    monkeypatch.setattr(config, "strict_mode", False)
    model = SimpleNamespace(AreaObj=Mock(), PropArea=Mock())
    model.AreaObj.GetProperty.return_value = ("", 0)
    assert get_area_property_type(model, "A1") == 0
    model.PropArea.GetTypeOAPI.assert_not_called()


@pytest.mark.parametrize("response", [("SHELL", 8), (), (0,)])
def test_failed_area_assignment_is_never_reported_as_no_property(response, monkeypatch):
    monkeypatch.setattr(config, "strict_mode", False)
    model = SimpleNamespace(AreaObj=Mock(), PropArea=Mock())
    model.AreaObj.GetProperty.return_value = response
    with pytest.raises(COMError):
        get_area_property_type(model, "A1")
    model.PropArea.GetTypeOAPI.assert_not_called()


def test_advanced_axes_preserves_native_array_fields():
    model = SimpleNamespace(PointObj=Mock())
    model.PointObj.GetLocalAxesAdvanced.return_value = AXES
    value = get_point_local_axes_advanced(model, "P1")
    assert value == dict(active=True, axvec_opt=3, axcsys="Global", axdir=(1, 2),
        axpt=("A", "B"), axvec=(1., 0., 0.), plane2=12, plvec_opt=3,
        plcsys="Global", pldir=(2, 3), plpt=("A", "C"), plvec=(0., 1., 0.))


@pytest.mark.parametrize("response", [(), (0,), AXES[:-2] + (0,), AXES[:-1] + (7,),
    AXES[:3] + ([],) + AXES[4:]])
@pytest.mark.parametrize("strict", [False, True])
def test_advanced_axes_invalid_and_failed_returns(response, strict, monkeypatch):
    monkeypatch.setattr(config, "strict_mode", strict)
    model = SimpleNamespace(PointObj=Mock())
    model.PointObj.GetLocalAxesAdvanced.return_value = response
    with pytest.raises(COMError):
        get_point_local_axes_advanced(model, "P1")


def test_recorded_sap2000_26_axes_arrays():
    import json
    from pathlib import Path
    sample = json.loads((Path(__file__).parent / "fixtures/sap2000_26_p0_responses.json").read_text())
    model = SimpleNamespace(PointObj=Mock())
    raw = sample["point_advanced_axes"]
    model.PointObj.GetLocalAxesAdvanced.return_value = raw
    value = get_point_local_axes_advanced(model, "A")
    assert value["axpt"] == tuple(raw[4])
    assert value["plvec"] == tuple(raw[11])


def test_functional_area_spring_native_arrays():
    from PySap2000.area.spring import get_area_spring
    api=Mock()
    api.GetSpring.return_value=(1,[1],[100.],[1],[""],[-1],[3],[3],[True],
                                [1.],[2.],[3.],["Global"],[15.],0)
    values=get_area_spring(SimpleNamespace(AreaObj=api),"A")
    assert values[0].vector==(1.,2.,3.)
    assert values[0].angle==15.


@pytest.mark.parametrize("strict",[False,True])
def test_plain_count_and_boolean_are_not_status_codes(strict,monkeypatch):
    from PySap2000.constraints.constraints import get_constraint_count
    from PySap2000.design.steel import get_steel_results_available
    monkeypatch.setattr(config,"strict_mode",strict)
    model=SimpleNamespace(ConstraintDef=Mock(),DesignSteel=Mock())
    model.ConstraintDef.Count.return_value=3
    model.DesignSteel.GetResultsAvailable.return_value=True
    assert get_constraint_count(model)==3
    assert get_steel_results_available(model) is True


def test_recorded_area_spring_arrays():
    import json
    from pathlib import Path
    from PySap2000.area.spring import get_area_spring
    sample=json.loads((Path(__file__).parent/"fixtures/sap2000_26_p0_responses.json").read_text())
    api=Mock();api.GetSpring.return_value=sample["area_springs"]
    springs=get_area_spring(SimpleNamespace(AreaObj=api),"SLAB")
    assert springs[0].stiffness==100.
    assert springs[0].angle==sample["area_springs"][13][0]
