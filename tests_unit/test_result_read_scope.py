"""Offline coverage of reusable result selection, metadata, and failure recovery."""
from collections import Counter
from copy import deepcopy
from types import SimpleNamespace

import pytest

from PySap2000.config import config
from PySap2000.exceptions import PySap2000Error, ResultError
from PySap2000.global_parameters.units import UnitSystem
from PySap2000.results import FrameResults, PointDisplacement, PointResults
from PySap2000.results import get_frame_force, get_joint_displ, get_joint_react
from PySap2000.results.cable_results import CableResults
from PySap2000.results import setup


class FakeSetup:
    def __init__(self, model):
        self.model = model
        self.cases = {"DEAD": True, "LIVE": False}
        self.combos = {"COMB1": True, "COMB2": False}
        self.option = 2

    def state(self):
        return deepcopy((self.cases, self.combos, self.option))

    def DeselectAllCasesAndCombosForOutput(self):
        code = self.model.call("DeselectAllCasesAndCombosForOutput")
        if not code:
            self.cases = dict.fromkeys(self.cases, False)
            self.combos = dict.fromkeys(self.combos, False)
        return code

    def GetCaseSelectedForOutput(self, name, selected):
        return [self.cases[name], self.model.call("GetCaseSelectedForOutput", name)]

    def GetComboSelectedForOutput(self, name, selected):
        return [self.combos[name], self.model.call("GetComboSelectedForOutput", name)]

    def SetCaseSelectedForOutput(self, name, selected=True):
        code = self.model.call("SetCaseSelectedForOutput", name, selected)
        if not code:
            self.cases[name] = selected
        return code

    def SetComboSelectedForOutput(self, name, selected=True):
        code = self.model.call("SetComboSelectedForOutput", name, selected)
        if not code:
            self.combos[name] = selected
        return code

    def GetOptionMultiValuedCombo(self, value):
        return [self.option, self.model.call("GetOptionMultiValuedCombo")]

    def SetOptionMultiValuedCombo(self, value):
        code = self.model.call("SetOptionMultiValuedCombo", value)
        if not code:
            self.option = value
        return code


class FakeModel:
    """COM-shaped tuples, mutable selection, counters, and queued call failures."""
    def __init__(self, units=6):
        self.calls = Counter()
        self.failures = {}
        self.units = units
        self.payloads = {}
        self.selections_read = []
        self.Results = SimpleNamespace(Setup=FakeSetup(self))
        self.LoadCases = SimpleNamespace(GetNameList_1=lambda *args: self.names(False))
        self.RespCombo = SimpleNamespace(GetNameList=lambda *args: self.names(True))
        self.Results.JointDispl = lambda name, *args: self.rows("JointDispl", name)
        self.Results.JointReact = lambda name, *args: self.rows("JointReact", name)
        self.Results.FrameForce = lambda name, *args: self.rows("FrameForce", name)

    def fail(self, method, args=(), outcomes=(7,)):
        self.failures[(method, args)] = list(outcomes)

    def call(self, method, *args):
        self.calls[method] += 1
        outcomes = self.failures.get((method, args), [])
        value = outcomes.pop(0) if outcomes else 0
        if isinstance(value, BaseException):
            raise value
        return value

    def names(self, combos):
        method = "RespCombo.GetNameList" if combos else "LoadCases.GetNameList_1"
        names = self.Results.Setup.combos if combos else self.Results.Setup.cases
        return [len(names), tuple(names), self.call(method)]

    def GetPresentUnits(self):
        self.call("GetPresentUnits")
        return self.units

    def rows(self, method, name):
        code = self.call(method, name)
        state = self.Results.Setup.state()
        self.selections_read.append((method, state))
        if method in self.payloads:
            return self.payloads[method]
        names = [key for mapping in state[:2] for key, selected in mapping.items() if selected]
        if method == "FrameForce":
            rows = [[name, 0.5, name + "-elm", 0.5, case, "", 0.0, 10., 2., 3., 4., 5., 6.] for case in names]
            width = 13
        else:
            rows = [[name, name + "-elm", case, "", 0.0, 1., 2., 3., 4., 5., 6.] for case in names]
            width = 11
        columns = [list(column) for column in zip(*rows)] if rows else [[] for _ in range(width)]
        return [len(rows), *columns, code]


def scope(model, **kwargs):
    return setup.result_read_scope(model, **kwargs)


def assert_one_snapshot(model):
    assert model.calls["LoadCases.GetNameList_1"] == 1
    assert model.calls["RespCombo.GetNameList"] == 1
    assert model.calls["GetCaseSelectedForOutput"] == 2
    assert model.calls["GetComboSelectedForOutput"] == 2
    assert model.calls["GetOptionMultiValuedCombo"] == 1


def test_scope_is_public_and_reuses_selection_across_existing_readers():
    from PySap2000.results import result_read_scope
    assert result_read_scope is setup.result_read_scope
    model = FakeModel()
    original = model.Results.Setup.state()
    with result_read_scope(model, load_cases=["LIVE"], multi_valued_combo_option=1):
        points = PointResults(model)
        for name in ("P1", "P2", "P3"):
            row = points.get_displacement(name, load_case="LIVE")
            assert isinstance(row, PointDisplacement)
            assert row.point == name and row.u3 == 3
        reaction = points.get_reaction("P1", load_case="LIVE")
        force = FrameResults(model).forces("F1")[0]
        extreme = FrameResults(model).axial_extremes("F1", load_cases=["LIVE"])
        cable = CableResults(model).get_forces("C1", load_case="LIVE")[0]
        assert reaction.f3 == 3 and force.p == cable.tension == 10
        assert extreme["p"]["max"].value == 10
        assert model.calls["DeselectAllCasesAndCombosForOutput"] == 1
        assert model.calls["SetCaseSelectedForOutput"] == 1
    assert_one_snapshot(model)
    assert model.calls["DeselectAllCasesAndCombosForOutput"] == 2
    assert model.calls["GetPresentUnits"] == 1
    assert model.calls["JointDispl"] == 3  # Result values themselves are never cached.
    assert model.Results.Setup.state() == original


def test_plain_selection_context_also_reuses_equivalent_nested_requests():
    model = FakeModel()
    with setup.result_output_selection(model, load_cases=["LIVE"]):
        for name in ("P1", "P2"):
            PointResults(model).get_displacement(name, load_case="LIVE")
    assert_one_snapshot(model)
    assert model.calls["DeselectAllCasesAndCombosForOutput"] == 2


def test_nested_different_selection_and_options_restore_outer_then_original():
    model = FakeModel()
    original = model.Results.Setup.state()
    with scope(model, load_cases=["LIVE"], multi_valued_combo_option=1):
        outer = model.Results.Setup.state()
        with scope(model, load_combos=["COMB2"], multi_valued_combo_option=3):
            assert PointResults(model).get_displacement("P", load_combo="COMB2").load_case == "COMB2"
        assert model.Results.Setup.state() == outer
        assert PointResults(model).get_displacement("P", load_case="LIVE").load_case == "LIVE"
    assert model.Results.Setup.state() == original
    assert_one_snapshot(model)
    assert model.calls["GetPresentUnits"] == 1
    assert model.calls["DeselectAllCasesAndCombosForOutput"] == 4


def test_no_selection_scope_captures_current_selection_and_keeps_normal_return_types():
    model = FakeModel()
    original = model.Results.Setup.state()
    with scope(model):
        assert [row.load_case for row in get_joint_displ(model, "P")] == ["DEAD", "COMB1"]
        with scope(model):
            assert isinstance(PointResults(model).get_displacements("P"), list)
    assert model.Results.Setup.state() == original
    assert_one_snapshot(model)
    assert model.calls["DeselectAllCasesAndCombosForOutput"] == 0
    assert model.calls["GetPresentUnits"] == 1


def test_empty_selection_is_distinct_from_inherit_and_repeated_names_are_equivalent():
    model = FakeModel()
    with scope(model, load_cases=["LIVE"]):
        with scope(model, load_cases=["LIVE", "LIVE"], load_combos=[]):
            assert len(get_joint_displ(model, "P")) == 1
        with scope(model, load_cases=[], load_combos=[]):
            assert get_joint_displ(model, "P") == []
        assert len(get_joint_displ(model, "P")) == 1
    assert_one_snapshot(model)
    assert model.calls["DeselectAllCasesAndCombosForOutput"] == 4


def test_two_models_are_isolated_even_if_they_compare_equal():
    class EqualModel(FakeModel):
        def __eq__(self, other):
            return True
        __hash__ = None

    first, second = EqualModel(6), EqualModel(9)
    original = [first.Results.Setup.state(), second.Results.Setup.state()]
    with scope(first, load_cases=["LIVE"]):
        first_row = get_joint_displ(first, "P")[0]
        with scope(second, load_combos=["COMB2"]):
            second_row = get_joint_displ(second, "P")[0]
            assert PointResults(first).get_displacement("P", load_case="LIVE").load_case == "LIVE"
        assert second.Results.Setup.state() == original[1]
    assert first.Results.Setup.state() == original[0]
    assert first_row.metadata.unit_system == UnitSystem(6)
    assert second_row.metadata.unit_system == UnitSystem(9)
    for model in (first, second):
        assert_one_snapshot(model)
        assert model.calls["GetPresentUnits"] == 1


def test_scope_caches_units_but_preserves_each_source_and_coordinate_system():
    model = FakeModel()
    with scope(model, load_cases=["LIVE"]):
        displacement = get_joint_displ(model, "P")[0]
        reaction = get_joint_react(model, "P")[0]
        force = get_frame_force(model, "F")[0]
        assert displacement.metadata is not reaction.metadata
        assert [row.metadata.source for row in (displacement, reaction, force)] == [
            "Results.JointDispl", "Results.JointReact", "Results.FrameForce"]
        assert all(row.metadata.coordinate_system == "local" for row in (displacement, reaction, force))
        assert force.metadata.moment_unit == "kN*m"
    model.units = 9
    assert get_frame_force(model, "F")[0].metadata.unit_system == UnitSystem(9)
    assert model.calls["GetPresentUnits"] == 2


def test_scope_supports_adapters_without_unit_getter():
    model = FakeModel()
    model.GetPresentUnits = None
    with scope(model, load_cases=["LIVE"]):
        assert get_frame_force(model, "F")[0].metadata.unit_system is None


@pytest.mark.parametrize("method,args", [
    ("LoadCases.GetNameList_1", ()), ("RespCombo.GetNameList", ()),
    ("GetCaseSelectedForOutput", ("DEAD",)),
    ("GetComboSelectedForOutput", ("COMB1",)), ("GetOptionMultiValuedCombo", ()),
])
def test_snapshot_failure_never_applies_selection_or_runs_query(method, args):
    model = FakeModel()
    original = model.Results.Setup.state()
    model.fail(method, args)
    with pytest.raises(PySap2000Error):
        with scope(model, load_cases=["LIVE"]):
            get_joint_displ(model, "P")
    assert model.Results.Setup.state() == original
    assert model.calls["DeselectAllCasesAndCombosForOutput"] == 0
    assert model.calls["JointDispl"] == 0


@pytest.mark.parametrize("method,args", [
    ("DeselectAllCasesAndCombosForOutput", ()),
    ("SetCaseSelectedForOutput", ("LIVE", True)),
    ("SetComboSelectedForOutput", ("COMB2", True)),
    ("SetOptionMultiValuedCombo", (1,)),
])
@pytest.mark.parametrize("strict", [False, True])
def test_apply_failure_restores_partial_changes_and_does_not_leak_scope(monkeypatch, method, args, strict):
    monkeypatch.setattr(config, "strict_mode", strict)
    model = FakeModel()
    original = model.Results.Setup.state()
    model.fail(method, args)
    with pytest.raises(PySap2000Error):
        with scope(model, load_cases=["LIVE"], load_combos=["COMB2"], multi_valued_combo_option=1):
            pytest.fail("Query must not execute after setup failure")
    assert model.Results.Setup.state() == original
    with scope(model, load_cases=["LIVE"]):
        assert get_joint_displ(model, "P")[0].load_case == "LIVE"
    assert model.calls["LoadCases.GetNameList_1"] == 2


def test_native_query_exception_restores_selections_and_does_not_leak_units():
    model = FakeModel()
    original = model.Results.Setup.state()
    model.fail("JointDispl", ("P",), (RuntimeError("query failed"),))
    with pytest.raises(PySap2000Error, match="query failed") as failure:
        with scope(model, load_cases=["LIVE"]):
            get_joint_displ(model, "P")
    assert isinstance(failure.value.__cause__, RuntimeError)
    assert failure.value.details["operation"] == "Results.JointDispl"
    assert model.Results.Setup.state() == original
    with scope(model, load_cases=["LIVE"]):
        get_joint_displ(model, "P")
    assert model.calls["GetPresentUnits"] == 2


@pytest.mark.parametrize("strict", [False, True])
def test_restore_failure_attempts_remaining_restoration_and_is_reported(monkeypatch, strict):
    monkeypatch.setattr(config, "strict_mode", strict)
    model = FakeModel()
    with pytest.raises(PySap2000Error):
        with scope(model, load_cases=["LIVE"], multi_valued_combo_option=1):
            model.fail("SetCaseSelectedForOutput", ("DEAD", True))
    assert model.Results.Setup.combos["COMB1"] is True
    assert model.Results.Setup.option == 2
    assert model.calls["SetOptionMultiValuedCombo"] == 2


def test_query_error_takes_precedence_over_restore_error(caplog):
    model = FakeModel()
    with pytest.raises(RuntimeError, match="primary query error"):
        with scope(model, load_cases=["LIVE"]):
            model.fail("SetCaseSelectedForOutput", ("DEAD", True), (RuntimeError("restore failed"),))
            raise RuntimeError("primary query error")
    assert "Could not restore output selection" in caplog.text
    assert model.Results.Setup.combos["COMB1"] is True


def test_caught_nested_restore_failure_invalidates_selection_cache():
    model = FakeModel()
    with scope(model, load_cases=["LIVE"]):
        with pytest.raises(PySap2000Error):
            with scope(model, load_combos=["COMB2"]):
                model.fail("SetCaseSelectedForOutput", ("LIVE", True))
        assert PointResults(model).get_displacement("P", load_case="LIVE").load_case == "LIVE"
    assert model.calls["LoadCases.GetNameList_1"] == 2  # Refresh after uncertain restore.
    assert model.Results.Setup.cases == {"DEAD": True, "LIVE": False}


def test_public_setup_mutation_invalidates_scope_state():
    model = FakeModel()
    original = model.Results.Setup.state()
    with scope(model, load_cases=["LIVE"]):
        setup.set_case_selected_for_output(model, "DEAD", True)
        assert PointResults(model).get_displacement("P", load_case="LIVE").load_case == "LIVE"
    assert model.Results.Setup.state() == original
    assert model.calls["LoadCases.GetNameList_1"] == 2


def test_existing_single_call_behavior_and_noop_context_remain_unchanged():
    model = FakeModel()
    original = model.Results.Setup.state()
    for name in ("P1", "P2"):
        assert isinstance(PointResults(model).get_displacement(name, load_case="LIVE"), PointDisplacement)
        assert model.Results.Setup.state() == original
    assert model.calls["LoadCases.GetNameList_1"] == 2
    assert model.calls["GetPresentUnits"] == 2
    with setup.result_output_selection(object()):
        pass


@pytest.mark.parametrize("reader,method,index", [
    (get_joint_displ, "JointDispl", 6), (get_joint_react, "JointReact", 5),
    (get_frame_force, "FrameForce", 2), (get_frame_force, "FrameForce", 8),
])
@pytest.mark.parametrize("value", [float("nan"), float("inf"), "1.2", None, True])
def test_primary_readers_reject_invalid_numeric_values_and_restore(reader, method, index, value):
    model = FakeModel()
    original = model.Results.Setup.state()
    with pytest.raises(ResultError):
        with scope(model, load_cases=["LIVE"]):
            payload = model.rows(method, "X")
            payload[index] = [value]
            model.payloads[method] = payload
            reader(model, "X")
    assert model.Results.Setup.state() == original


def test_reentrant_query_callback_inherits_outer_scope_without_reconfiguring():
    model = FakeModel()
    native = model.Results.FrameForce

    def with_callback(name, *args):
        assert PointResults(model).get_displacement("P", load_case="LIVE").load_case == "LIVE"
        return native(name, *args)

    model.Results.FrameForce = with_callback
    with scope(model, load_cases=["LIVE"]):
        assert FrameResults(model).forces("F")[0].p == 10
    assert_one_snapshot(model)
    assert model.calls["DeselectAllCasesAndCombosForOutput"] == 2
    assert model.calls["GetPresentUnits"] == 1


def test_unit_read_failure_restores_selection_before_another_scope():
    model = FakeModel()
    original = model.Results.Setup.state()
    model.fail("GetPresentUnits", outcomes=(RuntimeError("units unavailable"),))
    with pytest.raises(RuntimeError, match="units unavailable"):
        with scope(model, load_cases=["LIVE"]):
            get_frame_force(model, "F")
    assert model.Results.Setup.state() == original
    assert model.calls["FrameForce"] == 0
    with scope(model, load_cases=["LIVE"]):
        assert get_frame_force(model, "F")[0].metadata.unit_system == UnitSystem(6)
    assert model.calls["GetPresentUnits"] == 2
    assert model.calls["LoadCases.GetNameList_1"] == 2


@pytest.mark.parametrize("strict", [False, True])
def test_native_failure_code_is_never_an_empty_result(monkeypatch, strict):
    monkeypatch.setattr(config, "strict_mode", strict)
    model = FakeModel()
    original = model.Results.Setup.state()
    model.fail("JointDispl", ("P",))
    with pytest.raises(PySap2000Error):
        with scope(model, load_cases=["LIVE"]):
            get_joint_displ(model, "P")
    assert model.Results.Setup.state() == original


def test_caught_apply_error_restores_outer_scope_before_further_queries():
    model = FakeModel()
    with scope(model, load_cases=["LIVE"]):
        outer = model.Results.Setup.state()
        model.fail("SetComboSelectedForOutput", ("COMB2", True))
        with pytest.raises(PySap2000Error):
            with scope(model, load_combos=["COMB2"]):
                pytest.fail("failed apply must not enter body")
        assert model.Results.Setup.state() == outer
        assert PointResults(model).get_displacement("P", load_case="LIVE").load_case == "LIVE"
    assert_one_snapshot(model)


def test_option_only_nesting_keeps_current_cases_and_restores_option():
    model = FakeModel()
    with scope(model, load_cases=["LIVE"], multi_valued_combo_option=1):
        with scope(model, multi_valued_combo_option=3):
            assert model.Results.Setup.option == 3
            assert [row.load_case for row in get_joint_displ(model, "P")] == ["LIVE"]
        assert model.Results.Setup.option == 1
    assert model.Results.Setup.option == 2
    assert_one_snapshot(model)


def test_direct_restore_returns_first_error_and_attempts_all_remaining_steps():
    model = FakeModel()
    original = setup.get_output_selection_state(model)
    setup.deselect_all_cases_and_combos(model)
    model.fail("SetCaseSelectedForOutput", ("DEAD", True))
    model.fail("SetComboSelectedForOutput", ("COMB1", True), (8,))
    assert setup.restore_output_selection_state(model, original) == 7
    assert model.calls["SetOptionMultiValuedCombo"] == 1


def test_malformed_success_arrays_raise_and_restore_selection():
    model = FakeModel()
    original = model.Results.Setup.state()
    model.payloads["FrameForce"] = [2, ["F"], 0]
    with pytest.raises(ResultError):
        with scope(model, load_cases=["LIVE"]):
            get_frame_force(model, "F")
    assert model.Results.Setup.state() == original


def test_scope_can_be_used_again_after_interrupting_the_body():
    model = FakeModel()
    original = model.Results.Setup.state()
    with pytest.raises(KeyboardInterrupt):
        with scope(model, load_cases=["LIVE"]):
            raise KeyboardInterrupt()
    assert model.Results.Setup.state() == original
    with scope(model, load_cases=["LIVE"]):
        assert get_joint_displ(model, "P")[0].load_case == "LIVE"
    assert model.calls["LoadCases.GetNameList_1"] == 2


def test_failed_restore_leaves_no_context_for_subsequent_scopes():
    model = FakeModel()
    with pytest.raises(PySap2000Error):
        with scope(model, load_cases=["LIVE"]):
            get_joint_displ(model, "P")
            model.fail("DeselectAllCasesAndCombosForOutput")
    with scope(model, load_cases=["LIVE"]):
        assert get_joint_displ(model, "P")[0].load_case == "LIVE"
    assert model.calls["LoadCases.GetNameList_1"] == 2
    assert model.calls["GetPresentUnits"] == 2


def test_malformed_snapshot_is_rejected_before_any_output_writes():
    model = FakeModel()
    model.RespCombo.GetNameList = lambda *args: [2, ["COMB1"], 0]
    with pytest.raises(ResultError):
        with scope(model, load_cases=["LIVE"]):
            pytest.fail("Malformed state must not be applied")
    assert model.calls["DeselectAllCasesAndCombosForOutput"] == 0


def test_primary_numeric_validation_is_identical_outside_a_scope():
    model = FakeModel()
    payload = model.rows("FrameForce", "F")
    payload[8] = ["10", "20"]
    model.payloads["FrameForce"] = payload
    with pytest.raises(ResultError, match="Invalid numeric"):
        get_frame_force(model, "F")


def test_copied_context_expires_with_owner_before_reusing_selected_read():
    from contextvars import copy_context

    model = FakeModel()
    original = model.Results.Setup.state()
    with scope(model, load_cases=["LIVE"]):
        copied = copy_context()
        assert PointResults(model).get_displacement("P", load_case="LIVE").load_case == "LIVE"
    assert model.Results.Setup.state() == original

    row = copied.run(lambda: PointResults(model).get_displacement("P", load_case="LIVE"))
    assert row.load_case == "LIVE"
    assert model.Results.Setup.state() == original
    assert model.calls["LoadCases.GetNameList_1"] == 2


def test_copied_context_does_not_reuse_units_after_owner_exits():
    from contextvars import copy_context

    model = FakeModel(6)
    with scope(model, load_cases=["LIVE"]):
        copied = copy_context()
        assert get_frame_force(model, "F")[0].metadata.unit_system == UnitSystem(6)
    model.units = 9  # Unit changes are permitted after the scope ends.

    row = copied.run(get_frame_force, model, "F")[0]
    assert row.metadata.unit_system == UnitSystem(9)
    assert model.calls["GetPresentUnits"] == 2


def test_copied_nested_context_falls_back_to_still_active_outer_scope():
    from contextvars import copy_context

    model = FakeModel()
    with scope(model, load_cases=["LIVE"]):
        with scope(model, load_combos=["COMB2"]):
            copied = copy_context()
            assert get_joint_displ(model, "P")[0].load_case == "COMB2"
        row = copied.run(lambda: PointResults(model).get_displacement("P", load_combo="COMB2"))
        assert row.load_case == "COMB2"
        assert [row.load_case for row in get_joint_displ(model, "P")] == ["LIVE"]
    assert_one_snapshot(model)


def test_active_copied_context_shares_units_and_invalidates_same_model_selection():
    from contextvars import copy_context

    model = FakeModel()
    original = model.Results.Setup.state()
    with scope(model, load_cases=["LIVE"]):
        copied = copy_context()
        copied.run(get_frame_force, model, "F")
        get_joint_displ(model, "P")
        assert model.calls["GetPresentUnits"] == 1
        copied.run(setup.set_case_selected_for_output, model, "DEAD", True)
        assert PointResults(model).get_displacement("P", load_case="LIVE").load_case == "LIVE"
        assert model.calls["LoadCases.GetNameList_1"] == 2
    assert model.Results.Setup.state() == original


def test_legacy_selection_context_refreshes_units_after_public_unit_change():
    from PySap2000.global_parameters.units import Units

    model = FakeModel(6)
    model.SetPresentUnits = lambda units: setattr(model, "units", units) or 0
    with setup.result_output_selection(model, load_cases=["LIVE"]):
        first = get_frame_force(model, "F")[0]
        assert first.metadata.unit_system == UnitSystem(6)
        Units.set_present_units(model, UnitSystem.N_MM_C)
        second = get_frame_force(model, "F")[0]
    assert second.metadata.unit_system == UnitSystem.N_MM_C
    assert model.calls["GetPresentUnits"] == 2


def test_legacy_selection_context_refreshes_units_after_raw_model_unit_change():
    model = FakeModel(6)
    with setup.result_output_selection(model, load_cases=["LIVE"]):
        first = get_frame_force(model, "F")[0]
        assert first.metadata.unit_system == UnitSystem(6)
        model.units = 9
        second = get_frame_force(model, "F")[0]
    assert second.metadata.unit_system == UnitSystem(9)
    assert model.calls["GetPresentUnits"] == 2


def test_explicit_read_scope_caches_units_across_nested_selection_contexts():
    model = FakeModel(6)
    with scope(model, load_cases=["LIVE"]):
        first = get_frame_force(model, "F")[0]
        with setup.result_output_selection(model, load_cases=["LIVE"]):
            second = get_joint_displ(model, "P")[0]
        assert first.metadata.unit_system == second.metadata.unit_system == UnitSystem(6)
        assert model.calls["GetPresentUnits"] == 1


def test_explicit_read_scope_inside_legacy_context_bounds_unit_cache_lifetime():
    model = FakeModel(6)
    with setup.result_output_selection(model, load_cases=["LIVE"]):
        assert get_frame_force(model, "F")[0].metadata.unit_system == UnitSystem(6)
        model.units = 9
        with scope(model):
            assert get_frame_force(model, "F")[0].metadata.unit_system == UnitSystem(9)
            with setup.result_output_selection(model, load_combos=["COMB2"]):
                assert PointResults(model).get_displacement("P", load_combo="COMB2").metadata.unit_system == UnitSystem(9)
            assert model.calls["GetPresentUnits"] == 2
        model.units = 6
        assert PointResults(model).get_displacement("P", load_case="LIVE").metadata.unit_system == UnitSystem(6)
    assert model.calls["GetPresentUnits"] == 3
    assert_one_snapshot(model)
    assert model.calls["DeselectAllCasesAndCombosForOutput"] == 4


class _ResultTableCatalog:
    def __init__(self):
        self.keys = ["Before"]

    def GetAvailableTables(self, *args):
        return len(self.keys), self.keys[:], self.keys[:], [1] * len(self.keys), 0


_RESULT_SETUP_WRITERS = [
    ("deselect_all_cases_and_combos", "DeselectAllCasesAndCombosForOutput", ()),
    ("set_case_selected_for_output", "SetCaseSelectedForOutput", ("DEAD", False)),
    ("set_combo_selected_for_output", "SetComboSelectedForOutput", ("COMBO", True)),
    ("set_option_base_react_loc", "SetOptionBaseReactLoc", (1.0, 2.0, 3.0)),
    ("set_option_buckling_mode", "SetOptionBucklingMode", (2, 4, True)),
    ("set_option_direct_hist", "SetOptionDirectHist", (2,)),
    ("set_option_modal_hist", "SetOptionModalHist", (2,)),
    ("set_option_mode_shape", "SetOptionModeShape", (1, 2)),
    ("set_option_multi_step_static", "SetOptionMultiStepStatic", (2,)),
    ("set_option_multi_valued_combo", "SetOptionMultiValuedCombo", (3,)),
    ("set_option_nl_static", "SetOptionNLStatic", (2,)),
    ("set_option_psd", "SetOptionPSD", (2,)),
    ("set_option_steady_state", "SetOptionSteadyState", (2, 2)),
    ("set_section_cut_selected_for_output", "SetSectionCutSelectedForOutput", ("CUT", True)),
    ("select_all_section_cuts_for_output", "SelectAllSectionCutsForOutput", (True,)),
]


@pytest.mark.parametrize(
    ("writer_name", "native_name", "args"),
    _RESULT_SETUP_WRITERS,
    ids=[writer[0] for writer in _RESULT_SETUP_WRITERS],
)
@pytest.mark.parametrize(
    "outcome",
    [
        pytest.param(0, id="success"),
        pytest.param(7, id="nonzero-status"),
        pytest.param(RuntimeError("native write failed"), id="exception"),
    ],
)
def test_result_setup_writers_invalidate_table_metadata_before_native_write(
    monkeypatch, writer_name, native_name, args, outcome
):
    from PySap2000.database_tables import DatabaseTables

    monkeypatch.setattr(config, "strict_mode", False)
    model = FakeModel()
    catalog = _ResultTableCatalog()
    model.DatabaseTables = catalog
    observed_keys = []

    def native_write(*native_args):
        assert native_args == args
        catalog.keys = ["After"]
        observed_keys.append(DatabaseTables.get_available_table_keys(model))
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    setattr(model.Results.Setup, native_name, native_write)

    with DatabaseTables.read_scope(model):
        assert DatabaseTables.get_available_table_keys(model) == ["Before"]
        writer = getattr(setup, writer_name)
        if isinstance(outcome, BaseException):
            with pytest.raises(RuntimeError, match="native write failed"):
                writer(model, *args)
        else:
            assert writer(model, *args) == outcome
        assert observed_keys == [["After"]]


def test_nonlinear_scope_nested_and_failure_evidence(monkeypatch):
    model = FakeModel()
    original = model.Results.Setup.state()
    state = [3]

    def change(m, value):
        state.append(value)
        return 0

    monkeypatch.setattr(setup, "get_option_nl_static", lambda m: state[-1])
    monkeypatch.setattr(setup, "set_option_nl_static", change)
    with scope(model, load_cases=["LIVE"], nl_static_option=1):
        with scope(model, nl_static_option=2):
            assert state[-1] == 2
        assert state[-1] == 1
    assert state == [3, 1, 2, 1, 3] and model.Results.Setup.state() == original
    monkeypatch.setattr(setup, "set_option_nl_static", lambda m, v: 7 if v == 3 else 0)
    with pytest.raises(RuntimeError, match="original query") as exc:
        with scope(model, load_cases=["LIVE"], nl_static_option=1):
            model.fail("SetCaseSelectedForOutput", ("DEAD", True), (RuntimeError("case restore"),))
            raise RuntimeError("original query")
    assert len(exc.value.restore_failures) == 2
    assert "case restore" in exc.value.restore_failures[0]
    assert "7" in exc.value.restore_failures[1]


def test_bulk_reactions_preserve_local_basis_filters_and_raw_row_budget():
    from PySap2000 import bulk
    model = FakeModel()
    state = model.Results.Setup.state()
    assert bulk.read_joint_reactions(model, []) == []
    rows = bulk.read_joint_reactions(model, ["G"], group="G", load_cases=["LIVE"])
    assert len(rows) == 1 and rows[0].load_case == "LIVE"
    assert rows[0].metadata.coordinate_system == "local" and rows[0].obj == "G"
    assert model.calls["JointReact"] == 1 and model.Results.Setup.state() == state
    with pytest.raises(ValueError, match="max_rows"):
        bulk.read_joint_reactions(model, ["missing"], max_rows=1)
    assert model.Results.Setup.state() == state


@pytest.mark.parametrize("failed_snapshot", ["selection", "nonlinear"])
def test_failed_snapshot_does_not_write_either_output_setting(monkeypatch, failed_snapshot):
    model = FakeModel()
    writes = []

    def fail(model):
        raise RuntimeError("snapshot")

    monkeypatch.setattr(setup, "get_option_nl_static", lambda model: 3)
    monkeypatch.setattr(setup, "set_option_nl_static", lambda *args: writes.append("nl") or 0)
    monkeypatch.setattr(setup, "restore_output_selection_state", lambda *args: writes.append("selection") or 0)
    monkeypatch.setattr(setup, "deselect_all_cases_and_combos", lambda *args: writes.append("clear") or 0)
    monkeypatch.setattr(setup, "get_output_selection_state" if failed_snapshot == "selection"
                        else "get_option_nl_static", fail)
    with pytest.raises(RuntimeError, match="snapshot"):
        with scope(model, load_cases=["LIVE"], nl_static_option=1, preserve_output=True):
            pytest.fail("Read must not start")
    assert writes == []
