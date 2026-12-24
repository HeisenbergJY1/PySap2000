"""Output restoration, partial failures and generated analysis point identity."""

from types import SimpleNamespace as NS

import pytest

from PySap2000 import results as sdk
from PySap2000.exceptions import COMError, ResultError


class Setup:
    def __init__(self):
        self.values = {
            "NLStatic": (1,),
            "ModalHist": (1,),
            "DirectHist": (3,),
            "MultiStepStatic": (1,),
            "ModeShape": (2, 4, False),
            "BucklingMode": (1, 1, True),
        }
        self.writes = []
        self.cuts = {"A": False, "B": True}

    def __getattr__(self, key):
        if key.startswith("GetOption"):
            return lambda *a: (*self.values[key[9:]], 0)
        if key.startswith("SetOption"):

            def write(*values):
                self.writes.append(key)
                self.values[key[9:]] = values
                return 0

            return write
        raise AttributeError(key)

    def GetSectionCutSelectedForOutput(self, n, _):
        return self.cuts[n], 0

    def SetSectionCutSelectedForOutput(self, n, flag):
        self.cuts[n] = flag
        return 0


@pytest.fixture
def model():
    return NS(Results=NS(Setup=Setup()))


def test_all_modes_preserve_legacy_results(model):
    t = model.Results.Setup
    before = t.values.copy()
    assert sdk.get_option_mode_shape(model) == (2, 4)
    assert sdk.get_option_buckling_mode(model) == 1
    assert sdk.get_mode_shape_range(model) == sdk.ModeRange(2, 4, False)
    assert sdk.get_buckling_mode_range(model) == sdk.ModeRange(1, 1, True)
    with sdk.result_options_scope(
        model,
        mode_shape=sdk.ModeRange(2, 4, True),
        buckling_mode=sdk.ModeRange(1, 2, False),
        direct_history=2,
        modal_history=3,
        nl_static=2,
        multi_step_static=3,
        section_cuts=["A", "B"],
    ):
        assert t.cuts == {"A": True, "B": True}
        assert t.values == {
            "NLStatic": (2,),
            "ModalHist": (3,),
            "DirectHist": (2,),
            "MultiStepStatic": (3,),
            "ModeShape": (2, 4, True),
            "BucklingMode": (1, 2, False),
        }
        with sdk.result_options_scope(model, modal_history=1):
            assert sdk.get_option_modal_hist(model) == 1
        assert sdk.get_option_modal_hist(model) == 3
    assert before == t.values and t.cuts == {"A": False, "B": True}


def test_skip_unchanged_settings(model):
    with sdk.result_options_scope(model, modal_history=1):
        pass
    assert not model.Results.Setup.writes


def test_failed_snapshot_never_writes(model):
    t = model.Results.Setup
    t.GetOptionModeShape = lambda *a: (1, 2, True, 6)
    with pytest.raises(COMError):
        with sdk.result_options_scope(model, direct_history=1, mode_shape=sdk.ModeRange(1, 2, False)):
            pytest.fail()
    assert not t.writes


@pytest.mark.parametrize(
    "args",
    [
        {"direct_history": True},
        {"modal_history": 0},
        {"nl_static": 4},
        {"multi_step_static": 1.0},
        {"section_cuts": "A"},
        {"section_cuts": ["A", "A"]},
    ],
)
def test_invalid_inputs(model, args):
    with pytest.raises(ValueError):
        with sdk.result_options_scope(model, **args):
            pytest.fail()
    assert not model.Results.Setup.writes


def test_ignored_write_detected_and_other_settings_restored(model):
    t = model.Results.Setup
    before = t.values.copy()
    t.SetOptionModeShape = lambda *a: 0
    with pytest.raises(ResultError):
        with sdk.result_options_scope(model, modal_history=2, mode_shape=sdk.ModeRange(2, 4, True)):
            pytest.fail()
    assert t.values == before


def test_mutate_then_fail_and_rollback(model):
    t = model.Results.Setup
    before = t.values.copy()
    real = t.SetOptionModeShape

    def write(*a):
        real(*a)
        return 8 if a[-1] else 0

    t.SetOptionModeShape = write
    with pytest.raises(ResultError):
        with sdk.result_options_scope(model, modal_history=2, mode_shape=sdk.ModeRange(2, 4, True)):
            pytest.fail()
    assert t.values == before


@pytest.mark.parametrize("primary", [True, False])
def test_restore_failures_are_visible_and_do_not_mask_query(model, primary):
    t = model.Results.Setup
    with pytest.raises(RuntimeError if primary else ResultError) as err:
        with sdk.result_options_scope(model, modal_history=2, direct_history=1, multi_step_static=3):
            t.SetOptionModalHist = lambda x: 7
            t.SetOptionDirectHist = lambda x: 0
            if primary:
                raise RuntimeError("read failed")
    assert len(err.value.restore_failures) == 2
    assert t.values["MultiStepStatic"] == (1,)
    if primary:
        assert str(err.value) == "read failed"
    else:
        assert err.value.details["state_restored"] is False


def row(obj=None, elm="~9"):
    return [1, [obj], [elm], ["C"], [None], [0.0], *[[float(v)] for v in range(6)], 0]


@pytest.mark.parametrize(
    "method,reader",
    [
        ("JointDispl", "get_joint_displ"),
        ("JointDisplAbs", "get_joint_displ_abs"),
        ("JointVel", "get_joint_vel"),
        ("JointVelAbs", "get_joint_vel_abs"),
        ("JointAcc", "get_joint_acc"),
        ("JointAccAbs", "get_joint_acc_abs"),
        ("JointReact", "get_joint_react"),
        ("ModeShape", "get_mode_shape"),
    ],
)
def test_generated_joint(model, method, reader):
    data = row()
    setattr(model.Results, method, lambda *a: data)
    result = getattr(sdk, reader)(model, "~9", sdk.ItemTypeElm.ELEMENT)[0]
    assert result.obj == "" and result.elm == "~9" and data[1] == [None]
    data[1] = ["J"]
    assert getattr(sdk, reader)(model, "J")[0].obj == "J"


@pytest.mark.parametrize(
    "field,values", [(1, [1]), (2, [None]), (2, [""]), (2, [" "]), (2, []), (6, [float("inf")]), (7, [])]
)
def test_null_object_does_not_hide_bad_data(model, field, values):
    data = row()
    data[field] = values
    model.Results.JointDispl = lambda *a: data
    with pytest.raises(ResultError):
        sdk.get_joint_displ(model, "ALL", sdk.ItemTypeElm.GROUP_ELM)
    data[-1] = 8
    with pytest.raises(COMError):
        sdk.get_joint_displ(model, "ALL", sdk.ItemTypeElm.GROUP_ELM)


def test_point_and_cut_inventories(model):
    model.PointElm = NS(GetNameList=lambda *a: (2, ["1", "~5"], 0))
    model.SectCut = NS(GetNameList=lambda *a: (1, ["C"], 0))
    assert sdk.get_analysis_point_names(model) == ["1", "~5"]
    assert sdk.get_section_cut_names(model) == ["C"]
    model.PointElm.GetNameList = lambda *a: (2, ["1", "1"], 0)
    with pytest.raises(COMError):
        sdk.get_analysis_point_names(model)


def _modes():
    return [
        3,
        ["J", "J", None],
        ["E", "E", None],
        ["C", "C", None],
        ["Mode", "Mode", None],
        [2.0, 3.0, 0.0],
        *[[1.0, 2.0, 0.0] for _ in range(6)],
        0,
    ]


def test_restricted_mode_padding(model):
    raw = _modes()
    model.Results.Setup.values["ModeShape"] = (2, 3, False)
    model.Results.ModeShape = lambda *a: raw
    assert [r.step_num for r in sdk.get_mode_shape(model, "ALL")] == [2.0, 3.0]
    assert raw[0] == 3 and raw[1][-1] is None


@pytest.mark.parametrize(
    "why",
    [
        "all_modes",
        "wrong_step",
        "nonzero",
        "bad_count",
        "short",
        "missing",
        "bad_status",
        "middle",
        "incomplete",
    ],
)
def test_restricted_mode_padding_does_not_hide_corruption(model, why):
    raw = _modes()
    model.Results.Setup.values["ModeShape"] = (2, 3, why == "all_modes")
    if why == "wrong_step":
        raw[5][0] = 4.0
    if why == "nonzero":
        raw[6][-1] = 0.01
    if why == "bad_count":
        raw[0] = 4
    if why == "short":
        raw[2].pop()
    if why == "missing":
        raw[2][1] = None
    if why == "bad_status":
        raw[-1] = 7
    if why == "middle":
        for col in raw[1:-1]:
            col[1], col[2] = col[2], col[1]
    if why == "incomplete":
        raw[5][1] = 2.0
    model.Results.ModeShape = lambda *a: raw
    with pytest.raises((ResultError, COMError)):
        sdk.get_mode_shape(model, "ALL")
