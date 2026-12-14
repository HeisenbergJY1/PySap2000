from types import SimpleNamespace
import pytest
from PySap2000 import Application
from PySap2000.analyze import run_analysis
from PySap2000.exceptions import AnalysisError


class Analysis:
    def __init__(self):
        self.flags = {"DEAD": True, "LIVE": False}
        self.runs = 0
        self.finished = True
        self.fail_selection = False
    def GetRunCaseFlag(self, *args):
        return (2, list(self.flags), list(self.flags.values()), 0)
    def SetRunCaseFlag(self, name, run, all_cases):
        if self.fail_selection and name == "LIVE":
            return 7
        for key in self.flags if all_cases else [name]:
            self.flags[key] = run
        return 0
    def RunAnalysis(self):
        self.runs += 1
        return 0
    def GetCaseStatus(self, *args):
        return (2, ["DEAD", "LIVE"], [4, 4 if self.finished else 3], 0)


def model():
    return SimpleNamespace(Analyze=Analysis(), GetModelFilename=lambda include_path=True: "C:/model.sdb")


def test_run_selected_cases_restores_flags_and_checks_completion():
    m = model()
    assert run_analysis(m, ["LIVE"]) == 0
    assert m.Analyze.flags == {"DEAD": True, "LIVE": False}
    assert m.Analyze.runs == 1


def test_unfinished_case_is_reported_even_if_run_returns_zero():
    m = model()
    m.Analyze.finished = False
    with pytest.raises(AnalysisError):
        run_analysis(m, ["LIVE"])
    assert m.Analyze.flags == {"DEAD": True, "LIVE": False}


def test_failed_case_selection_does_not_run_analysis():
    m = model()
    m.Analyze.fail_selection = True
    with pytest.raises(AnalysisError) as err:
        run_analysis(m, ["LIVE"])
    assert err.value.details["return_code"] == 7
    assert err.value.details["state_restored"] is False
    assert "restore" in err.value.details["restoration_error"]
    assert m.Analyze.runs == 0


def test_unsaved_model_does_not_run():
    m = model()
    m.GetModelFilename = lambda *args: ""
    with pytest.raises(AnalysisError):
        run_analysis(m)
    assert m.Analyze.runs == 0


def test_application_calculate_uses_the_same_checked_path():
    m = model()
    app = object.__new__(Application)
    app._model = m
    assert app.calculate(case_names=["LIVE"]) == 0
    assert m.Analyze.flags == {"DEAD": True, "LIVE": False}
