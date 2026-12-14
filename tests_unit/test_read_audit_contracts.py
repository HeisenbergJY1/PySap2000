"""Fault injection at the native boundary. Never opens a SAP2000 connection."""
from types import SimpleNamespace as Stub
from unittest.mock import Mock

import pytest

from PySap2000 import Application
from PySap2000.config import config
from PySap2000.edit.edit_general import extrude_area_to_solid_linear_normal
from PySap2000.exceptions import COMError
from PySap2000.frame.group import get_frame_groups, is_frame_in_group
from PySap2000.global_parameters.project_info import ProjectInfo


@pytest.fixture(params=[False, True], autouse=True)
def read_mode(request, monkeypatch):
    monkeypatch.setattr(config, "strict_mode", request.param)


@pytest.mark.parametrize("reply", [(2, [5, 5], ["A"], 0), (0, [], [], 7), (0, [5], ["A"], 0)])
def test_incomplete_selection_never_starts_edit(reply):
    write = Mock(return_value=(1, ["S1"], 0))
    model = Stub(SelectObj=Stub(GetSelected=Mock(return_value=reply)),
                 EditGeneral=Stub(ExtrudeAreaToSolidLinearNormal=write))
    with pytest.raises(COMError) as error:
        extrude_area_to_solid_linear_normal(model, 1, 2.0)
    assert error.value.details["operation"] == "SelectObj.GetSelected"
    write.assert_not_called()


def test_group_membership_unknown_is_not_false():
    api = Mock()
    model = Stub(FrameObj=api)
    api.GetGroupAssign.return_value = (0, [], 0)
    assert get_frame_groups(model, "F") == []
    assert is_frame_in_group(model, "F", "G") is False
    api.GetGroupAssign.return_value = (2, ["A"], 0)
    with pytest.raises(COMError):
        is_frame_in_group(model, "F", "G")
    api.GetGroupAssign.side_effect = OSError("COM disconnected")
    with pytest.raises(COMError) as error:
        is_frame_in_group(model, "F", "G")
    assert isinstance(error.value.__cause__, OSError)
    assert error.value.details["operation"] == "FrameObj.GetGroupAssign"
    assert error.value.details["object"] == "F"


@pytest.mark.parametrize("reply", [(2, ["A", "B"], ["a"], 0), (1, ["A"], ["a"], 7),
                                   (2, ["A", "A"], ["a", "b"], 0), (1, ["A"], [None], 0)])
def test_project_fields_are_not_partial(reply):
    model = Stub(GetProjectInfo=Mock(return_value=reply), GetUserComment=Mock(return_value=("", 0)))
    app = Stub(_ensure_connected=lambda: None, _model=model)
    for read in (lambda: Application.get_project_info(app), lambda: ProjectInfo.get_all(model),
                 lambda: ProjectInfo.get_item(model, "A")):
        with pytest.raises(COMError) as error:
            read()
        assert error.value.details["native_return_code"] == reply[-1]


def test_frame_and_named_modifiers_require_eight_finite_values():
    from PySap2000.frame.modifier import get_frame_modifiers_tuple
    from PySap2000.named_assigns.frame_modifier import NamedFrameModifier

    api = Mock()
    model = Stub(FrameObj=api, NamedAssign=Stub(ModifierFrame=api))
    named = NamedFrameModifier(name="M")
    api.GetModifiers.return_value = ([0.] * 8, 0)
    assert get_frame_modifiers_tuple(model, "F") == (0.,) * 8
    assert named._get(model) == 0 and named.weight == 0.
    for tail in ([], [False], [float("nan")], [1., 2.]):
        api.GetModifiers.return_value = ([1.] * 7 + tail, 0)
        with pytest.raises(COMError):
            get_frame_modifiers_tuple(model, "F")
        with pytest.raises(COMError):
            named._get(model)
        assert named.area == named.weight == 0.


def test_dof_and_mode_options_validate_every_slot():
    from PySap2000.analyze.analyze import get_active_dof
    from PySap2000.results.setup import get_option_mode_shape

    api = Mock()
    model = Stub(Analyze=api, Results=Stub(Setup=api))
    api.GetActiveDOF.return_value = ([False] * 6, 0)
    assert get_active_dof(model).ux is False
    for flags in (None, [], [True] * 5, [True] * 5 + [0]):
        api.GetActiveDOF.return_value = (flags, 0)
        with pytest.raises(COMError):
            get_active_dof(model)
    api.GetOptionModeShape.return_value = (1, 2, True, 0)
    assert get_option_mode_shape(model) == (1, 2)
    for reply in ((1, 2, 0), (1, 2, 1, 0), (1, True, False, 0)):
        api.GetOptionModeShape.return_value = reply
        with pytest.raises(COMError):
            get_option_mode_shape(model)


def test_design_verification_cannot_invent_all_passed():
    from PySap2000.design.steel import verify_steel_passed

    model = Stub(DesignSteel=Mock())
    verify = model.DesignSteel.VerifyPassed
    verify.return_value = (0, 0, 0, [], 0)
    assert verify_steel_passed(model).all_passed
    verify.return_value = (2, 1, 1, ["F", "G"], 0)
    assert not verify_steel_passed(model).all_passed
    for reply in ((0, 0, 0, [], 7), (0, 1, 0, [], 0), (1, 0, 1, [], 0)):
        verify.return_value = reply
        with pytest.raises(COMError) as error:
            verify_steel_passed(model)
        assert error.value.details["native_return_code"] == reply[-1]
        assert error.value.details["operation"] == "DesignSteel.VerifyPassed"


def test_periodic_and_spectrum_native_field_order():
    from PySap2000.loading.functions.time_history import get_func_th_user_periodic
    from PySap2000.loading.functions.response_spectrum import get_func_rs_chinese_2010

    model = Stub(Func=Mock())
    periodic = model.Func.FuncTH.GetUserPeriodic
    periodic.return_value = (4, 2, [0., 1.], [1., 0.], 0)
    assert get_func_th_user_periodic(model, "TH") == ([0., 1.], [1., 0.], 4)
    periodic.return_value = (4, 2, [0., 1.], [1.], 0)
    with pytest.raises(COMError):
        get_func_th_user_periodic(model, "TH")
    model.Func.FuncRS.GetChinese2010.return_value = (0.08, 2, 0.35, 1., 0.05, 0)
    assert get_func_rs_chinese_2010(model, "RS").characteristic_period == 0.35


def test_section_coordinate_system_and_unsupported_link():
    from PySap2000.exceptions import SectionError
    from PySap2000.section.area_section import AreaSection
    from PySap2000.section.link_section import LinkSection

    model = Stub(PropArea=Mock(), PropLink=Mock())
    model.PropArea.GetTypeOAPI.return_value = (3, 0)
    model.PropArea.GetAsolid.return_value = ("MAT", 0., 90., True, "Local", 42, "notes", "id", 0)
    area = AreaSection.get_by_name(model, "S")
    assert (area.coordinate_system, area.color, area.notes, area.guid) == ("Local", 42, "notes", "id")
    model.PropLink.GetTypeOAPI.return_value = (5, 0)
    with pytest.raises(SectionError):
        LinkSection.get_by_name(model, "L")


def test_truncated_table_and_selection_failure_prevent_writes():
    from PySap2000.database_tables import DatabaseTables

    api = Mock()
    model = Stub(DatabaseTables=api)
    api.GetTableForEditingArray.return_value = (2, ["K", "V"], 1, ["A"], 0)
    with pytest.raises(COMError):
        DatabaseTables.get_table_for_editing(model, "Table")
    api.GetSectionCutsSelectedForDisplay.return_value = (0, (None,), 0)
    assert DatabaseTables.get_section_cuts_selected(model) == ([], 0)
    for reply in ((0, (None,), 1), (0, ("A",), 0), (1, (None,), 0), (2, ("A",), 0)):
        api.GetSectionCutsSelectedForDisplay.return_value = reply
        with pytest.raises(COMError):
            DatabaseTables.set_section_cuts_selected(model, ["B"])
    api.SetSectionCutsSelectedForDisplay.assert_not_called()


def test_area_load_zero_and_missing_field_are_distinct():
    from PySap2000.structure_core import Area

    area = Area(no="S")
    model = Stub(AreaObj=Mock())
    load = model.AreaObj.GetLoadUniform
    load.return_value = (1, ["S"], ["DEAD"], ["Global"], [6], [0.], 0)
    assert area.get_load_uniform(model)[0].value == 0.
    load.return_value = (1, ["S"], ["DEAD"], ["Global"], [6], [], 0)
    with pytest.raises(COMError):
        area.get_load_uniform(model)


def test_edit_names_and_uncertain_writes_are_never_guessed():
    from PySap2000.edit import divide_frame_by_ratio, join_frame, merge_area

    model = Stub(EditFrame=Mock(), FrameObj=Mock(), AreaObj=Mock(), EditArea=Mock())
    model.EditFrame.DivideByRatio.return_value = (["X"], 0)
    with pytest.raises(COMError) as error:
        divide_frame_by_ratio(model, "F", 2)
    assert error.value.details["write_completed"] is True and not error.value.details["retryable"]
    model.FrameObj.GetNameList.side_effect = [(2, ["X", "Y"], 0), (2, ["X", "Y"], 0)]
    model.EditFrame.Join.return_value = 0
    with pytest.raises(COMError) as error:
        join_frame(model, "X", "Y")
    assert error.value.details["side_effects_possible"]
    model.EditFrame.Join.assert_called_once()
    model.AreaObj.GetNameList.side_effect = [(3, ["S", "T", "U"], 0), (2, ["U", "V"], 0)]
    model.EditArea.Merge.return_value = (2, ["S", "T"], 0)
    assert merge_area(model, ["S", "T"]) == "V"
    model.AreaObj.GetNameList.side_effect = [(2, ["S", "T"], 0)]
    model.EditArea.Merge.return_value = (2, ["S", "T"], 1)
    with pytest.raises(COMError) as error:
        merge_area(model, ["S", "T"])
    assert error.value.details["native_return_code"] == 1


def test_inactive_area_axes_keep_native_placeholder():
    from PySap2000.area.enums import PlaneRefVectorOption
    from PySap2000.area.local_axes import get_area_local_axes_advanced

    model = Stub(AreaObj=Mock())
    axes = model.AreaObj.GetLocalAxesAdvanced
    fields = (0, 0, "", (0, 0), (None, None), (0., 0., 0.), 0)
    axes.return_value = (False, *fields)
    data = get_area_local_axes_advanced(model, "S")
    assert data.pl_vect_opt is PlaneRefVectorOption.INACTIVE and not data.active
    axes.return_value = (True, *fields)
    with pytest.raises(COMError):
        get_area_local_axes_advanced(model, "S")


def test_sd_shape_centers_and_width_are_independent_of_color_and_rotation():
    from PySap2000.geometry import ModelExtractor

    api = Mock()
    api.GetSolidRect.return_value = ("MAT", "Default", 123, 2., 3., 1., .4, 0., False, "", 0)
    api.GetSolidCircle.return_value = ("MAT", "Default", 123, 5., 6., 1., False, 0, 0., 0., "", "", 0)
    extractor = ModelExtractor(object(), unit_scale=1)
    assert extractor._get_sd_shape_points(api, "SD", "R", 101)["points"][0] == pytest.approx((1.8, 2.5))
    assert extractor._get_sd_shape_points(api, "SD", "C", 102)["points"][0] == pytest.approx((5.5, 6.))
    api.GetPolygon.return_value = ("MAT", "", 3, [0., 1., 0.], [0., 0., 1.], [0., 0.], 0, False, "", 0)
    if config.strict_mode:
        with pytest.raises(COMError):
            extractor._get_sd_shape_points(api, "SD", "P", 201)
    else:
        assert extractor._get_sd_shape_points(api, "SD", "P", 201) is None


def test_channel_mirror_is_separate_from_fillet_radius():
    from PySap2000.geometry import ModelExtractor

    api = Mock()
    api.GetTypeOAPI.return_value = (2, 0)
    api.GetChannel_2.return_value = ("", "Steel", .8, .3, .02, .01, .05, False, 42, "", "", 0)
    extractor = ModelExtractor(Stub(PropFrame=api), unit_scale=1)
    kind, shape, material = extractor._read_section_info("C")
    assert kind == "Channel" and material == "Steel" and shape["mirror"] is False
    api.GetSectProps.assert_not_called()


def test_material_library_failure_keeps_edit_context():
    from PySap2000.structure_core.material import Material, MaterialType

    model = Stub(PropMaterial=Mock())
    add = model.PropMaterial.AddMaterial
    add.return_value = ("assigned", 0)
    assert Material.add_from_library(model, MaterialType.STEEL, "R", "S", "G", "M") == "assigned"
    add.side_effect = OSError("disconnected")
    with pytest.raises(COMError) as error:
        Material.add_from_library(model, MaterialType.STEEL, "R", "S", "G", "M")
    assert error.value.details["operation"] == "PropMaterial.AddMaterial"
    assert not error.value.details["retryable"] and error.value.details["side_effects_possible"]
    assert isinstance(error.value.__cause__, OSError)
