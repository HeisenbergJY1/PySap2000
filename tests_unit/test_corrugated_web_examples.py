"""Engineering regression tests for the corrugated-web example programs."""

from __future__ import annotations

import csv
import json
from contextlib import nullcontext
from math import sqrt
from types import SimpleNamespace

import pytest

pytest.importorskip("PySap2000.examples.Project.apply_corrugated_web_modifiers", reason="Optional project example is not included in the core library")
pytest.importorskip("PySap2000.examples.Project.check_corrugated_web_beam", reason="Optional project example is not included in the core library")


from PySap2000.examples.corrugated_web_common import (
    Corrugation, ISection, design_strengths, effective_section,
    extra_web_weight_kn_m, local_buckling, global_buckling, interaction_ratio, target_modifiers,
    resolved_segment_lengths, station_section,
)
from PySap2000.examples.Project.apply_corrugated_web_modifiers import (
    apply, apply_weight_loads, prepare, prepare_weight_loads,
)
from PySap2000.examples.Project.check_corrugated_web_beam import (
    check_station, format_console_summary, _material,
)


def test_h2000_effective_section_and_sap_shear_area():
    section = effective_section(ISection(2000, 450, 22, 10), Corrugation())
    assert section.area == 19800
    assert section.i33 == 19367594400
    assert section.as2 == pytest.approx(16141.0804, rel=1e-7)
    modifiers = target_modifiers(section, area0=39360, as20=20000,
                                  as30=12000, j0=100, i220=334288000,
                                  i330=25603870080)
    assert modifiers[0] == pytest.approx(19800 / 39360)
    assert modifiers[1] == pytest.approx(section.as2 / 20000)
    assert modifiers[5] == pytest.approx(0.7564323026)
    assert modifiers[6:] == (1.0, 1.0)


def test_extra_corrugated_web_weight_matches_report_estimate():
    section = ISection(1650,450,22,10)
    assert extra_web_weight_kn_m(section,Corrugation()) == pytest.approx(.267,rel=.002)


def test_q355_has_no_invented_code_design_strength():
    assert design_strengths("Q355B", 10) is None
    assert design_strengths("Q345", 22) == (270.0, 155.0)


def test_code_grade_suffix_preserves_thickness_dependent_design_strengths():
    assert design_strengths(" q345b ", 22) == (270.0, 155.0)
    assert design_strengths("Q345B", 10) == (275.0, 160.0)
    assert design_strengths("CUSTOM_Q345B", 10) is None


@pytest.mark.parametrize("material,thickness,fy,expected,review", [
    ("Q345B", 22, 345, (270, 155), False),
    ("Q355B", 10, 355, (355, 355 / sqrt(3)), True),
    ("CustomSteel", 10, 320, (320, 320 / sqrt(3)), True),
    ("Q345", 101, 345, (345, 345 / sqrt(3)), True),
])
def test_automatic_strengths_record_table_or_sap_fy_basis(
        material, thickness, fy, expected, review):
    from PySap2000.examples.corrugated_web_common import resolve_design_strengths
    strength = resolve_design_strengths(material, thickness, fy=fy)
    assert (strength.fd, strength.fvd) == pytest.approx(expected)
    assert strength.requires_project_review is review
    if review:
        assert "SAP Fy 自动换算" in strength.basis
        assert "需项目复核" in strength.basis
    else:
        assert "4.3.5" in strength.basis
        assert str(thickness) in strength.basis


@pytest.mark.parametrize("thickness,fy", [
    (0, 355), (-1, 355), (float("nan"), 355),
    (10, 0), (10, -1), (10, float("inf")), (10, float("nan")),
])
def test_automatic_strengths_reject_invalid_inputs(thickness, fy):
    from PySap2000.examples.corrugated_web_common import resolve_design_strengths
    with pytest.raises(ValueError):
        resolve_design_strengths("Q345", thickness, fy=fy)


def test_buckling_and_interaction_domain():
    section = effective_section(ISection(2000, 450, 22, 10), Corrugation())
    local = local_buckling(section, e=206000, nu=.3, fvd=160)
    global_ = global_buckling(section, e=206000, nu=.3, fvd=160)
    assert local > 0 and global_ > 0
    assert interaction_ratio(160, local, global_) == pytest.approx(
        160 * ((1/local)**4 + (1/global_)**4)**.25
    )
    with pytest.raises(ValueError, match="domain"):
        local_buckling(section, e=206000, nu=.3, fvd=160, flat_limit=2000)


def test_station_uses_simultaneous_forces_and_reports_unchecked_torsion():
    section = effective_section(ISection(2000, 450, 22, 10), Corrugation())
    row = SimpleNamespace(obj="B1", obj_sta=10.0, load_case="ULT",
                          step_type="", step_num=0, p=100, v2=300,
                          m2=0, m3=200000, t=5, v3=0)
    result = check_station(row, section, fy=355, e=206000, nu=.3,
                           fd=270, fvd=155, gamma0=1)
    assert result["sigma_top_mpa"] == pytest.approx(100000 / section.area +
            200e6 * section.y / section.i33)
    assert result["web_strength_ratio"] == pytest.approx(300000 / (1956*10*155))
    assert "torsion" in result["unchecked"]


def test_console_summary_reports_pass_fail_unknown_and_stress():
    section = effective_section(ISection(2000, 450, 22, 10), Corrugation())

    def checked_row(frame, moment, *, fd, fvd, shear=100.0,
                    station=6000.0, combo="ULS"):
        row = SimpleNamespace(obj=frame, obj_sta=station, load_case=combo,
                              step_type="", step_num=0, p=0.0, v2=shear,
                              m2=0.0, m3=moment, t=0.0, v3=0.0)
        return check_station(row, section, fy=355, e=206000, nu=.3,
                             fd=fd, fvd=fvd)

    failed = checked_row("B1", 6_000_000, fd=270, fvd=155)
    web_control = checked_row("B1", 200_000, fd=270, fvd=155,
                              shear=1500, station=1000.0, combo="ULS_WEB")
    unknown = checked_row("B2", 200_000, fd=None, fvd=None)
    report = format_console_summary([web_control, failed, unknown])
    assert "构件 B1" in report and "构件 B2" in report
    assert "构件 B1：2 个结果站点" in report
    assert "翼缘验算不通过" in report
    assert "腹板抗剪验算通过" in report
    assert "腹板剪切屈曲验算通过" in report
    assert "翼缘验算未判定" in report
    assert "正应力" in report and "剪应力" in report and "MPa" in report
    assert "ULS" in report and "6.000 m" in report
    web_line = next(line for line in report.splitlines() if "腹板抗剪验算通过" in line)
    assert "ULS_WEB" in web_line and "1.000 m" in web_line
    assert "已检查项目结论：不满足" in report
    assert "整梁安全结论：不能判为安全" in report
    assert "整梁安全结论：尚不能判定" in report

    passed = format_console_summary([checked_row("B3", 200_000, fd=270, fvd=155)])
    assert "已检查项目结论：通过" in passed
    assert "整梁安全结论：尚不能判定" in passed


def test_sap_kn_mm_material_stresses_are_converted_to_mpa():
    model = SimpleNamespace(GetPresentUnits=lambda: 5, PropMaterial=SimpleNamespace(
        GetOSteel=lambda _: (.355,.470,.390,.517,0,1,0,0,0,0),
        GetMPIsotropic=lambda _: (206,.3,0,79.23,0)))
    assert _material(model,"Q355B")["fy_mpa"] == pytest.approx(355)
    assert _material(model,"Q355B")["e_mpa"] == pytest.approx(206000)


@pytest.mark.parametrize("fy,fu,e,nu", [
    (.355, 0, 206, .3), (.355, .470, 206, .5),
    (float("nan"), .470, 206, .3),
    (.355, .470, float("inf"), .3),
    (.355, .470, 206, float("nan")),
])
def test_sap_material_rejects_invalid_properties(fy, fu, e, nu):
    model = SimpleNamespace(GetPresentUnits=lambda: 5, PropMaterial=SimpleNamespace(
        GetOSteel=lambda _: (fy, fu, 0),
        GetMPIsotropic=lambda _: (e, nu, 0, 0, 0)))
    with pytest.raises(ValueError, match="Q355B"):
        _material(model, "Q355B")


@pytest.mark.parametrize("steel,isotropic", [
    ((.355, .470, 1), (206, .3, 0, 0, 0)),
    ((.355, .470, 0), (206, .3, 0, 0, 1)),
    ((0,), (206, .3, 0, 0, 0)),
])
def test_sap_material_rejects_failed_or_incomplete_reads(steel, isotropic):
    model = SimpleNamespace(GetPresentUnits=lambda: 5, PropMaterial=SimpleNamespace(
        GetOSteel=lambda _: steel, GetMPIsotropic=lambda _: isotropic))
    with pytest.raises(ValueError, match="Q355B"):
        _material(model, "Q355B")


def _checker_inputs(monkeypatch, override):
    from PySap2000 import frame as frame_module, results as results_module
    from PySap2000.examples.Project import check_corrugated_web_beam as checker
    reads = []
    def steel(name):
        reads.append(name)
        return (.320, .450, 0) if name == "CustomSteel" else (.355, .470, 0)
    model = SimpleNamespace(GetPresentUnits=lambda: 5,
                            GetModelFilename=lambda: "test.sdb",
                            PropMaterial=SimpleNamespace(
        GetOSteel=steel, GetMPIsotropic=lambda _: (206, .3, 0, 0, 0)))
    monkeypatch.setattr(frame_module, "get_frame_section", lambda *args: "VARIABLE")
    monkeypatch.setattr(frame_module, "get_frame_material_overwrite", lambda *args: override)
    monkeypatch.setattr(checker, "_preflight_combo_types", lambda *args: None)
    monkeypatch.setattr(checker, "section_segments", lambda *args: [("S1", "S2", 1, 1)])
    monkeypatch.setattr(checker, "frame_length_mm", lambda *args: 12000)
    monkeypatch.setattr(checker, "station_section",
                        lambda model, assigned, station, length:
                        ISection(2000, 450, 22 + station / length * 2, 10, "Q355B"))
    rows = [SimpleNamespace(obj="B1", obj_sta=station, load_case="ULS",
                            step_type="", step_num=0, p=0, v2=100,
                            m2=0, m3=200000, t=0, v3=0)
            for station in (0, 12000)]
    monkeypatch.setattr(results_module, "get_frame_force", lambda *args: rows)
    monkeypatch.setattr(results_module, "result_output_selection",
                        lambda *args, **kwargs: nullcontext())
    return checker, model, reads


@pytest.mark.parametrize("override", ["", "CustomSteel"])
def test_run_reads_actual_material_and_strengths_without_manual_arguments(
        monkeypatch, override):
    checker, model, reads = _checker_inputs(monkeypatch, override)
    records, materials = checker.run(model, ["B1"], ["ULS"],
                                     corrugation=Corrugation(), gamma0=1,
                                     prestress_shear_kn=0)
    material = override or "Q355B"
    fy, fu = (320, 450) if override else (355, 470)
    assert reads == [material]
    assert materials[material]["fu_mpa"] == pytest.approx(fu)
    for row in records:
        assert row["material"] == material
        assert row["fy_mpa"] == pytest.approx(fy)
        assert row["fu_mpa"] == pytest.approx(fu)
        assert row["e_mpa"] == pytest.approx(206000)
        assert row["nu"] == pytest.approx(.3)
        assert row["fd_mpa"] == pytest.approx(fy)
        assert row["fvd_mpa"] == pytest.approx(fy / sqrt(3))
        assert row["requires_project_review"] is True
        assert "SAP Fy 自动换算" in row["fd_basis"]
        assert "需项目复核" in row["fvd_basis"]
        assert row["checked_max_ratio"] is not None
    assert records[0]["flange_thickness_mm"] == 22
    assert records[1]["flange_thickness_mm"] == 24
    report = checker.format_console_summary(records)
    assert "Fy" in report and "Fu" in report and "206000" in report
    assert "需项目复核" in report


def test_cli_exports_all_station_materials_and_strength_bases(monkeypatch, tmp_path, capsys):
    import PySap2000
    checker, model, _ = _checker_inputs(monkeypatch, "")
    monkeypatch.setattr(PySap2000, "Application", lambda: nullcontext(SimpleNamespace(model=model)))
    monkeypatch.setattr(checker, "millimetre_units", lambda model: nullcontext())
    output = tmp_path / "checks.csv"
    checker.main(["--frames", "B1", "--combos", "ULS", "--output", str(output)])
    with output.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    summary = json.loads(output.with_suffix(".json").read_text(encoding="utf-8"))
    assert len(rows) == summary["stations"] == len(summary["station_checks"]) == 2
    assert summary["requires_project_review"] is True
    assert summary["materials"]["Q355B"]["fy_mpa"] == pytest.approx(355)
    assert len(rows) == len(summary["station_checks"])
    for row, station in zip(rows, summary["station_checks"]):
        for field in ("fy_mpa", "fu_mpa", "e_mpa", "nu", "fd_mpa", "fvd_mpa"):
            assert float(row[field]) == pytest.approx(station[field])
        for field in ("material", "material_source", "fd_basis", "fvd_basis"):
            assert row[field] == station[field]
        assert row["requires_project_review"] == "True"
    assert "SAP Fy 自动换算" in capsys.readouterr().out


def test_checker_cli_uses_and_exports_custom_wave_geometry(monkeypatch, tmp_path, capsys):
    import PySap2000

    checker, model, _ = _checker_inputs(monkeypatch, "")
    monkeypatch.setattr(PySap2000, "Application", lambda: nullcontext(SimpleNamespace(model=model)))
    monkeypatch.setattr(checker, "millimetre_units", lambda model: nullcontext())
    seen = []
    original_run = checker.run

    def run(*args, **kwargs):
        seen.append(kwargs["corrugation"])
        return original_run(*args, **kwargs)

    monkeypatch.setattr(checker, "run", run)
    output = tmp_path / "custom_wave.csv"
    checker.main(["--frames", "B1", "--combos", "ULS", "--aw", "450", "--bw", "300",
                  "--cw", "500", "--output", str(output)])
    assert seen[0].eta == pytest.approx(750 / 950)
    summary = json.loads(output.with_suffix(".json").read_text(encoding="utf-8"))
    assert summary["corrugation_mm"] == {
        "flat": 450, "slope_projection": 300, "slope_length": 500,
        "wave_height": 400, "flat_limit": 500}
    assert summary["corrugation_eta"] == pytest.approx(750 / 950)
    with output.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        assert float(row["aw_mm"]) == 450
        assert float(row["bw_mm"]) == 300
        assert float(row["cw_mm"]) == 500
        assert float(row["wave_height_mm"]) == 400
        assert float(row["local_panel_limit_mm"]) == 500
        assert float(row["corrugation_eta"]) == pytest.approx(750 / 950)
    assert "a_w=450" in capsys.readouterr().out


@pytest.mark.parametrize("units", [[6, 6], [5, 6]])
def test_material_read_stops_when_sap_units_are_wrong_or_change(units):
    codes = iter(units)
    model = SimpleNamespace(GetPresentUnits=lambda: next(codes), PropMaterial=SimpleNamespace(
        GetOSteel=lambda _: (.355, .470, 0), GetMPIsotropic=lambda _: (206, .3, 0, 0, 0)))
    with pytest.raises(RuntimeError, match="kN-mm-C"):
        _material(model, "Q355B")


@pytest.mark.parametrize("raises", [False, True])
def test_millimetre_context_switches_to_sap_code_5_and_restores_units(raises):
    from PySap2000.examples.Project.apply_corrugated_web_modifiers import millimetre_units
    state = {"units": 6, "calls": []}
    def set_units(units):
        state["calls"].append(int(units))
        state["units"] = int(units)
        return 0
    model = SimpleNamespace(GetPresentUnits=lambda: state["units"], SetPresentUnits=set_units)
    def read():
        with millimetre_units(model):
            assert model.GetPresentUnits() == 5
            if raises:
                raise ValueError("test")
    if raises:
        with pytest.raises(ValueError, match="test"):
            read()
    else:
        read()
    assert state == {"units": 6, "calls": [5, 6]}


def test_checker_help_has_no_manual_strength_arguments(capsys):
    from PySap2000.examples.Project.check_corrugated_web_beam import main
    with pytest.raises(SystemExit) as error:
        main(["--help"])
    assert error.value.code == 0
    help_text = capsys.readouterr().out
    assert "--fd" not in help_text
    assert "--fvd" not in help_text


def test_modifier_scope_defaults_to_selected_frames(monkeypatch):
    from PySap2000 import selection
    from PySap2000.examples.Project.apply_corrugated_web_modifiers import _frames
    monkeypatch.setattr(selection, "get_selected_by_type", lambda *args: ["B1", "B3"])
    assert _frames(object(), None) == ["B1", "B3"]
    assert _frames(object(), ["B2", "B2"]) == ["B2"]
    monkeypatch.setattr(selection, "get_selected_by_type", lambda *args: [])
    with pytest.raises(ValueError, match="Select frame"):
        _frames(object(), None)


def test_modifiers_copy_shared_sections_and_only_reassign_selected_frame(monkeypatch):
    from copy import deepcopy
    from PySap2000.examples.Project import apply_corrugated_web_modifiers as modifiers
    from PySap2000.section import FrameSection, FrameSectionType
    sections = {"S1": FrameSection(name="S1", property_type=FrameSectionType.I_SECTION,
                                    material="Q355B", height=2000, width=450,
                                    flange_thickness=22, web_thickness=10,
                                    bottom_flange_width=450, bottom_flange_thickness=22)}
    writes = []

    def create_section(section, model):
        writes.append(("create", section.name))
        model.sections[section.name] = deepcopy(section)
        return 0

    monkeypatch.setattr(FrameSection, "_create", create_section)
    monkeypatch.setattr(FrameSection, "get_by_name",
                        staticmethod(lambda model, name: deepcopy(model.sections[name])))
    monkeypatch.setattr(FrameSection, "get_name_list",
                        staticmethod(lambda model, *_: list(model.sections)))
    frame_sections = {"B1": "S1", "B_OTHER": "S1"}

    def set_section(frame, name, *_):
        writes.append(("assign", frame, name))
        frame_sections[frame] = name
        return 0

    model = SimpleNamespace(
        sections=sections,
        GetPresentUnits=lambda: 5,
        GetModelIsLocked=lambda: False,
        FrameObj=SimpleNamespace(GetModifiers=lambda frame, *_: ([1.0] * 8, 0),
                                 GetNameList=lambda *_: (2, list(frame_sections), 0),
                                 GetSection=lambda frame: (frame_sections[frame], "", 0),
                                 SetSection=set_section),
        PropFrame=SimpleNamespace(
            GetModifiers=lambda name, *_: (model.sections[name].modifiers, 0),
            SetModifiers=lambda name, values: (
                setattr(model.sections[name], "modifiers", list(values)) or 0)))
    model.sections["S1"].modifiers = [1.0] * 8
    properties = (28640.0, 20000.0, 9900.0, 1.0, 334000000.0, 22000000000.0)
    monkeypatch.setattr(modifiers, "_sap_properties", lambda *_: properties)
    monkeypatch.setattr(modifiers, "frame_length_mm", lambda *_: 1000.0)
    target_name = "CW_TEST_FRAME_S0"
    audit = {
        "frame_sections": {"B1": "S1"},
        "frames": [{"frame": "B1", "length_mm": 1000.0}],
        "source_sections": {"S1": modifiers._section_definition(sections["S1"])},
        "section_copies": [{"frame": "B1", "source_assignment": "S1",
                            "target_assignment": target_name,
                            "sections": [{"source": "S1", "target": target_name}],
                            "is_nonprismatic": False}],
        "sections": [{"section": "S1", "target_modifiers": [.5, .8, 1, 1, 1, .75, 1, 1],
                      "sap_original": dict(zip(("A", "As2", "As3", "J", "I22", "I33"), properties))}],
    }
    apply(model, audit)
    assert frame_sections == {"B1": target_name, "B_OTHER": "S1"}
    assert model.sections["S1"].modifiers == [1.0] * 8
    assert model.sections[target_name].modifiers == audit["sections"][0]["target_modifiers"]
    assert audit["written_sections"] == [target_name]
    assert writes == [("create", target_name), ("assign", "B1", target_name)]


def test_nonprismatic_absolute_and_proportional_segment_lengths():
    segments = [("S1", "S2", 2000.0, 2),
                ("S2", "S3", 1.0, 1),
                ("S3", "S4", 3.0, 1)]
    assert resolved_segment_lengths(segments, 10000.0) == pytest.approx([2000, 2000, 6000])
    with pytest.raises(ValueError, match="No length remains"):
        resolved_segment_lengths(segments, 2000.0)


def test_weight_load_replaces_only_selected_pattern_and_uses_each_frame_value():
    class LoadModel:
        def __init__(self):
            self.distributed = {
                "B1": [{"pattern": "WEB", "value": .0001},
                       {"pattern": "LIVE", "value": .001}],
                "B2": [],
            }
            self.point = {"B1": [{"pattern": "WEB", "value": 4.0}], "B2": []}
            self.calls = []
            self.LoadPatterns = SimpleNamespace(
                GetNameList=lambda count, names: (2, ["WEB", "LIVE"], 0))

        def GetModelIsLocked(self):
            return False

        def GetLoadDistributed(self, frame, *args):
            rows = self.distributed[frame]
            return (len(rows), tuple(frame for _ in rows),
                    tuple(row["pattern"] for row in rows), tuple(1 for _ in rows),
                    tuple("Global" for _ in rows), tuple(10 for _ in rows),
                    tuple(0.0 for _ in rows), tuple(1.0 for _ in rows),
                    tuple(0.0 for _ in rows), tuple(1000.0 for _ in rows),
                    tuple(row["value"] for row in rows),
                    tuple(row["value"] for row in rows), 0)

        def GetLoadPoint(self, frame, *args):
            rows = self.point[frame]
            return (len(rows), tuple(frame for _ in rows),
                    tuple(row["pattern"] for row in rows), tuple(1 for _ in rows),
                    tuple("Global" for _ in rows), tuple(10 for _ in rows),
                    tuple(.5 for _ in rows), tuple(500.0 for _ in rows),
                    tuple(row["value"] for row in rows), 0)

        def DeleteLoadDistributed(self, frame, pattern, item_type):
            self.calls.append(("delete_distributed", frame, pattern, item_type))
            self.distributed[frame] = [row for row in self.distributed[frame]
                                       if row["pattern"] != pattern]
            return 0

        def DeleteLoadPoint(self, frame, pattern, item_type):
            self.calls.append(("delete_point", frame, pattern, item_type))
            self.point[frame] = [row for row in self.point[frame]
                                 if row["pattern"] != pattern]
            return 0

        def SetLoadDistributed(self, frame, pattern, load_type, direction,
                               dist1, dist2, val1, val2, csys, rel_dist,
                               replace, item_type):
            self.calls.append(("set", frame, pattern, load_type, direction,
                               dist1, dist2, val1, val2, csys, rel_dist,
                               replace, item_type))
            self.distributed[frame].append({"pattern": pattern, "value": val1})
            return 0

    load_model = LoadModel()
    load_model.FrameObj = load_model
    audit = {"frames": [{"frame": "B1", "uniform_extra_weight_kn_m": .267},
                        {"frame": "B2", "uniform_extra_weight_kn_m": .408}]}
    with pytest.raises(ValueError, match="Load Pattern"):
        prepare_weight_loads(load_model, audit, "UNKNOWN")
    assert not load_model.calls
    prepare_weight_loads(load_model, audit, "WEB")
    assert len(audit["load_assignment"]["frames"][0]["existing_distributed"]) == 1
    assert len(audit["load_assignment"]["frames"][0]["existing_point"]) == 1
    apply_weight_loads(load_model, audit)
    assert load_model.calls[:2] == [
        ("delete_distributed", "B1", "WEB", 0),
        ("delete_point", "B1", "WEB", 0),
    ]
    assert load_model.calls[2][:7] == ("set", "B1", "WEB", 1, 10, 0.0, 1.0)
    assert load_model.calls[2][7:9] == pytest.approx((.000267, .000267))
    assert load_model.calls[2][9:] == ("Global", True, False, 0)
    assert load_model.calls[3][1:3] == ("B2", "WEB")
    assert load_model.calls[3][7:9] == pytest.approx((.000408, .000408))
    assert load_model.distributed["B1"][0] == {"pattern": "LIVE", "value": .001}
    assert audit["load_assignment"]["applied"] is True


def test_actual_nonprismatic_sections_drive_each_modifier_and_frame_weight(monkeypatch):
    from PySap2000.section import FrameSection, FrameSectionType
    from PySap2000 import frame as frame_module

    basics = {
        "end_low": FrameSection(property_type=FrameSectionType.I_SECTION,
                                    type_name="I", height=910.0, width=430.0,
                                    bottom_flange_width=430.0, flange_thickness=20.0,
                                    bottom_flange_thickness=20.0, web_thickness=9.0,
                                    fillet_radius=0.0, material="Q355B"),
        "middle_wide": FrameSection(property_type=FrameSectionType.I_SECTION,
                                       type_name="I", height=2140.0, width=510.0,
                                       bottom_flange_width=510.0, flange_thickness=24.0,
                                       bottom_flange_thickness=24.0, web_thickness=11.0,
                                       fillet_radius=0.0, material="Q355B"),
        "end_high": FrameSection(property_type=FrameSectionType.I_SECTION,
                                    type_name="I", height=2670.0, width=470.0,
                                    bottom_flange_width=470.0, flange_thickness=22.0,
                                    bottom_flange_thickness=22.0, web_thickness=10.0,
                                    fillet_radius=0.0, material="Q355B"),
    }
    assigned = FrameSection(property_type=FrameSectionType.VARIABLE, material="Q355B",
                               np_start_secs=["end_low", "middle_wide"],
                               np_end_secs=["middle_wide", "end_high"],
                               np_lengths=[1.0, 3.0], np_length_types=[1, 1],
                               np_num_segments=2, np_ei33=[3, 3], np_ei22=[1, 1])
    monkeypatch.setattr(FrameSection, "get_by_name", staticmethod(
        lambda model, name: basics.get(name, assigned)))
    monkeypatch.setattr(frame_module, "get_frame_section", lambda model, frame:
                        "user_variable" if frame in ("B1", "B3") else "end_low")

    def section_props(name, *args):
        sec = basics[name]
        af = sec.width * sec.flange_thickness
        hw = sec.height - 2 * sec.flange_thickness
        area = 2 * af + hw * sec.web_thickness
        i33 = sec.width * sec.height**3 / 12 - (sec.width-sec.web_thickness)*hw**3 / 12
        i22 = 2*sec.flange_thickness*sec.width**3/12 + hw*sec.web_thickness**3/12
        return (area, hw*sec.web_thickness, af, 1.0, i22, i33,
                0, 0, 0, 0, 0, 0, 0)

    model = SimpleNamespace(
        GetPresentUnits=lambda: 5,
        PropFrame=SimpleNamespace(GetSectProps=section_props,
                                  GetModifiers=lambda name, values: ([1.0]*8, 0),
                                  SetModifiers=lambda name, values: 0),
        FrameObj=SimpleNamespace(GetPoints=lambda name, *args:
                                 ("P1", "P2", 0) if name == "B1" else ("P3", "P4", 0),
                                 GetSectionNonPrismatic=lambda frame, *_: ("user_variable", 0.0, 0.0, 0),
                                 GetNameList=lambda count, names: (3, ["B1", "B2", "B3"], 0),
                                 GetModifiers=lambda name, values:
                                 ([1.0, 1.0, 1.0, 1.0, 1.0, 0.8, 1.0, 1.0], 0)
                                 if name == "B2" else ([1.0]*8, 0)),
        PointObj=SimpleNamespace(GetCoordCartesian=lambda point:
                                 ({"P1": 0.0, "P2": 12000.0,
                                   "P3": 0.0, "P4": 6000.0}[point], 0.0, 0.0, 0)),
        GetModelIsLocked=lambda: False,
    )
    audit = prepare(model, ["B1", "B2"], Corrugation())
    rows = {row["section"]: row for row in audit["sections"]}
    assert set(rows) == set(basics)
    assert rows["middle_wide"]["dimensions_mm"]["flange_width"] == 510.0
    assert rows["middle_wide"]["used_by_model_frames"] == ["B1", "B3"]
    assert rows["middle_wide"]["unselected_model_frames"] == ["B3"]
    assert rows["end_high"]["target_modifiers"][0] != rows["end_low"]["target_modifiers"][0]
    station = station_section(model, "user_variable", 6000.0, 12000.0)
    assert station.height == pytest.approx(2316.6666667)
    assert station.flange_width == pytest.approx(496.6666667)
    assert station.web_thickness == pytest.approx(10.6666667)
    assert audit["frames"][0]["segments"][0]["length_mm"] == pytest.approx(3000)
    assert audit["frames"][0]["segments"][1]["length_mm"] == pytest.approx(9000)
    eta = Corrugation().eta
    factor = 78.5/1e6*(1/eta-1)
    def mean_product(a, b):
        h0, h1 = (basics[n].height - 2*basics[n].flange_thickness for n in (a,b))
        t0, t1 = (basics[n].web_thickness for n in (a,b))
        return (2*h0*t0 + h0*t1 + h1*t0 + 2*h1*t1)/6
    expected = factor*(mean_product("end_low", "middle_wide")/4 +
                       3*mean_product("middle_wide", "end_high")/4)
    q_low = extra_web_weight_kn_m(ISection(910, 430, 20, 9), Corrugation())
    assert audit["recommended_uniform_extra_weight_kn_m"] == pytest.approx(
        (12000*expected + 6000*q_low)/18000)
    assert audit["frames"][1]["uniform_extra_weight_kn_m"] == pytest.approx(q_low)
    assert audit["frames"][1]["existing_frame_modifiers"][5] == 0.8
    with pytest.raises(ValueError, match="B2"):
        apply(model, audit)
    all_selected = prepare(model, ["B1", "B2", "B3"], Corrugation())
    with pytest.raises(ValueError, match="B2"):
        apply(model, all_selected)
