"""Statistics must also work directly on SDK result records, without SAP or a host."""

import pytest

from PySap2000.results.data_classes import (
    BaseReactResult,
    BucklingFactorResult,
    ModalMassRatioResult,
    ModalPeriodResult,
)
from PySap2000.results.point_results import PointDisplacement
from PySap2000.statistics.analysis import (
    equilibrium_residuals,
    relative_translation,
    summarize_buckling,
    summarize_modes,
    translation_extrema,
)


def test_equilibrium_keeps_signed_difference_and_zero_denominator():
    row = BaseReactResult(load_case="D", fz=11, mx=-3)
    values = equilibrium_residuals(row, (0, 0, -10, 3, 0, 0), case="D", origin=(0, 0, 0))
    assert values["fz"].signed == 1 and values["fz"].relative == 0.1
    assert values["mx"].absolute == 0 and values["fx"].relative is None
    with pytest.raises(ValueError, match="origin"):
        equilibrium_residuals(row, (0,) * 6, case="D", origin=(0, 0, 1))
    row.step_type = "Max"
    with pytest.raises(ValueError):
        equilibrium_residuals(row, (0,) * 6, case="D", origin=(0, 0, 0))


def test_relative_displacement_requires_an_unambiguous_static_pair_and_common_axes():
    a = PointDisplacement(point="A", load_case="D", u1=-4)
    b = PointDisplacement(point="B", load_case="D", u1=2)
    assert translation_extrema(iter([a, b]))["u1"].abs_max is a
    assert translation_extrema([]) == {}

    def delta(rows, aligned=True):
        return relative_translation(rows, "A", "B", "u1", 300, case="D", axes_aligned=aligned)

    assert delta([b, a]) == (-6, 0.02)
    for rows in ([a], [a, b, a], [a, b, b]):
        with pytest.raises(ValueError):
            delta(rows)
    with pytest.raises(ValueError):
        delta([a, b], False)
    b.step_num = 1
    with pytest.raises(ValueError):
        delta([a, b])


def test_final_participation_is_not_a_sum_and_missing_mass_is_not_zero():
    rows = [
        ModalMassRatioResult(load_case="M", step_type="Mode", step_num=i, period=2 - i, sum_ux=0.4 * i)
        for i in (1, 2)
    ]
    info = summarize_modes(rows, case="M")
    assert info.cumulative_mass["ux"] == 0.8 and info.nonpositive_period_modes == (2,)
    assert (
        summarize_modes(
            [ModalPeriodResult(load_case="M", step_type="Mode", step_num=1, period=1)], case="M"
        ).cumulative_mass["ux"]
        is None
    )
    for wrong in ([rows[1]], [rows[0], rows[0]], list(reversed(rows))):
        with pytest.raises(ValueError):
            summarize_modes(wrong, case="M")


def test_buckling_control_preserves_sign_and_original_row():
    rows = [BucklingFactorResult(load_case="B", factor=v) for v in (-5, -1, 0, 2, 4)]
    info = summarize_buckling(iter(rows), case="B")
    assert info.smallest_positive is rows[3] and info.closest_negative is rows[1]
    assert (info.positive_count, info.negative_count, info.zero_count) == (2, 2, 1)
    assert summarize_buckling([], case="B").closest_negative is None
    rows[-1].factor = float("nan")
    with pytest.raises(ValueError):
        summarize_buckling(rows, case="B")
