import pytest

from PySap2000.results.setup import result_output_selection


class FakeLoadCases:
    def __init__(self, names):
        self.names = names

    def GetNameList_1(self, number_names, names):
        return [len(self.names), tuple(self.names), 0]


class FakeRespCombo:
    def __init__(self, names):
        self.names = names

    def GetNameList(self, number_names, names):
        return [len(self.names), tuple(self.names), 0]


class FakeSetup:
    def __init__(self):
        self.case_selected = {"DEAD": True, "LIVE": False}
        self.combo_selected = {"COMB1": True, "COMB2": False}
        self.multi_valued_combo_option = 2

    def DeselectAllCasesAndCombosForOutput(self):
        for name in self.case_selected:
            self.case_selected[name] = False
        for name in self.combo_selected:
            self.combo_selected[name] = False
        return 0

    def GetCaseSelectedForOutput(self, name, selected):
        return [self.case_selected.get(name, False), 0]

    def SetCaseSelectedForOutput(self, name, selected=True):
        self.case_selected[name] = selected
        return 0

    def GetComboSelectedForOutput(self, name, selected):
        return [self.combo_selected.get(name, False), 0]

    def SetComboSelectedForOutput(self, name, selected=True):
        self.combo_selected[name] = selected
        return 0

    def GetOptionMultiValuedCombo(self, value):
        return [self.multi_valued_combo_option, 0]

    def SetOptionMultiValuedCombo(self, value):
        self.multi_valued_combo_option = value
        return 0


class FakeResults:
    def __init__(self):
        self.Setup = FakeSetup()


class FakeModel:
    def __init__(self):
        self.LoadCases = FakeLoadCases(["DEAD", "LIVE"])
        self.RespCombo = FakeRespCombo(["COMB1", "COMB2"])
        self.Results = FakeResults()


def test_result_output_selection_restores_previous_state_after_success():
    model = FakeModel()

    with result_output_selection(
        model,
        load_cases=["LIVE"],
        load_combos=["COMB2"],
        multi_valued_combo_option=1,
    ):
        assert model.Results.Setup.case_selected == {"DEAD": False, "LIVE": True}
        assert model.Results.Setup.combo_selected == {"COMB1": False, "COMB2": True}
        assert model.Results.Setup.multi_valued_combo_option == 1

    assert model.Results.Setup.case_selected == {"DEAD": True, "LIVE": False}
    assert model.Results.Setup.combo_selected == {"COMB1": True, "COMB2": False}
    assert model.Results.Setup.multi_valued_combo_option == 2


def test_result_output_selection_restores_previous_state_after_exception():
    model = FakeModel()

    with pytest.raises(RuntimeError, match="boom"):
        with result_output_selection(model, load_combos=["COMB2"], multi_valued_combo_option=1):
            raise RuntimeError("boom")

    assert model.Results.Setup.case_selected == {"DEAD": True, "LIVE": False}
    assert model.Results.Setup.combo_selected == {"COMB1": True, "COMB2": False}
    assert model.Results.Setup.multi_valued_combo_option == 2


def test_failed_selection_aborts_query_and_restores_previous_state():
    from PySap2000.exceptions import PySap2000Error
    model = FakeModel()
    original = model.Results.Setup.SetCaseSelectedForOutput
    model.Results.Setup.SetCaseSelectedForOutput = lambda name, selected=True: 7 if name == "MISSING" else original(name, selected)
    with pytest.raises(PySap2000Error):
        with result_output_selection(model, load_cases=["MISSING"]):
            pytest.fail("Query must not run after a failed selection")
    assert model.Results.Setup.case_selected == {"DEAD": True, "LIVE": False}
    assert model.Results.Setup.combo_selected == {"COMB1": True, "COMB2": False}


def test_no_requested_selection_does_not_touch_the_model():
    with result_output_selection(object()):
        pass
