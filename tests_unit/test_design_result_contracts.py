"""All six design summary readers reject partial or failed native data."""
from dataclasses import asdict
import importlib
from types import SimpleNamespace
import pytest

pytestmark = pytest.mark.smoke
from PySap2000 import config
from PySap2000.exceptions import COMError, ResultError

STEEL_FIELDS = "frame_name ratio ratio_type location combo_name error_summary warning_summary".split()
CASES = [
    ("steel", "get_steel_summary_results", "DesignSteel", "GetSummaryResults", STEEL_FIELDS, ["F", 0.7, 1, 2.0, "C", "", "W"]),
    ("aluminum", "get_aluminum_summary_results", "DesignAluminum", "GetSummaryResults", STEEL_FIELDS, ["F", 0.7, 1, 2.0, "C", "", "W"]),
    ("cold_formed", "get_cold_formed_summary_results", "DesignColdFormed", "GetSummaryResults", STEEL_FIELDS, ["F", 0.7, 1, 2.0, "C", "", "W"]),
    ("concrete", "get_concrete_summary_results_beam", "DesignConcrete", "GetSummaryResultsBeam", "frame_name location top_combo top_area bot_combo bot_area vmajor_combo vmajor_area tl_combo tl_area tt_combo tt_area error_summary warning_summary".split(), ["F", 1., "T", 2., "B", 3., "V", 4., "L", 5., "R", 6., "", "W"]),
    ("concrete", "get_concrete_summary_results_column", "DesignConcrete", "GetSummaryResultsColumn", "frame_name design_option location pmm_combo pmm_area pmm_ratio vmajor_combo av_major vminor_combo av_minor error_summary warning_summary".split(), ["F", 1, 2., "P", 3., 0.8, "V", 4., "M", 5., "", "W"]),
    ("concrete", "get_concrete_summary_results_joint", "DesignConcrete", "GetSummaryResultsJoint", "frame_name js_ratio_major_combo js_ratio_major js_ratio_minor_combo js_ratio_minor bcc_ratio_major_combo bcc_ratio_major bcc_ratio_minor_combo bcc_ratio_minor error_summary warning_summary".split(), ["F", "A", 1., "B", 2., "C", 3., "D", 4., "", "W"]),
]


def read(case, response):
    module, name, branch, method, _, _ = case
    model = SimpleNamespace(**{branch: SimpleNamespace(**{method: lambda *args: response})})
    return getattr(importlib.import_module("PySap2000.design." + module), name)(model, "F")


@pytest.mark.parametrize("case", CASES, ids=lambda c: c[1])
def test_all_design_fields_have_native_values(case):
    *_, names, values = case
    assert asdict(read(case, [1, *[[v] for v in values], 0])[0]) == dict(zip(names, values))


@pytest.mark.parametrize("case", CASES, ids=lambda c: c[1])
def test_design_rejects_every_missing_column(case):
    for column in range(len(case[-1])):
        response = [1, *[[v] for v in case[-1]], 0]
        response[column + 1] = []
        with pytest.raises(ResultError):
            read(case, response)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c[1])
def test_design_failure_and_empty_are_distinct_regardless_of_strict_mode(case, monkeypatch):
    response = [1, *[[v] for v in case[-1]], 9]
    monkeypatch.setattr(config, "strict_mode", False)
    with pytest.raises(COMError):
        read(case, response)
    monkeypatch.setattr(config, "strict_mode", True)
    with pytest.raises(COMError):
        read(case, response)
    assert read(case, [0, *[[] for _ in case[-1]], 0]) == []

@pytest.mark.parametrize("case", CASES, ids=lambda c: c[1])
def test_design_rejects_nonfinite_values(case):
    values = list(case[-1])
    column = next(i for i, value in enumerate(values) if isinstance(value, float))
    values[column] = float("nan")
    with pytest.raises(ResultError):
        read(case, [1, *[[v] for v in values], 0])


@pytest.mark.parametrize("case", CASES, ids=lambda c: c[1])
def test_design_rejects_wrong_numeric_type(case):
    values = list(case[-1])
    column = next(i for i, value in enumerate(values) if isinstance(value, float))
    values[column] = "not a number"
    with pytest.raises(ResultError):
        read(case, [1, *[[v] for v in values], 0])


def test_design_row_with_error_does_not_pass():
    from PySap2000.design.data_classes import SteelSummaryResult
    from PySap2000.design.enums import RatioType
    row = SteelSummaryResult("F", 0.0, RatioType.NONE, 0.0, "C", error_summary="design failed")
    assert not row.passed


@pytest.mark.parametrize("case", [CASES[i] for i in (0, 1, 2, 4)], ids=lambda c: c[1])
def test_unknown_native_design_enum_does_not_become_a_default(case):
    values = list(case[-1])
    column = next(i for i, value in enumerate(values) if type(value) is int)
    for bad in (True, 1.0, 999999):
        values[column] = bad
        with pytest.raises(ResultError):
            read(case, [1, *[[v] for v in values], 0])
