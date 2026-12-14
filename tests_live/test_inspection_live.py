"""Use only the owned SAP2000 instance supplied by tests_live/conftest.py."""

import pytest

from PySap2000.area import get_area_auto_mesh, get_area_thickness
from PySap2000.com_helper import com_ret
from PySap2000.comparison import capture_snapshot, compare_snapshots
from PySap2000.global_parameters import Units, UnitSystem
from PySap2000.inspection import Check, ModelInspector, reads
from PySap2000.inspection.members import (
    read_frame_info,
    read_frame_section,
    read_frame_type,
    read_frames,
)
from PySap2000.loading.load_case import LoadCase
from PySap2000.loading.load_combination import (
    ComboCaseType,
    add_combo,
    get_combo_case_count,
    get_combo_note,
    get_combo_type,
    set_combo_case_list,
)
from PySap2000.structure_core import Area, Cable, Frame, Link, Point


def test_live_model_inspection_is_read_only(live_app, live_model):
    m = live_model

    assert Units.set_present_units(m, UnitSystem.KN_M_C) == 0
    objects = [
        Point(no="A"),
        Point(no="B", x=3.0),
        Point(no="C", x=3.0, y=2.0),
        Point(no="D", y=2.0),
        Point(no="I", x=5.0),
        Frame(no="F", start_point="A", end_point="B"),
        Cable(no="CB", start_point="C", end_point="D"),
        Link(no="L", start_point="B", end_point="C"),
        Area(no="S", points=["A", "B", "C", "D"]),
    ]
    assert live_app.create_objects(objects).success
    assert m.GroupDef.SetGroup("Inspect") == 0
    assert m.FrameObj.SetGroupAssign("F", "Inspect") == 0
    assert m.SelectObj.ClearSelection() == 0
    assert not reads.read_scope_members(m)
    assert add_combo(m, "COMB") == 0
    assert com_ret(set_combo_case_list(m, "COMB", ComboCaseType.LOAD_CASE, "DEAD", 1.25)) == 0
    assert m.PointObj.SetSelected("I", True) == 0
    assert get_combo_case_count(m, "COMB") == 1
    assert get_combo_type(m, "COMB").value == 0 and isinstance(get_combo_note(m, "COMB"), str)
    assert get_area_auto_mesh(m, "S") is not None and get_area_thickness(m, "S") is not None
    assert read_frame_type(m, "F").casefold() == "straight"
    assert read_frame_info(m, "F").length == pytest.approx(3.0)
    assert read_frames(m)[0].length == pytest.approx(3.0)
    cases = set(LoadCase.get_name_list(m))
    assert LoadCase.get_by_name(m, "DEAD").case_type.name == "LINEAR_STATIC"
    flags, status = reads.read_run_flags(m, cases), reads.read_case_status(m, cases)
    selection = reads.read_scope_members(m)
    assert selection == (("point", "I"),)
    assert reads.read_frame_releases(m, "F") == ((False,) * 6, (False,) * 6)
    assert reads.read_assignment(m, "frame", "F")[0]
    assert reads.read_case_loads(m, "DEAD") and reads.read_self_weight(m, "DEAD") == 1
    (member,) = reads.read_combo_members(m, "COMB")
    assert (member.case_name, member.mode_number, member.scale_factor) == ("DEAD", 0, 1.25)
    (area_prop,) = reads.read_assignment(m, "area", "S")
    material, dimensions = reads.read_section(m, "area", area_prop)
    assert dimensions and reads.read_material_properties(m, material)["elastic_modulus"] > 0
    frame_section = reads.read_assignment(m, "frame", "F")[0]
    assert read_frame_section(m, frame_section).weight_per_meter is None
    mass = read_frame_section(m, frame_section, calculate_weight=True).weight_per_meter
    assert mass is not None and mass > 0
    snapshot = capture_snapshot(m)
    assert snapshot["counts"]["frame"] == 1 and snapshot["counts"]["area"] == 1
    inspector = ModelInspector(m)
    definitions = inspector.inspect(
        [
            Check.FRAME_ASSIGNMENTS,
            Check.AREA_ASSIGNMENTS,
            Check.COMBINATION_REFERENCES,
            Check.MULTIPLE_SELF_WEIGHT_PATTERNS,
            Check.NO_ENABLED_CASES,
        ]
    )
    assert not definitions.partial and not any(a.findings for a in definitions.checks.values()), definitions
    result = inspector.inspect(min_frame_length_mm=3100)
    assert not result.partial, {k.value: a.gaps for k, a in result.checks.items() if not a.complete}
    assert result.checks[Check.ISOLATED_POINTS].findings[0].object_names == ("I",)
    assert result.checks[Check.SHORT_FRAMES].findings[0].evidence["length_mm"] == pytest.approx(3000)
    assert ModelInspector(m, scope="selection").find_isolated_points().findings[0].object_names == ("I",)
    assert not ModelInspector(m, scope="group", group="Inspect").find_isolated_points().findings
    assert Units.get_present_units(m) == UnitSystem.KN_M_C
    assert reads.read_scope_members(m) == selection
    assert reads.read_run_flags(m, cases) == flags and reads.read_case_status(m, cases) == status
    assert Units.set_present_units(m, UnitSystem.LB_FT_F) == 0
    assert read_frame_section(m, frame_section, calculate_weight=True).weight_per_meter == pytest.approx(mass)
    other = capture_snapshot(m)
    assert not compare_snapshots(snapshot, other).changes
    assert reads.read_scope_members(m) == selection
    a = inspector.find_short_frames(min_length_mm=3100)
    assert a.findings[0].evidence["length_mm"] == pytest.approx(3000)
    assert Units.get_present_units(m) == UnitSystem.LB_FT_F
