from __future__ import annotations

import pytest as _pytest
_pytest.importorskip('examples.extract_wgz_frame_force_envelopes', reason="Optional workstation example is not included in this checkout")


from contextlib import contextmanager
from pathlib import Path

import pytest

from PySap2000.results.data_classes import FrameForceResult


class FakeModel:
    def __init__(self, present_units=6, frame_points=None):
        self.present_units = present_units
        self.set_units_calls = []
        self.FrameObj = FakeFrameObj(frame_points or {
            "WGZ-1": ("N1", "N2", 0),
            "WGZ-2": ("N3", "N4", 0),
        })

    def GetPresentUnits(self):
        return self.present_units

    def SetPresentUnits(self, units):
        self.set_units_calls.append(int(units))
        self.present_units = int(units)
        return 0


class FakeFrameObj:
    def __init__(self, frame_points):
        self.frame_points = frame_points

    def GetPoints(self, frame_name, *args):
        return self.frame_points[frame_name]


def _row(frame, combo="COMB1", sta=0.0, p=0.0, v2=0.0, v3=0.0, m2=0.0, m3=0.0):
    return FrameForceResult(
        obj=frame,
        obj_sta=sta,
        elm=f"{frame}-Elm",
        elm_sta=sta,
        load_case=combo,
        step_type="Max",
        step_num=0.0,
        p=p,
        v2=v2,
        v3=v3,
        m2=m2,
        m3=m3,
    )


def _patch_sap_dependencies(monkeypatch, script, frames, combos, rows_by_combo):
    class FakeGroup:
        def __init__(self, name):
            self.name = name

        def get_frames(self, model):
            assert self.name == "WGZ"
            return list(frames)

    selections = []

    @contextmanager
    def fake_result_output_selection(model, load_combos=None, multi_valued_combo_option=None):
        selections.append((tuple(load_combos or []), multi_valued_combo_option))
        yield

    def fake_get_frame_force(model, name, item_type):
        assert name == "WGZ"
        assert item_type == script.ItemTypeElm.GROUP_ELM
        selected_combos = selections[-1][0]
        rows = []
        for combo in selected_combos:
            rows.extend(rows_by_combo.get(combo, []))
        return rows

    monkeypatch.setattr(script, "Group", FakeGroup)
    monkeypatch.setattr(script, "get_combo_name_list", lambda model: list(combos))
    monkeypatch.setattr(script, "result_output_selection", fake_result_output_selection)
    monkeypatch.setattr(script, "get_frame_force", fake_get_frame_force)
    return selections


def test_collect_exports_all_combos_and_summarizes_frames(monkeypatch):
    import examples.extract_wgz_frame_force_envelopes as script

    frames = ["WGZ-1", "WGZ-2"]
    combos = ["COMB1", "COMB2"]
    rows_by_combo = {
        "COMB1": [
            _row("WGZ-1", "COMB1", sta=0.0, p=10.0, v2=-4.0, v3=3.0, m2=6.0, m3=-7.0),
            _row("WGZ-1", "COMB1", sta=0.5, p=100.0, v2=50.0, v3=40.0, m2=777.0, m3=999.0),
            _row("WGZ-1", "COMB1", sta=1.0, p=-20.0, v2=8.0, v3=-9.0, m2=-2.0, m3=11.0),
            _row("WGZ-2", "COMB1", sta=0.0, p=5.0, v2=1.0, v3=2.0, m2=3.0, m3=4.0),
            _row("WGZ-2", "COMB1", sta=2.0, p=-5.0, v2=-1.0, v3=-2.0, m2=-3.0, m3=-4.0),
        ],
        "COMB2": [
            _row("WGZ-1", "COMB2", sta=0.0, p=12.0, v2=-6.0, v3=4.0, m2=7.0, m3=-8.0),
            _row("WGZ-1", "COMB2", sta=1.0, p=-25.0, v2=9.0, v3=-10.0, m2=-3.0, m3=12.0),
        ],
    }
    selections = _patch_sap_dependencies(monkeypatch, script, frames, combos, rows_by_combo)

    export = script.collect_group_frame_force_envelopes(
        FakeModel(),
        group_name="WGZ",
        unit="current",
    )

    assert selections == [(("COMB1", "COMB2"), 1)]
    assert export.frames == frames
    assert export.combos == combos
    assert len(export.rows) == 4

    i_row = next(row for row in export.rows if row.frame == "WGZ-1" and row.end == "I")
    assert i_row.point == "N1"
    assert i_row.p_max == 12.0
    assert i_row.p_max_combo == "COMB2"
    assert i_row.m3_max == -7.0
    assert i_row.m3_min == -8.0
    assert i_row.force_unit == "kN"
    assert i_row.moment_unit == "kN-m"

    j_row = next(row for row in export.rows if row.frame == "WGZ-1" and row.end == "J")
    assert j_row.point == "N2"
    assert j_row.p_min == -25.0
    assert j_row.p_min_combo == "COMB2"
    assert j_row.v3_min == -10.0
    assert j_row.m3_max == 12.0
    assert not any("station" in header for header in script.ENVELOPE_HEADERS)


def test_collect_accepts_any_group_frame_count(monkeypatch):
    import examples.extract_wgz_frame_force_envelopes as script

    _patch_sap_dependencies(
        monkeypatch,
        script,
        ["WGZ-1", "WGZ-2"],
        ["COMB1"],
        {
            "COMB1": [
                _row("WGZ-1", "COMB1", sta=0.0, p=1.0),
                _row("WGZ-1", "COMB1", sta=1.0, p=1.5),
                _row("WGZ-2", "COMB1", sta=0.0, p=2.0),
                _row("WGZ-2", "COMB1", sta=1.0, p=2.5),
            ]
        },
    )

    export = script.collect_group_frame_force_envelopes(FakeModel(), unit="current")

    assert export.frames == ["WGZ-1", "WGZ-2"]
    assert len(export.rows) == 4
    assert not any("expected" in warning for warning in export.warnings)


def test_collect_switches_to_requested_units_and_restores_original(monkeypatch):
    import examples.extract_wgz_frame_force_envelopes as script

    _patch_sap_dependencies(
        monkeypatch,
        script,
        ["WGZ-1"],
        ["COMB1"],
        {"COMB1": [_row("WGZ-1", "COMB1", sta=0.0, p=1.0), _row("WGZ-1", "COMB1", sta=1.0, p=2.0)]},
    )
    model = FakeModel(present_units=9)

    export = script.collect_group_frame_force_envelopes(
        model,
        unit="kn-m-c",
    )

    assert model.set_units_calls == [6, 9]
    assert export.unit_system == "kN-m-C"
    assert export.force_unit == "kN"
    assert export.moment_unit == "kN-m"


def test_write_excel_creates_expected_sheets_and_headers(tmp_path: Path):
    openpyxl = pytest.importorskip("openpyxl")
    import examples.extract_wgz_frame_force_envelopes as script

    output = tmp_path / "wgz.xlsx"
    export = script.EnvelopeExport(
        group="WGZ",
        frames=["WGZ-1"],
        combos=["COMB1"],
        components=["p", "v2", "v3", "m2", "m3"],
        ends=["I", "J"],
        include_combo_columns=True,
        rows=[
            script.FrameEnvelopeRow(
                group="WGZ",
                frame="WGZ-1",
                end="I",
                point="N1",
                force_unit="kN",
                moment_unit="kN-m",
                p_max=12.5,
                p_max_combo="COMB1",
                p_min=-8.0,
                p_min_combo="COMB1",
            )
        ],
        warnings=["sample warning"],
        unit_system="kN-m-C",
        force_unit="kN",
        moment_unit="kN-m",
        combo_option=1,
        exported_at="2026-07-03T12:00:00",
    )

    script.write_excel(output, export)

    workbook = openpyxl.load_workbook(output)
    assert workbook.sheetnames == ["Envelope", "Frames", "Meta", "Warnings"]
    assert [cell.value for cell in workbook["Envelope"][1]] == list(script.envelope_headers(export))
    assert not any("station" in str(cell.value) for cell in workbook["Envelope"][1])
    assert workbook["Envelope"]["A2"].value == "WGZ"
    assert workbook["Envelope"]["C2"].value == "I"
    assert workbook["Envelope"]["D2"].value == "N1"
    assert workbook["Envelope"]["G2"].value == 12.5
    assert workbook["Envelope"]["I2"].value == -8.0
    assert workbook["Frames"]["B2"].value == "WGZ-1"
    assert workbook["Warnings"]["A2"].value == "sample warning"


def test_write_excel_can_filter_components_ends_and_combo_columns(tmp_path: Path, monkeypatch):
    openpyxl = pytest.importorskip("openpyxl")
    import examples.extract_wgz_frame_force_envelopes as script

    _patch_sap_dependencies(
        monkeypatch,
        script,
        ["WGZ-1"],
        ["COMB1"],
        {
            "COMB1": [
                _row("WGZ-1", "COMB1", sta=0.0, p=1.0, m3=-3.0, v2=100.0),
                _row("WGZ-1", "COMB1", sta=1.0, p=2.0, m3=4.0, v2=200.0),
            ]
        },
    )

    export = script.collect_group_frame_force_envelopes(
        FakeModel(),
        components=["P", "m3"],
        ends=["i"],
        include_combo_columns=False,
        unit="current",
    )
    output = tmp_path / "filtered.xlsx"

    script.write_excel(output, export)

    workbook = openpyxl.load_workbook(output)
    headers = [cell.value for cell in workbook["Envelope"][1]]
    assert headers == [
        "group",
        "frame",
        "end",
        "point",
        "force_unit",
        "moment_unit",
        "p_max",
        "p_min",
        "m3_max",
        "m3_min",
    ]
    assert workbook["Envelope"].max_row == 2
    assert workbook["Envelope"]["C2"].value == "I"
    assert workbook["Envelope"]["G2"].value == 1.0
    assert workbook["Envelope"]["I2"].value == -3.0
    assert not any("combo" in str(header) for header in headers)
    assert not any("v2" in str(header) for header in headers)


def test_parse_args_supports_plan_options():
    import examples.extract_wgz_frame_force_envelopes as script

    args = script._parse_args(
        [
            "--group",
            "MY_GROUP",
            "--combo",
            "COMB1",
            "--combo",
            "COMB2",
            "--component",
            "P",
            "--component",
            "m3",
            "--end",
            "i",
            "--no-combo-columns",
            "--unit",
            "current",
            "--output",
            "custom.xlsx",
        ]
    )

    assert args.group == "MY_GROUP"
    assert args.combos == ["COMB1", "COMB2"]
    assert args.components == ["p", "m3"]
    assert args.ends == ["I"]
    assert args.include_combo_columns is False
    assert args.unit == "current"
    assert args.output == Path("custom.xlsx")
