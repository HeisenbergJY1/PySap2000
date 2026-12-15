"""Only run against the test-owned SAP2000 instance and temporary models."""
from PySap2000 import bulk, comparison
from PySap2000.loading import get_modal_definition
from PySap2000.results import get_joint_react, result_read_scope, setup
from PySap2000.structure_core import Point, Frame, Area, Material
from PySap2000.section.frame_section import FrameSection, FrameSectionType


def test_modal_inputs_change_mixed_case_fingerprint(live_model):
    m = live_model
    eigen, ritz = m.LoadCases.ModalEigen, m.LoadCases.ModalRitz
    assert eigen.SetCase("E") == ritz.SetCase("R") == 0
    assert eigen.SetLoads("E", 1, ["Accel"], ["UX"], [95.], [True])[-1] == 0
    assert ritz.SetLoads("R", 1, ["Accel"], ["UY"], [3], [95.])[-1] == 0
    assert get_modal_definition(m, "E").loads[0].static_correction is True
    assert get_modal_definition(m, "R").loads[0].max_cycles == 3

    def sample():
        return comparison.capture_fingerprint(m, domains=["load_cases"], cases=["DEAD", "E", "R"])

    initial = sample()
    assert eigen.SetNumberModes("E", 6, 1) == 0
    second = sample()
    assert initial["digest"] != second["digest"]
    assert ritz.SetLoads("R", 1, ["Accel"], ["UY"], [4], [95.])[-1] == 0
    assert second["digest"] != sample()["digest"]


def test_verified_geometry_and_reactions(live_app, live_model, tmp_path):
    m = live_model
    assert live_app.create_object(Material(name="MAT", e=2e8, u=.3, w=76.98)) == 0
    assert live_app.create_object(FrameSection(
        name="RECT", material="MAT", property_type=FrameSectionType.RECTANGULAR, height=.3, width=.2,
    )) == 0
    report = live_app.create_objects([
        Point(no="FIX"), Point(no="TIP", x=3.),
        Frame(no="BEAM", start_point="FIX", end_point="TIP", section="RECT"),
    ], verify=True)
    assert report.created == 3 and all(row.verification_status == "verified" for row in report.items)
    assert bulk.set_point_restraints(m, {"FIX": [True] * 6}).success
    assert bulk.set_point_load_forces(m, {"TIP": [0., 0., -10., 0., 0., 0.]}, "DEAD").success
    assert m.File.Save(str(tmp_path / "reactions.sdb")) == 0
    assert live_app.calculate(case_names=["DEAD"]) == 0
    state, option = setup.get_output_selection_state(m), setup.get_option_nl_static(m)
    rows = bulk.read_joint_reactions(m, names=["FIX"], load_cases=["DEAD"])
    with result_read_scope(m, load_cases=["DEAD"], nl_static_option=2):
        assert setup.get_option_nl_static(m) == 2
        assert rows and rows == get_joint_react(m, "FIX")
        with result_read_scope(m, nl_static_option=3):
            assert setup.get_option_nl_static(m) == 3
        assert setup.get_option_nl_static(m) == 2
    assert setup.get_output_selection_state(m) == state and setup.get_option_nl_static(m) == option


def test_verified_coordinate_geometry(live_app, live_model):
    report = live_app.create_objects([
        Frame(no="F", start_x=0., start_y=0., start_z=0., end_x=4., end_y=0., end_z=0.),
        Area(no="A", x_coords=[0., 4., 4., 0.], y_coords=[0., 0., 3., 3.], z_coords=[0.] * 4),
    ], verify=True)
    assert report.created == 2, report.to_dict()
    assert len(report.items[1].actual_points) == 4
