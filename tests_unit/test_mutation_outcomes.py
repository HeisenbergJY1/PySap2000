from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from PySap2000 import Application, COMError, get_operation_contract
from PySap2000.structure_core import Frame, Material, Point, Link
from PySap2000.structure_core.material import WeightMassOption


@pytest.fixture
def app():
    a = Application.__new__(Application)
    m = Mock()
    m.GetNameList.return_value = (1, ["S"], 0)
    m.GetTypeOAPI.return_value = (1, 0, 0)
    m.GetMPIsotropic.return_value = (206., .3, .001, 79., 0)
    m.GetWeightAndMass.return_value = (77., 7850., 0)
    m.SetWeightAndMass.return_value = m.SetMPIsotropic.return_value = 0
    a._model = SimpleNamespace(PropMaterial=m, FrameObj=Mock(), PointObj=Mock(), LinkObj=Mock())
    with a:
        yield a


def test_only_changed_density_written(app):
    mat = Material.get_by_name(app.model, "S")
    mat.m = 8000.
    api = app.model.PropMaterial
    api.GetWeightAndMass.side_effect = [(77., 7850., 0), (78., 8000., 0)]
    assert app.update_object(mat) == 0
    api.SetWeightAndMass.assert_called_once_with("S", WeightMassOption.MASS, 8000.)
    api.SetMPIsotropic.assert_not_called()
    assert mat.w == 78.


def test_explicit_zero_update_and_skip(app):
    api = app.model.PropMaterial
    api.GetWeightAndMass.side_effect = [(77., 7850., 0), (0., 0., 0), (0., 0., 0)]
    mat = Material(name="S")
    result = app.update_object_result(mat, fields=["m"], verify=True)
    assert result.verified and result.status == "updated"
    assert app.update_object_result(mat, fields="m").status == "skipped"
    api.SetWeightAndMass.assert_called_once_with("S", WeightMassOption.MASS, 0.)


def test_invalid_fields_rejected_before_write(app):
    for fields in ([], ["w", "m"], ["x"]):
        with pytest.raises(ValueError):
            app.update_object(Material(name="S"), fields=fields)
    with pytest.raises(ValueError):
        app.update_object(Frame(no=1))
    app.model.PropMaterial.SetMPIsotropic.assert_not_called()
    app.model.PropMaterial.SetWeightAndMass.assert_not_called()


def test_readback_mismatch_not_success(app):
    mat = Material(name="S", m=12.)
    with pytest.raises(COMError) as err:
        mat.set_mass(app.model, 8000.)
    assert mat.m == 12.
    assert err.value.details["retryable"] is False
    assert err.value.details["verification_status"] == "mismatch"


def test_unknown_when_write_accepted_but_not_verified(app):
    with pytest.raises(COMError) as err:
        app.update_object_result(Material(name="S", m=8000.), fields="m")
    assert err.value.operation_result.status == "unknown"
    assert not err.value.operation_result.success
    assert err.value.details["operation_result"]["retryable"] is False


def test_partial_on_second_failure(app):
    api = app.model.PropMaterial
    api.GetMPIsotropic.side_effect = [(206., .3, .001, 79., 0), (210., .3, .001, 81., 0)]
    api.SetWeightAndMass.return_value = 7
    r = app.update_object_result(Material(name="S", e=210., m=8000.), fields=["e","m"])
    assert r.status == "partial" and r.return_code == 7
    assert r.completed_steps == ("SetMPIsotropic",)
    assert r.to_dict()["failed_step"] == "SetWeightAndMass"
    api.SetMPIsotropic.assert_called_once_with("S", 210., .3, .001)


def test_rename_delete_verify_and_skip(app):
    api = app.model.PointObj
    api.GetNameList.side_effect = [(1, ["A"], 0), (1, ["B"], 0), (1, ["B"], 0), (0, [], 0), (0, [], 0)]
    api.ChangeName.return_value = api.DeleteSpecialPoint.return_value = 0
    p = Point(no="A")
    r = app.rename_object_result(p, "B")
    assert r.status == "renamed" and r.actual_name == "B" and r.verified
    assert app.delete_object_result(p).status == "deleted"
    assert app.delete_object_result(p).status == "skipped"
    api.DeleteSpecialPoint.assert_called_once()
    assert not get_operation_contract(app.rename_object_result).read_only


def test_frame_verify_mismatch(app):
    app.model.FrameObj.SetSection.return_value = 0
    app.model.FrameObj.GetSection.return_value = ("OTHER", "", 0)
    app.model.PropFrame = Mock()
    app.model.PropFrame.GetNameList.return_value = (1, ["S"], 0)
    with pytest.raises(COMError) as err:
        app.update_object_result(Frame(no="F", section="S"))
    assert err.value.operation_result.status == "unknown"


def test_link_explicit_angle_zero(app):
    app.model.LinkObj.SetLocalAxes.return_value = 0
    app.model.LinkObj.GetLocalAxes.return_value = (0., False, 0)
    assert app.update_object_result(Link(no="L"), fields=["local_axis_angle"]).verified
    app.model.LinkObj.SetLocalAxes.assert_called_once()


def test_section_change_invalidates_old_properties(app):
    obj = Frame(no="F", section="NEW", weight=10.)
    obj._mark_loaded("section", "weight")
    app.model.FrameObj.SetSection.return_value = 0
    app.model.FrameObj.GetSection.return_value = ("NEW", "", 0)
    assert app.update_object_result(obj).status == "updated"
    assert obj.is_loaded("section") and not obj.is_loaded("weight")
    assert obj.weight is None


def test_multistep_readback_does_not_rerun_write():
    from PySap2000.com_helper import verify_write_readback
    with pytest.raises(COMError) as err:
        verify_write_readback(lambda: {"factor": 1.0}, operation="combo", object_name="C",
                              expected={"factor": 2.0})
    assert err.value.details["retryable"] is False


@pytest.mark.parametrize("old,requested", [(7.85e-12, 8e-12), (1e-13, 0.)])
def test_density_comparison_does_not_use_display_unit_absolute_floor(app, old, requested):
    # In kN-mm, 7850 and 8000 kg/m3 differ by only 1.5e-13.
    api = app.model.PropMaterial
    api.GetWeightAndMass.return_value = (0., old, 0)
    with pytest.raises(COMError) as err:
        app.update_object_result(Material(name="S", m=requested), fields="m")
    assert err.value.operation_result.status == "unknown"
    assert err.value.details["actual"] == {"m": old}
    api.SetWeightAndMass.assert_called_once()


def test_creation_rejects_ignored_density_after_successful_native_steps(app):
    api = app.model.PropMaterial
    api.SetMaterial.return_value = 0
    with pytest.raises(COMError) as err:
        app.create_object_result(Material(name="S", e=206., u=.3, a=.001, m=8000.))
    assert err.value.details["verification_status"] == "mismatch"
    assert err.value.creation_result.completed_steps[-1] == "PropMaterial.SetWeightAndMass"
    assert not err.value.details["retryable"]
    api.SetWeightAndMass.assert_called_once()


def test_unchanged_loaded_material_is_verified_skip_not_a_write(app):
    mat = Material.get_by_name(app.model, "S")
    result = app.update_object_result(mat)
    assert result.status == "skipped" and result.verified
    app.model.PropMaterial.SetMPIsotropic.assert_not_called()
    app.model.PropMaterial.SetWeightAndMass.assert_not_called()
    app.model.PropMaterial.GetWeightAndMass.return_value = (78., 8000., 0)
    with pytest.raises(ValueError, match="changed"):
        app.update_object_result(mat)
    app.model.PropMaterial.SetWeightAndMass.assert_not_called()


def test_auto_select_list_is_not_a_verified_fixed_section(app):
    app.model.FrameObj.SetSection.return_value = 0
    app.model.FrameObj.GetSection.return_value = ("S", "AUTO", 0)
    with pytest.raises(COMError) as err:
        app.update_object_result(Frame(no="F", section="S"))
    assert err.value.operation_result.status == "unknown"
