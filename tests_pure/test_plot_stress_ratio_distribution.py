
import pytest as _pytest
_pytest.importorskip('examples.plot_stress_ratio_distribution', reason="Optional workstation example is not included in this checkout")

from pathlib import Path
from types import SimpleNamespace

from examples.plot_stress_ratio_distribution import (
    plot_stress_ratio_bar,
    plot_stress_ratio_pie,
    read_stress_ratios_from_csv,
    stress_ratios_from_records,
    summarize_stress_ratio_bins,
)


def test_sample_distribution_matches_reference_percentages():
    ratios = [0.1] * 74 + [0.62] * 3
    bins = summarize_stress_ratio_bins(ratios)

    assert [(item.label, item.count) for item in bins] == [
        ("<=0.5", 74),
        ("0.5~0.7", 3),
    ]
    assert [round(item.percent, 2) for item in bins] == [96.10, 3.90]


def test_read_stress_ratios_from_csv_uses_export_column(tmp_path: Path):
    csv_path = tmp_path / "steel_frame_design_results.csv"
    csv_path.write_text(
        "No,Unit,Stress ratio,N(kN)\n"
        "1,1,0.207633,0.0\n"
        "2,4,0.512,0.0\n",
        encoding="utf-8",
    )

    assert read_stress_ratios_from_csv(csv_path) == [0.207633, 0.512]


def test_stress_ratios_from_records_keeps_numeric_values():
    records = [
        SimpleNamespace(stress_ratio=0.207633),
        SimpleNamespace(stress_ratio="0.512"),
        SimpleNamespace(stress_ratio=""),
    ]

    assert stress_ratios_from_records(records) == [0.207633, 0.512]


def test_plot_functions_write_two_separate_images(tmp_path: Path):
    import pytest
    pytest.importorskip("matplotlib", reason="Plotting example tests need matplotlib")
    ratios = [0.1, 0.2, 0.55]
    bar_path = plot_stress_ratio_bar(ratios, tmp_path / "bar.png")
    pie_path = plot_stress_ratio_pie(ratios, tmp_path / "pie.png")

    assert bar_path == tmp_path / "bar.png"
    assert pie_path == tmp_path / "pie.png"
    assert bar_path.exists()
    assert pie_path.exists()
