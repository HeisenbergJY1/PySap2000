from __future__ import annotations

import pytest as _pytest
_pytest.importorskip('examples.export_wgz_frame_table_to_autocad', reason="Optional workstation example is not included in this checkout")


import importlib.util
from pathlib import Path
import pytest

pytest.importorskip("win32com.client", reason="AutoCAD example tests need pywin32")


def _load_module():
    root = Path(__file__).resolve().parents[1]
    script_path = root / "examples" / "export_wgz_frame_table_to_autocad.py"
    spec = importlib.util.spec_from_file_location("wgz_frame_table_export", script_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_build_table_rows_sorts_and_classifies_frames():
    module = _load_module()

    rows = module.build_table_rows(
        [
            {"frame": "WGZ-10", "section": "BOX400", "i_hinged": False, "j_hinged": False},
            {"frame": "WGZ-2", "section": "BOX300", "i_hinged": True, "j_hinged": True},
            {"frame": "WGZ-1", "section": "BOX200", "i_hinged": True, "j_hinged": False},
        ]
    )

    assert [row["屋盖柱编号"] for row in rows] == ["WGZ-1", "WGZ-2", "WGZ-10"]
    assert rows[0]["柱类型"] == "上端铰接柱"
    assert rows[0]["上节点类型"] == "类型1"
    assert rows[0]["下节点类型"] == "节点类型2"
    assert rows[1]["柱类型"] == "摇摆柱"
    assert rows[1]["上节点类型"] == "类型2"
    assert rows[1]["下节点类型"] == "节点类型2"
    assert rows[2]["柱类型"] == "上端铰接柱"
    assert rows[2]["上节点类型"] == "类型5"
    assert rows[2]["下节点类型"] == "节点类型1"


def test_compute_column_widths_respects_widest_content():
    module = _load_module()

    rows = [
        {
            "屋盖柱编号": "WGZ-1",
            "柱类型": "上端铰接柱",
            "截面": "BOX200X200X12",
            "上节点类型": "类型1",
            "下节点类型": "节点类型2",
        }
    ]
    headers = ["屋盖柱编号", "柱类型", "截面", "上节点类型", "下节点类型"]

    widths = module.compute_column_widths(headers, rows, text_height=80.0)

    assert len(widths) == len(headers)
    assert widths[2] > widths[1]
    assert all(width > 0 for width in widths)


def test_compute_cell_center_returns_geometric_center():
    module = _load_module()

    center_x, center_y = module.compute_cell_center(
        cell_left=100.0,
        cell_top=500.0,
        cell_width=260.0,
        row_height=140.0,
    )

    assert center_x == 230.0
    assert center_y == 430.0
