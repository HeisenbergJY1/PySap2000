
import pytest as _pytest
_pytest.importorskip('examples.count_selected_frame_sections', reason="Optional workstation example is not included in this checkout")

# -*- coding: utf-8 -*-
import importlib.util
from pathlib import Path


def _load_example_module():
    module_path = (
        Path(__file__).resolve().parents[1]
        / "examples"
        / "count_selected_frame_sections.py"
    )
    spec = importlib.util.spec_from_file_location(
        "count_selected_frame_sections", module_path
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_formats_section_counts_by_numeric_section_size():
    module = _load_example_module()
    summary = {
        "frames": [],
        "frame_count": 0,
        "section_type_count": 6,
        "section_counts": {
            "P800X20": 53,
            "P325X12": 28,
            "B1000X300X12X16": 685,
            "P508x16": 38,
            "P508x12": 26,
            "P377X10": 16,
        },
        "unassigned_frames": [],
    }

    output = module.format_selected_frame_section_usage(summary)

    count_lines = [
        line
        for line in output.splitlines()
        if line.strip().startswith(("P", "B"))
    ]
    assert count_lines == [
        "  P:",
        "    P325X12: 28",
        "    P377X10: 16",
        "    P508x12: 26",
        "    P508x16: 38",
        "    P800X20: 53",
        "  B:",
        "    B1000X300X12X16: 685",
    ]
