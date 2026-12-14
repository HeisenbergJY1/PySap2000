"""Only use the test-owned application, temporary files and isolated models."""
import pytest

from PySap2000 import bulk
from PySap2000.frame import get_frame_modifiers, get_frame_release
from PySap2000.global_parameters import Units, UnitSystem
from PySap2000.loads import (
    get_area_load_uniform, get_frame_load_distributed, get_point_load_force,
    set_area_load_uniform, set_frame_load_distributed, set_point_load_force,
)
from PySap2000.results import get_frame_force, get_joint_displ, result_read_scope, setup
from PySap2000.section.frame_section import FrameSection, FrameSectionType
from PySap2000.structure_core import Area, Frame, Material, Point


def test_bulk_edits_loads_and_group_results_match_object_reads(live_app, live_model, tmp_path):
    m = live_model
    Units.set_present_units(m, UnitSystem.KN_M_C)
    assert live_app.create_object(Material(name="BULK_M", e=2e8, u=.3, w=76.98)) == 0
    assert live_app.create_object(FrameSection(
        name="BULK_RECT", material="BULK_M", property_type=FrameSectionType.RECTANGULAR,
        height=.3, width=.2,
    )) == 0
    assert live_app.create_objects([
        Point(no="FIX"), Point(no="TIP", x=3.),
        Frame(no="BEAM", start_point="FIX", end_point="TIP"),
    ]).success
    assert bulk.set_frame_sections(m, {"BEAM": "BULK_RECT"}).completed_objects == ("BEAM",)
    assert bulk.set_point_restraints(m, {"FIX": [True] * 6}).completed_objects == ("FIX",)
    assert bulk.read_point_restraints(m, source="table") == bulk.read_point_restraints(m)
    assert bulk.read_frame_releases(m) == {"BEAM": get_frame_release(m, "BEAM")}
    assert bulk.read_frame_modifiers(m) == {"BEAM": get_frame_modifiers(m, "BEAM")}

    assert set_point_load_force(m, "TIP", "DEAD", (0., 0., -10., 0., 0., 0.)) == 0
    assert set_frame_load_distributed(m, "BEAM", "DEAD", 2.5, 4.5) == 0
    assert bulk.read_point_loads(m, kinds="force") == get_point_load_force(m, "TIP")
    assert bulk.read_frame_loads(m, kinds="distributed") == get_frame_load_distributed(m, "BEAM")

    assert m.File.Save(str(tmp_path / "bulk.sdb")) == 0
    assert live_app.calculate(case_names=["DEAD"]) == 0
    before = setup.get_output_selection_state(m)
    rows = bulk.read_results(m, points="TIP", frames="BEAM", load_cases="DEAD")
    assert setup.get_output_selection_state(m) == before
    assert rows.point_displacements[0].u3 < 0
    assert len(rows.frame_forces) >= 2
    with result_read_scope(m, load_cases=["DEAD"]):
        assert rows.point_displacements == get_joint_displ(m, "TIP")
        assert rows.frame_forces == get_frame_force(m, "BEAM")
    assert Units.get_present_units(m) == UnitSystem.KN_M_C


def test_bulk_area_uniform_group_matches_object(live_app, live_model):
    m = live_model
    Units.set_present_units(m, UnitSystem.KN_M_C)
    assert live_app.create_objects([
        Point(no="A"), Point(no="B", x=3.), Point(no="C", x=3., y=2.), Point(no="D", y=2.),
        Area(no="SLAB", points=list("ABCD")),
    ]).success
    assert set_area_load_uniform(m, "SLAB", "DEAD", 3.5) == 0
    rows = bulk.read_area_loads(m, kinds="uniform")
    assert rows == get_area_load_uniform(m, "SLAB")
    assert rows[0].value == pytest.approx(3.5)
