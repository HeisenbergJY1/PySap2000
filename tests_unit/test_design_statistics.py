import pytest

from PySap2000.design.data_classes import SteelSummaryResult
from PySap2000.design.enums import RatioType
from PySap2000.statistics.design import filter_steel_ratios, summarize_steel_ratios


def steel(ratio):
    return SteelSummaryResult("F", ratio, RatioType.PMM, 0.25, "ULS")


def test_control_keeps_original_row_invalid_values_are_not_zero_or_failures():
    rows = [steel(v) for v in (0, 0.5, 0.8, 0.9, 1, 1.01, -1, None, True, float("inf"), float("nan"))]
    stats = summarize_steel_ratios(iter(rows))
    assert list(stats.histogram.values()) == [1, 1, 1, 2, 1]
    assert stats.control is rows[5] and stats.invalid_count == 5 and stats.valid_count == 6
    assert stats.control.ratio_type_name == "PMM" and stats.control.location == 0.25
    assert filter_steel_ratios(rows, minimum=0.9, maximum=1) == rows[3:5]
    assert filter_steel_ratios(rows, maximum=0) == [rows[0]]
    assert summarize_steel_ratios(rows[-4:]).control is None


@pytest.mark.parametrize("bounds", [(-1, 0), (True, 1), (2, 1), (None, float("nan"))])
def test_bad_bounds_rejected_even_with_no_rows(bounds):
    with pytest.raises(ValueError):
        filter_steel_ratios([], minimum=bounds[0], maximum=bounds[1])
