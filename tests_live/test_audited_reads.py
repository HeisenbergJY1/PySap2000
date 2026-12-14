"""Validate audited read signatures on the test-owned SAP2000 instance only."""

from PySap2000.database_tables import DatabaseTables
from PySap2000.frame.group import get_frame_groups
from PySap2000.frame.hinge import FrameHinge
from PySap2000.frame.modifier import get_frame_modifiers_tuple
from PySap2000.global_parameters import Units, UnitSystem
from PySap2000.loading.functions.time_history import get_func_th_user_periodic, set_func_th_user_periodic
from PySap2000.loading.functions.response_spectrum import (
    Chinese2010SiteClass, get_func_rs_chinese_2010, set_func_rs_chinese_2010,
)
from PySap2000.results import setup
from PySap2000.structure_core import Frame, Point


def test_audited_object_and_table_reads(live_model, live_app):
    m = live_model
    Units.set_present_units(m, UnitSystem.KN_M_C)
    assert live_app.create_objects([Point(no="A"), Point(no="B", x=3),
                                    Frame(no="F", start_point="A", end_point="B")]).success
    assert len(get_frame_modifiers_tuple(m, "F")) == 8
    assert len(FrameHinge.get_from_frame(m, "F").release_i) == 6
    assert isinstance(get_frame_groups(m, "F"), list)
    assert Point(no="A").get_connectivity(m)["object_names"] == ["F"]
    assert DatabaseTables.get_fields_in_table(m, "Joint Coordinates")
    assert DatabaseTables.get_load_cases_selected(m)[1] == 0
    assert isinstance(setup.get_option_buckling_mode(m), int)
    assert len(setup.get_option_mode_shape(m)) == 2
    assert isinstance(setup.get_option_steady_state(m), int)
    assert Units.get_present_units(m) == UnitSystem.KN_M_C


def test_audited_project_fields(live_model, live_app):
    assert live_app.set_project_info("Company Name", "Read audit") == 0
    assert live_app.get_project_info()["Company Name"] == "Read audit"
    assert isinstance(live_app.get_user_comment(), str)


def test_time_history_cycles_first(live_model):
    m = live_model
    set_func_th_user_periodic(m, "PERIODIC", [0., 0.5, 1.], [0., 1., 0.], 4)
    assert get_func_th_user_periodic(m, "PERIODIC") == ([0., 0.5, 1.], [0., 1., 0.], 4)


def test_spectrum_characteristic_period(live_model):
    m = live_model
    assert set_func_rs_chinese_2010(m, "SPEC", 0.08, Chinese2010SiteClass.II, 0.35) == 0
    assert get_func_rs_chinese_2010(m, "SPEC").characteristic_period == 0.35


def test_edit_results_use_real_names(live_model, live_app):
    from PySap2000.area.local_axes import get_area_local_axes_advanced
    from PySap2000.frame.local_axes import get_frame_local_axes_advanced
    from PySap2000.edit import divide_area, divide_frame_by_ratio, join_frame
    from PySap2000.structure_core import Area

    m = live_model
    Units.set_present_units(m, UnitSystem.KN_M_C)
    assert live_app.create_objects([
        Point(no="A"), Point(no="B", x=3), Point(no="C", x=3, y=2), Point(no="D", y=2),
        Frame(no="F", start_point="A", end_point="B"), Area(no="S", points=list("ABCD")),
    ]).success
    assert get_area_local_axes_advanced(m, "S").active is False
    assert get_frame_local_axes_advanced(m, "F").active is False
    frames = divide_frame_by_ratio(m, "F", 2)
    assert len(frames) == 2
    assert join_frame(m, *frames) == m.FrameObj.GetNameList()[1][0]
    areas = divide_area(m, "S", 1, 2, 2)
    assert len(areas) == 4 and set(areas) == set(m.AreaObj.GetNameList()[1])


def test_axisymmetric_and_sd_outputs(live_model, live_app):
    import pytest
    from PySap2000.geometry import ModelExtractor
    from PySap2000.section.area_section import AreaSection, AreaSectionType
    from PySap2000.structure_core import Material

    m = live_model
    Units.set_present_units(m, UnitSystem.KN_M_C)
    assert live_app.create_object(Material(name="MAT", e=2e8, u=.3, a=1.2e-5, w=76.98)) == 0
    assert live_app.create_object(AreaSection(name="AS", prop_type=AreaSectionType.ASOLID, material="MAT",
                                              coordinate_system="Global", notes="audit", arc_angle=0.25)) == 0
    area = AreaSection.get_by_name(m, "AS")
    assert area.coordinate_system.upper() == "GLOBAL" and area.notes == "audit"
    assert (area.arc_angle, area.color) == (m.PropArea.GetAsolid("AS")[2], m.PropArea.GetAsolid("AS")[5])
    assert m.PropFrame.SetSDSection("SD", "MAT") == 0
    api = m.PropFrame.SDShape
    rec, code = api.SetSolidRect("SD", "REC", "MAT", "", 2., 3., 1., .4, 0.)
    assert code == 0
    circle, code = api.SetSolidCircle("SD", "CIR", "MAT", "", 5., 6., 1.)
    assert code == 0
    kind, data, material = ModelExtractor(m)._read_section_info("SD")
    assert (kind, material) == ("SD", "MAT")
    points = {row["shape_name"]: row["points"] for row in data["shapes"]}
    assert points[rec][0] == pytest.approx((1.8, 2.5))
    assert points[circle][0] == pytest.approx((5.5, 6.0))
    assert Units.get_present_units(m) == UnitSystem.KN_M_C
