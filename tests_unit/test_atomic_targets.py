"""Scalar object names stay atomic even if all their characters also exist."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from PySap2000 import Application
from PySap2000.analyze import run_analysis
from PySap2000.exceptions import AnalysisError, COMError, SAPConnectionError
from PySap2000.structure_core import Frame


def cases():
    a = Mock()
    a.GetRunCaseFlag.return_value = (4, ["D", "E", "A", "DEAD"], [True, False, False, False], 0)
    a.GetCaseStatus.return_value = (4, ["D", "E", "A", "DEAD"], [1, 1, 1, 4], 0)
    a.SetRunCaseFlag.return_value = a.RunAnalysis.return_value = 0
    return SimpleNamespace(GetModelFilename=lambda full: "example.sdb", Analyze=a)


def test_dead_is_one_case():
    model = cases()
    original = model.Analyze.GetRunCaseFlag.return_value
    model.Analyze.GetRunCaseFlag.side_effect = [
        original, (4, ["D", "E", "A", "DEAD"], [False, False, False, True], 0), original,
    ]
    assert run_analysis(model, "DEAD") == 0
    assert [c.args for c in model.Analyze.SetRunCaseFlag.call_args_list][:2] == [
        ("", False, True), ("DEAD", True, False)]
    assert model.Analyze.SetRunCaseFlag.call_count == 6


def test_ignored_run_flag_setter_cannot_start_wrong_case():
    model = cases()  # setters return 0 but getter still reports only D
    with pytest.raises(AnalysisError, match="selection"):
        run_analysis(model, "DEAD")
    model.Analyze.RunAnalysis.assert_not_called()


def test_ignored_run_flag_restoration_cannot_report_success():
    model = cases()
    requested = (4, ["D", "E", "A", "DEAD"], [False, False, False, True], 0)
    model.Analyze.GetRunCaseFlag.side_effect = [model.Analyze.GetRunCaseFlag.return_value, requested, requested]
    with pytest.raises(AnalysisError, match="restor"):
        run_analysis(model, "DEAD")
    model.Analyze.RunAnalysis.assert_called_once()


def test_bad_flags_never_start_analysis():
    model = cases()
    model.Analyze.GetRunCaseFlag.return_value = (1, ["DEAD"], ["False"], 0)
    with pytest.raises(COMError):
        run_analysis(model)
    model.Analyze.RunAnalysis.assert_not_called()


def test_duplicate_case_status_cannot_mask_incomplete():
    model = cases()
    model.Analyze.GetCaseStatus.return_value = (2, ["D", "D"], [3, 4], 0)
    with pytest.raises(COMError):
        run_analysis(model)


@pytest.mark.parametrize("method,extra,api", [
    (Frame.delete_batch, (), "Delete"), (Frame.set_section_batch, ("SEC",), "SetSection")])
def test_atomic_frame_targets(method, extra, api):
    model = SimpleNamespace(FrameObj=Mock())
    native = getattr(model.FrameObj, api)
    native.return_value = 0
    assert method(model, "12", *extra) == (["12"], [])
    assert native.call_args.args[0] == "12"
    native.reset_mock()
    with pytest.raises(ValueError):
        method(model, ["1", " "], *extra)
    native.assert_not_called()
    assert method(model, ["12", 12], *extra) == (["12"], [])
    assert native.call_count == 1


def test_identity_preserves_directory_and_normalizes_windows_case():
    app = Application.__new__(Application)
    app._model = SimpleNamespace(GetModelFilename=lambda full: "D:/B/Main.sdb" if full else "Main.sdb")
    with app:
        with pytest.raises(SAPConnectionError):
            app._verify_model_file("D:/A/Main.sdb")
        app._verify_model_file("d:/b/main.sdb")
        app._verify_model_file("Main.sdb")


def test_name_filter_validation():
    from PySap2000._names import normalize_names
    assert normalize_names("A,B") == ["A,B"]
    assert normalize_names(iter(["DEAD", "LIVE", "DEAD"])) == ["DEAD", "LIVE"]
    for invalid in (True, b"abc", [None], {"a": 2}, ["1", ""]):
        with pytest.raises((TypeError, ValueError)):
            normalize_names(invalid)


def test_output_names_and_group_targets():
    from PySap2000.results.setup import _requested_selection
    from PySap2000.frame.selection import select_frames
    state = dict(cases={"DEAD": False}, combos={}, multi_valued_combo_option=1)
    assert _requested_selection(state, "DEAD", None, None)["cases"] == {"DEAD": True}
    model = SimpleNamespace(FrameObj=Mock())
    model.FrameObj.SetSelected.return_value = 0
    select_frames(model, "12")
    assert [c.args[0] for c in model.FrameObj.SetSelected.call_args_list] == ["12"]


def test_group_and_snapshot_names_are_atomic(monkeypatch):
    from PySap2000.group import Group
    from PySap2000.comparison import build_snapshot

    monkeypatch.setattr(Group, "get_by_name", lambda model, name: name)
    assert Group.get_all(object(), "12") == ["12"]
    snapshot = build_snapshot({"material": "Q355"}, lambda kind, name: {"name": name}, units={"length": "mm"})
    assert list(snapshot["records"]["material"]) == ["Q355"]
