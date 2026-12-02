"""Public write failures and multi-step diagnostics."""
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
from PySap2000 import config
from PySap2000.exceptions import COMError
from PySap2000.area.mass import set_area_mass
from PySap2000.area.local_axes import set_area_local_axes_advanced
from PySap2000.structure_core import Link, Material


@pytest.mark.parametrize("strict", [False, True])
@pytest.mark.parametrize("code", [0, 7])
def test_status_write_contract(strict, code, monkeypatch):
    monkeypatch.setattr(config, "strict_mode", strict)
    model = SimpleNamespace(AreaObj=Mock())
    model.AreaObj.SetMass.return_value = code
    if strict and code:
        with pytest.raises(COMError): set_area_mass(model, "A", 2.)
    else:
        assert set_area_mass(model, "A", 2.) == code


@pytest.mark.parametrize("strict", [False, True])
def test_native_write_exception_not_swallowed(strict, monkeypatch):
    monkeypatch.setattr(config, "strict_mode", strict)
    error = RuntimeError("native COM failure")
    model = SimpleNamespace(AreaObj=Mock())
    model.AreaObj.SetMass.side_effect = error
    with pytest.raises(RuntimeError) as raised: set_area_mass(model, "A", 2.)
    assert raised.value is error


@pytest.mark.parametrize("strict", [False, True])
def test_link_update_stops_at_first_failure(strict, monkeypatch):
    monkeypatch.setattr(config, "strict_mode", strict)
    model = SimpleNamespace(LinkObj=Mock())
    model.LinkObj.SetProperty.return_value = 0
    model.LinkObj.SetPropertyFD.return_value = 9
    monkeypatch.setattr(Link, "get_property_name_list", staticmethod(lambda m: ["LIN"]))
    obj = Link(no="L", property_name="LIN", fd_property_name="FD", local_axis_angle=12.)
    if strict:
        with pytest.raises(COMError) as raised: obj._update(model)
        assert raised.value.details["failed_step"] == "SetPropertyFD"
        assert raised.value.details["completed_steps"] == ["SetProperty"]
    else:
        assert obj._update(model) == 9
    model.LinkObj.SetLocalAxes.assert_not_called()


def test_material_native_exception_marks_completed_steps(monkeypatch):
    monkeypatch.setattr(config, "strict_mode", False)
    model = SimpleNamespace(PropMaterial=Mock())
    model.PropMaterial.SetMaterial.return_value = 0
    error = RuntimeError("disconnected")
    model.PropMaterial.SetMPIsotropic.side_effect = error
    with pytest.raises(COMError) as raised:
        Material(name="M", e=200.,u=.3,a=1e-5,w=77.)._create(model)
    assert raised.value.__cause__ is error
    assert raised.value.details["completed_steps"] == ["SetMaterial"]
    model.PropMaterial.SetWeightAndMass.assert_not_called()


@pytest.mark.parametrize("strict", [False, True])
def test_output_bearing_write_preserves_shape_and_checks_status(strict, monkeypatch):
    from PySap2000.point.local_axes import set_point_local_axes_advanced
    monkeypatch.setattr(config, "strict_mode", strict)
    raw = ([1,2], ["A","B"], [1.,0.,0.], [1,2], ["A","C"], [0.,1.,0.], 4)
    model = SimpleNamespace(PointObj=Mock())
    model.PointObj.SetLocalAxesAdvanced.return_value = raw
    if strict:
        with pytest.raises(COMError): set_point_local_axes_advanced(model,"P",True,3,"Global",(1,2),("A","B"),(1.,0.,0.),12,3,"Global",(1,2),("A","C"),(0.,1.,0.))
    else:
        assert set_point_local_axes_advanced(model,"P",True,3,"Global",(1,2),("A","B"),(1.,0.,0.),12,3,"Global",(1,2),("A","C"),(0.,1.,0.)) is raw


def test_project_info_save_stops_and_reports_completed_fields(monkeypatch):
    from PySap2000.global_parameters.project_info import ProjectInfo
    monkeypatch.setattr(config,"strict_mode",False)
    api=Mock();api.SetProjectInfo.side_effect=[0,9,0]
    info=ProjectInfo(company_name="C",client_name="X",project_name="P")
    assert info.save(api)==9
    assert api.SetProjectInfo.call_count==2


def test_root_model_setter_honors_strict_mode(monkeypatch):
    from PySap2000.global_parameters.project_info import ProjectInfo
    monkeypatch.setattr(config,"strict_mode",True)
    model=Mock();model.SetProjectInfo.return_value=8
    with pytest.raises(COMError): ProjectInfo.set_item(model,"Company Name","C")


@pytest.mark.parametrize("module_name,method,interface", [
    ("PySap2000.area.selection","select_areas","AreaObj"),
    ("PySap2000.frame.selection","select_frames","FrameObj"),
    ("PySap2000.link.selection","select_links","LinkObj"),
])
def test_selection_sequence_stops_at_first_failure(module_name,method,interface,monkeypatch):
    import importlib
    monkeypatch.setattr(config,"strict_mode",False)
    api=Mock();api.SetSelected.side_effect=[0,7,0]
    model=SimpleNamespace(**{interface:api})
    assert getattr(importlib.import_module(module_name),method)(model,["A","B","C"])==7
    assert api.SetSelected.call_count==2


def test_result_selection_failure_has_completed_steps(monkeypatch):
    from PySap2000.results.setup import select_cases_for_output
    monkeypatch.setattr(config,"strict_mode",True)
    api=Mock();api.DeselectAllCasesAndCombosForOutput.return_value=0
    api.SetCaseSelectedForOutput.side_effect=[0,8]
    model=SimpleNamespace(Results=SimpleNamespace(Setup=api))
    with pytest.raises(COMError) as raised: select_cases_for_output(model,["A","B"])
    assert raised.value.details["completed_steps"]==["DeselectAllCasesAndCombosForOutput","A"]


def test_design_preferences_stop_at_failed_setting(monkeypatch):
    from PySap2000.design.chinese_2018 import set_chinese_2018_preferences
    monkeypatch.setattr(config,"strict_mode",False)
    api=Mock();api.SetPreference.side_effect=[0,7,0]
    model=SimpleNamespace(DesignSteel=SimpleNamespace(Chinese_2018=api))
    result=set_chinese_2018_preferences(model,gamma0=1.1,dc_ratio_limit=.8,seismic_design_grade=2)
    assert result=={"gamma0":0,"dc_ratio_limit":7}
    assert api.SetPreference.call_count==2
