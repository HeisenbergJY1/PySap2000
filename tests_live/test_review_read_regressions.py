"""Round trips for repaired read APIs in isolated, temporary SAP2000 models."""
import pytest

from PySap2000 import config
from PySap2000.com_helper import com_ret
from PySap2000.file import new_wall
from PySap2000.loads.area_load import get_area_load_wind_pressure, AreaLoadItemType
from PySap2000.results import get_assembled_joint_mass, ItemTypeElm
from PySap2000.section import FrameSection
from PySap2000.section.frame_section import FrameSectionType
from PySap2000.structure_core import Area, Cable, Frame, Material, Point


@pytest.fixture(autouse=True)
def strict_mode(monkeypatch):
    monkeypatch.setattr(config, "strict_mode", True)


@pytest.mark.parametrize("distribution", [1, 2, 3])
def test_wind_readers_keep_distribution_and_target_scope(live_model, distribution):
    m = live_model
    assert new_wall(m, 1, 1, 3., 3.) == 0
    name = m.AreaObj.GetNameList(0, [])[1][0]
    # Native setup isolates the repaired getters from the separate write wrapper.
    assert m.AreaObj.SetLoadWindPressure_1(name, "DEAD", 1, .8, distribution, 0) == 0
    assert m.SelectObj.ClearSelection() == 0
    assert m.AreaObj.SetSelected(name, True) == 0
    for target, scope in [
        (name, AreaLoadItemType.OBJECT),
        ("ALL", AreaLoadItemType.GROUP),
        ("", AreaLoadItemType.SELECTED_OBJECTS),
    ]:
        rows = get_area_load_wind_pressure(m, target, scope)
        obj_rows = Area(no=target).get_load_wind_pressure(m, scope)
        assert len(rows) == len(obj_rows) == 1
        assert (rows[0].area_name, rows[0].load_pattern) == (name, "DEAD")
        assert rows[0].cp == pytest.approx(.8)
        assert rows[0].distribution_type == distribution
        assert obj_rows[0]["distribution_type"] == distribution
        assert obj_rows[0]["cp"] == pytest.approx(.8)


def test_cable_geometry_read_keeps_all_columns_and_csys(live_app, live_model):
    m = live_model
    for name, x in [("A", 0.), ("B", 3.)]:
        assert live_app.create_object(Point(no=name, x=x, y=0., z=0.)) == 0
    assert live_app.create_object(Cable(no="C", start_point="A", end_point="B")) == 0
    assert m.CoordSys.SetCoordSys("SHIFT", 10., 20., 30., 0., 0., 0.) == 0
    for csys in ["Global", "SHIFT"]:
        raw = m.CableObj.GetCableGeometry("C", 0, [], [], [], [], [], [], csys)
        assert raw[-1] == 0 and raw[0] > 0
        geometry = Cable(no="C").get_cable_geometry(m, csys=csys)
        assert geometry.number_points == raw[0]
        for attr, column in [("x", 1), ("y", 2), ("z", 3), ("sag", 4), ("distance", 5), ("relative_distance", 6)]:
            assert getattr(geometry, attr) == pytest.approx(raw[column])
    global_geometry = Cable(no="C").get_cable_geometry(m)
    shifted = Cable(no="C").get_cable_geometry(m, csys="SHIFT")
    assert shifted.x[0] == pytest.approx(global_geometry.x[0] - 10.)


def test_assembled_mass_reads_analysed_model_and_filter(live_app, live_model, tmp_path, record_native):
    m = live_model
    assert live_app.create_object(Material(name="S", e=2e8, u=.3, w=76.98)) == 0
    assert live_app.create_object(FrameSection(name="RECT", property_type=FrameSectionType.RECTANGULAR,
                                             material="S", height=.3, width=.2)) == 0
    for name, x in [("FIX", 0.), ("TIP", 3.)]:
        assert live_app.create_object(Point(no=name, x=x, y=0., z=0.)) == 0
    assert live_app.create_object(Frame(no="F", start_point="FIX", end_point="TIP", section="RECT")) == 0
    assert com_ret(m.PointObj.SetRestraint("FIX", [True] * 6)) == 0
    assert com_ret(m.PointObj.SetMass("TIP", [10.] * 3 + [0.] * 3)) == 0
    assert com_ret(m.SourceMass.SetMassSource(
        "TEST_MASS", True, True, False, True, 0, [], [],
    )) == 0
    assigned = m.PointObj.GetMass("TIP")
    assert assigned[-1] == 0
    assert assigned[0][:3] == pytest.approx([10.] * 3)
    density = m.PropMaterial.GetWeightAndMass("S")
    assert density[-1] == 0 and density[1] > 0
    # Half the uniform frame self-mass is assembled at each end joint.
    expected_tip_mass = 10. + density[1] * (.3 * .2 * 3.) / 2.
    assert m.LoadCases.ModalEigen.SetCase("MODAL") == 0
    assert m.LoadCases.ModalEigen.SetNumberModes("MODAL", 6, 1) == 0
    assert m.File.Save(str(tmp_path / "assembled_mass.sdb")) == 0
    assert live_app.calculate(case_names=["DEAD", "MODAL"]) == 0
    for source in ["", "TEST_MASS"]:
        for target, scope in [("TIP", ItemTypeElm.OBJECT_ELM), ("ALL", ItemTypeElm.GROUP_ELM)]:
            raw = m.Results.AssembledJointMass_1(source, target, int(scope), 0, [], [], [], [], [], [], [], [])
            assert raw[-1] == 0 and raw[0] > 0
            record_native(f"assembled_mass_{source or 'all'}_{target}", raw)
            rows = get_assembled_joint_mass(m, target, scope, mass_source=source)
            assert len(rows) == raw[0]
            for index, row in enumerate(rows):
                assert (row.elm, row.mass_source) == (raw[1][index], raw[2][index])
                assert (row.u1, row.u2, row.u3, row.r1, row.r2, row.r3) == pytest.approx(
                    [raw[column][index] for column in range(3, 9)]
                )
            if source:
                assert all(row.mass_source == source for row in rows)
                tip = next(row for row in rows if row.elm == "TIP")
                assert (tip.u1, tip.u2, tip.u3) == pytest.approx([expected_tip_mass] * 3)
