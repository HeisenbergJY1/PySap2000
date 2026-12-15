"""New test-owned application and blank model only."""
import pytest

from PySap2000 import bulk, loads
from PySap2000.global_parameters import Units, UnitSystem
from PySap2000.structure_core import Area, Frame, Point


@pytest.fixture
def loaded_model(live_app, live_model):
    m = live_model
    assert Units.set_present_units(m, UnitSystem.KN_M_C) == 0
    assert live_app.create_objects([
        Point(no="A"), Point(no="B", x=4.), Point(no="C", x=4., y=3.), Point(no="D", y=3.),
        Frame(no="BEAM", start_point="A", end_point="B"),
        Area(no="SLAB", points=list("ABCD")),
    ]).success
    return m


def test_load_batch_append_replace_and_readback(loaded_model):
    m = loaded_model
    for assign, read, target, value, options in [
        (bulk.set_point_load_forces, loads.get_point_load_force, "B", [0, 1, -2, 0, 0, 0], {}),
        (bulk.set_point_load_displacements, loads.get_point_load_displ, "A", [0, 0, -.02, 0, 0, 0], {}),
        (bulk.set_frame_load_points, loads.get_frame_load_point, "BEAM", 5., dict(dist=.25)),
        (bulk.set_frame_load_distributed, loads.get_frame_load_distributed, "BEAM", (5., 2.),
         dict(dist1=.25, dist2=.75)),
        (bulk.set_area_load_uniform, loads.get_area_load_uniform, "SLAB", 5., {}),
        (bulk.set_area_load_surface_pressure, loads.get_area_load_surface_pressure, "SLAB", 5., dict(face=-1)),
        (bulk.set_area_load_uniform_to_frame, loads.get_area_load_uniform_to_frame, "SLAB", 5., {}),
    ]:
        for replace, count in ((False, 1), (False, 2), (True, 1)):
            report = assign(m, {target: value}, "DEAD", replace=replace, **options)
            assert report.completed_objects == (target,)
            assert len(read(m, target)) == count
    assert loads.get_frame_load_point(m, "BEAM")[0].dist == pytest.approx(1.)
    assert loads.get_frame_load_distributed(m, "BEAM")[0].dist2 == pytest.approx(3.)
    assert bulk.set_frame_load_points(m, {"BEAM": 7.}, "DEAD", rel_dist=False, dist=2.5).success
    assert bulk.set_frame_load_distributed(m, {"BEAM": 6.}, "DEAD", rel_dist=False, dist2=3.).success
    assert bulk.set_point_load_forces(m, {"B": [1.] * 6, "C": [2.] * 6}, "DEAD").completed_objects == ("B", "C")
    assert Units.get_present_units(m) == UnitSystem.KN_M_C
