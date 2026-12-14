"""Opt-in tests on test-owned instances and temporary models only."""
import json

from PySap2000 import bulk
from PySap2000.analyze import get_case_status, get_run_case_flag
from PySap2000.comparison import capture_fingerprint, check_result_evidence, run_analysis_with_evidence
from PySap2000.comparison.fingerprint import DOMAINS
from PySap2000.global_parameters import Units, UnitSystem
from PySap2000.loading import LoadPattern
from PySap2000.loads import set_frame_load_distributed, set_point_load_force
from PySap2000.section import FrameSection, FrameSectionType
from PySap2000.structure_core import Material, Point, Frame


def test_scoped_inputs_and_single_dead_case(live_app, live_model, tmp_path):
    m = live_model
    assert Units.set_present_units(m, UnitSystem.N_M_C) == 0
    assert live_app.create_objects([
        Material(name="SM", e=2e11, u=.3, a=1.2e-5, m=7850.),
        FrameSection(name="REC", material="SM", property_type=FrameSectionType.RECTANGULAR,
                     height=.3, width=.2),
        Point(no="ROOT"), Point(no="TIP", x=3.),
        Frame(no="12", section="REC", start_point="ROOT", end_point="TIP"),
    ]).success
    assert bulk.set_point_restraints(m, {"ROOT": [True]*6}).success
    assert set_point_load_force(m, "TIP", "DEAD", (0., 0., -1000., 0., 0., 0.)) == 0
    assert set_frame_load_distributed(m, "12", "DEAD", 500., 600.) == 0
    # If a string were iterated, all three unintended targets would exist.
    assert live_app.create_objects([LoadPattern(name=n, add_load_case=True) for n in ("D", "E", "A")]).success
    flags = {row.name: row.run for row in get_run_case_flag(m)}
    assert {"D", "E", "A", "DEAD"} <= flags.keys()
    assert live_app.save_model(str(tmp_path / "evidence.sdb")) == 0
    before = capture_fingerprint(m, frames="12", cases="DEAD", domains=DOMAINS)
    for units in UnitSystem:
        assert Units.set_present_units(m, units) == 0
        sample = capture_fingerprint(m, frames="12", cases="DEAD", domains=DOMAINS)
        assert sample["domain_digests"] == before["domain_digests"], units.name
    assert Units.set_present_units(m, UnitSystem.KN_MM_C) == 0
    receipt = run_analysis_with_evidence(m, "DEAD", frames="12", domains=DOMAINS)
    assert {row.name: row.run for row in get_run_case_flag(m)} == flags
    assert {row.name for row in get_case_status(m) if row.is_finished} == {"DEAD"}
    assert check_result_evidence(m, json.loads(json.dumps(receipt)))["status"] == "unchanged_in_scope"
    assert m.SetModelIsLocked(False) == 0
    assert Units.set_present_units(m, UnitSystem.N_M_C) == 0
    mat = Material.get_by_name(m, "SM")
    mat.m = 8000.
    assert live_app.update_object_result(mat).verified
    assert check_result_evidence(m, receipt)["changed_domains"] == ["materials"]
    assert live_app.rename_object_result(Frame(no="12"), "F12").verified
    assert live_app.delete_object_result(Frame(no="F12")).verified
