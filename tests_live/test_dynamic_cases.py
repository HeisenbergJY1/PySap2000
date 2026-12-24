"""Owned SAP2000 process, temporary files, no attachment to desktop models."""

import pytest

from PySap2000 import bulk, loading, results
from PySap2000.analyze import run_analysis
from PySap2000.com_helper import com_ret
from PySap2000.global_parameters import Units, UnitSystem
from PySap2000.loading.functions import set_func_th_user, set_func_rs_user
from PySap2000.section import FrameSection, FrameSectionType
from PySap2000.structure_core import Area, Frame, Material, Point


def _ok(reply):
    assert com_ret(reply) == 0, reply


def test_history_and_spectrum_definitions(live_app, live_model, tmp_path):
    m = live_model
    assert Units.set_present_units(m, UnitSystem.N_M_C) == 0
    assert live_app.create_objects(
        [
            Material(name="SM", e=2e11, u=0.3, a=1.2e-5, m=7850.0),
            FrameSection(
                name="REC", material="SM", property_type=FrameSectionType.RECTANGULAR, height=0.3, width=0.2
            ),
            Point(no="ROOT"),
            Point(no="TIP", x=3.0),
            Frame(no="B", section="REC", start_point="ROOT", end_point="TIP"),
        ]
    ).success
    assert bulk.set_point_restraints(m, {"ROOT": [True] * 6}).success
    _ok(m.LoadPatterns.Add("QA", 8, 0.0, True))
    _ok(m.PointObj.SetLoadForce("TIP", "QA", [0.0, 0.0, -1000.0, 0.0, 0.0, 0.0]))
    _ok(m.SourceMass.SetMassSource("MS", True, True, False, True, 0, [], []))
    assert loading.create_modal_eigen_case(m, "EIG") == 0
    _ok(m.LoadCases.ModalEigen.SetNumberModes("EIG", 3, 3))
    _ok(set_func_th_user(m, "Pulse", [0.0, 0.02, 0.04, 0.06, 0.1], [0.0, 1.0, 0.0, -1.0, 0.0]))
    _ok(set_func_rs_user(m, "Spectrum", [0.0, 0.1, 1.0, 5.0], [1.0, 2.0, 1.0, 0.5]))
    assert loading.create_response_spectrum_case(m, "RS") == 0
    rs = m.LoadCases.ResponseSpectrum
    _ok(rs.SetModalCase("RS", "EIG"))
    _ok(rs.SetLoads("RS", 2, ["U3", "R1"], ["Spectrum"] * 2, [9.81, 2.0], ["Global"] * 2, [0.0, 0.0]))
    _ok(rs.SetDampInterpolated("RS", 5, 2, [1.0, 5.0], [0.05, 0.02]))
    _ok(rs.SetDampOverrides("RS", 1, [2], [0.03]))
    definition = loading.get_response_spectrum_definition(m, "RS")
    assert definition.damping.points == ((1.0, 0.05), (5.0, 0.02))
    assert definition.damping.overrides == ((2, 0.03),)
    assert definition.modal_case == "EIG" and definition.direction_combination.name == "SRSS"
    assert definition.modal_combination.name == "CQC" and definition.duration_s is None
    assert [x.scale_factor for x in definition.loads] == pytest.approx([9.81, 2.0])
    assert Units.set_present_units(m, UnitSystem.N_MM_C) == 0
    mm = loading.get_response_spectrum_definition(m, "RS")
    assert [x.scale_factor for x in mm.loads] == pytest.approx([9810.0, 2.0])
    assert [x.scale_unit for x in mm.loads] == ["length/s^2", "dimensionless"]
    assert Units.set_present_units(m, UnitSystem.N_M_C) == 0
    cases = {
        "MH": m.LoadCases.ModHistLinear,
        "MNH": m.LoadCases.ModHistNonlinear,
        "DH": m.LoadCases.DirHistLinear,
        "DNH": m.LoadCases.DirHistNonlinear,
    }
    for i, (name, api) in enumerate(cases.items(), 5):
        _ok(api.SetCase(name))
        if name.startswith("M"):
            _ok(api.SetModalCase(name, "EIG"))
        _ok(api.SetTimeStep(name, 50, 0.002))
        _ok(api.SetLoads(name, 1, ["Load"], ["QA"], ["Pulse"], [1.0], [1.0], [0.0], ["Global"], [0.0]))
        d = loading.get_time_history_definition(m, name)
        assert d.case_type == i and d.output_steps == 50 and d.dt_s == 0.002
        assert loading.get_time_history_step(m, name) == (50, 0.002)
        assert len(d.loads) == 1 and d.loads[0].function == "Pulse" and d.loads[0].load_name == "QA"
        assert (d.solver is not None) == ("N" in name)
        if name.startswith("M"):
            assert d.modal_case == "EIG" and d.damping.constant == 0.05
        else:
            assert d.integration is not None and d.damping.kind == 1
    assert live_app.save_model(str(tmp_path / "dynamic.sdb")) == 0
    assert run_analysis(m, ["EIG", "RS", *cases]) == 0
    original = results.get_output_selection_state(m)
    before = (
        results.get_mode_shape_range(m),
        results.get_option_modal_hist(m),
        results.get_option_direct_hist(m),
    )
    with results.result_options_scope(
        m, modal_history=2, direct_history=2, mode_shape=results.ModeRange(1, 2)
    ):
        with results.result_read_scope(m, load_cases=["EIG"]):
            assert len(results.get_mode_shape(m, "TIP", results.ItemTypeElm.OBJECT_ELM)) == 2
            with results.result_options_scope(m, mode_shape=results.ModeRange(2, 3)):
                rows = results.get_mode_shape(m, "ALL")
                assert len(rows) == 4 and {r.step_num for r in rows} == {2.0, 3.0}
            with results.result_options_scope(m, mode_shape=results.ModeRange(1, 2, True)):
                assert len(results.get_mode_shape(m, "ALL")) == 6
        for name in cases:
            with results.result_read_scope(m, load_cases=[name]):
                rows = results.get_joint_displ(m, "TIP")
                assert len(rows) == 51 and rows[-1].step_num == pytest.approx(0.1)
                assert max(abs(row.u3) for row in rows) > 0
        with results.result_read_scope(m, load_cases=["RS"]):
            assert any(abs(row.u3) > 0 for row in results.get_joint_displ(m, "TIP"))
    assert before == (
        results.get_mode_shape_range(m),
        results.get_option_modal_hist(m),
        results.get_option_direct_hist(m),
    )
    assert results.get_output_selection_state(m) == original


def test_modes_and_section_cuts_restore_after_error(live_model):
    m = live_model
    assert Units.set_present_units(m, UnitSystem.KN_M_C) == 0
    _ok(m.GroupDef.SetGroup("G"))
    _ok(m.SectCut.SetByGroup("Cut", "G", 1))
    assert "Cut" in results.get_section_cut_names(m)
    assert results.set_section_cut_selected_for_output(m, "Cut", False) == 0

    def snapshot():
        return (
            results.get_buckling_mode_range(m),
            results.get_mode_shape_range(m),
            results.get_option_nl_static(m),
            results.get_option_multi_step_static(m),
            results.get_section_cut_selected_for_output(m, "Cut"),
        )

    before = snapshot()
    with pytest.raises(RuntimeError, match="test failure"):
        with results.result_options_scope(
            m,
            mode_shape=results.ModeRange(1, 2),
            buckling_mode=results.ModeRange(1, 2),
            multi_step_static=3,
            nl_static=2,
            section_cuts=["Cut"],
        ):
            assert snapshot() == (results.ModeRange(1, 2), results.ModeRange(1, 2), 2, 3, True)
            with results.result_options_scope(m, mode_shape=results.ModeRange(1, 2, True)):
                assert results.get_mode_shape_range(m).all_modes
            raise RuntimeError("test failure")
    assert before == snapshot()


@pytest.mark.parametrize(
    "units,length,modulus,pressure",
    [(UnitSystem.KN_M_C, 1.0, 3.0e7, -5.0), (UnitSystem.N_MM_C, 1000.0, 30000.0, -0.005)],
)
def test_generated_shell_joints(live_model, live_app, tmp_path, units, length, modulus, pressure):
    m = live_model
    assert Units.set_present_units(m, units) == 0
    _ok(m.PropMaterial.SetMaterial("MAT", 2))
    _ok(m.PropMaterial.SetMPIsotropic("MAT", modulus, 0.2, 1.0e-5))
    _ok(m.PropArea.SetShell_1("S", 1, True, "MAT", 0.0, length / 10, length / 10))
    names = ["P1", "P2", "P3", "P4"]
    for name, x, y in zip(names, [0.0, length, length, 0.0], [0.0, 0.0, length, length]):
        _ok(live_app.create_object(Point(no=name, x=x, y=y, z=0.0)))
    _ok(live_app.create_object(Area(no="A", points=names, section="S")))
    assert bulk.set_point_restraints(m, {n: [True] * 6 for n in ("P1", "P4")}).success
    _ok(m.LoadPatterns.Add("P", 8, 0.0, True))
    _ok(m.AreaObj.SetAutoMesh("A", 1, 4, 4))
    _ok(m.AreaObj.SetLoadUniform("A", "P", pressure, 6, True, "Global"))
    assert live_app.save_model(str(tmp_path / "mesh.sdb")) == 0
    assert run_analysis(m, ["P"]) == 0
    with results.result_read_scope(m, load_cases=["P"]):
        ids = set(results.get_analysis_point_names(m))
        corners = results.get_area_force_shell(m, "A")
        assert len(corners) == 64 and len(ids) == 25 and {x.point_elm for x in corners} == ids
        rows = results.get_joint_displ(m, "ALL", results.ItemTypeElm.GROUP_ELM)
        for point in ids - {x.elm for x in rows}:
            rows.extend(results.get_joint_displ(m, point, results.ItemTypeElm.ELEMENT))
        assert len(rows) == 25 and {x.elm for x in rows} == ids
        assert {x.obj for x in rows if x.obj} == set(names)
        assert sum(x.obj == "" for x in rows) == 21
        assert min(x.u3 for x in rows) * 1000 / length == pytest.approx(-0.802004277, abs=1e-6)
