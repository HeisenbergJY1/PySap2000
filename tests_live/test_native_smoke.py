"""Round trips and a numerical cantilever check in an isolated SAP2000 model."""


import pytest
from PySap2000 import file as model_file
from PySap2000.structure_core import (
    Point,
    Frame,
    Area,
    Cable,
    Link,
    Material,
    MaterialType,
)
from PySap2000.section.frame_section import FrameSection, FrameSectionType
from PySap2000.section.area_section import AreaSection
from PySap2000.loads import cable_load, point_load, frame_load
from PySap2000.results import (
    get_joint_displ,
    get_joint_react,
    get_frame_force,
    get_base_react,
    get_modal_period,
)
from PySap2000.results import setup
from PySap2000.database_tables import DatabaseTables
from PySap2000.edit import edit_frame, edit_general, edit_area


@pytest.mark.parametrize(
    "name,args,objects",
    [
        ("new_blank", (), "PointObj"),
        ("new_beam", (2, 4.0), "FrameObj"),
        ("new_2d_frame", (0, 1, 3.0, 1, 4.0), "FrameObj"),
        ("new_3d_frame", (0, 1, 3.0, 1, 4.0, 1, 5.0), "FrameObj"),
        ("new_wall", (2, 3, 6.0, 9.0), "AreaObj"),
        ("new_solid_block", (2.0, 3.0, 4.0), "SolidObj"),
    ],
)
def test_template_round_trip(live_model, record_native, name, args, objects):
    assert getattr(model_file, name)(live_model, *args) == 0
    assert live_model.GetPresentUnits() == 6
    count = getattr(live_model, objects).Count()
    assert count == 0 if name == "new_blank" else count > 0
    record_native(name, {"count": count, "units": live_model.GetPresentUnits()})
    if name == "new_wall":
        points = live_model.PointObj.GetNameList(0, [])[1]
        coordinates = [live_model.PointObj.GetCoordCartesian(p) for p in points]
        assert max(row[0] for row in coordinates) - min(
            row[0] for row in coordinates
        ) == pytest.approx(6.0)
        assert max(row[2] for row in coordinates) - min(
            row[2] for row in coordinates
        ) == pytest.approx(9.0)


def test_geometry_crud_and_load_round_trips(live_app, live_model, record_native):
    m = live_model
    assert live_app.create_object(Point(no="A", x=0, y=0, z=0)) == 0
    assert live_app.create_object(Point(no="B", x=3, y=0, z=0)) == 0
    assert live_app.create_object(Point(no="C", x=3, y=2, z=0)) == 0
    assert live_app.create_object(Point(no="D", x=0, y=2, z=0)) == 0
    assert live_app.create_object(Frame(no="F", start_point="A", end_point="B")) == 0
    assert live_app.create_object(Cable(no="CB", start_point="C", end_point="D")) == 0
    assert live_app.create_object(Link(no="LK", start_point="B", end_point="C")) == 0
    assert live_app.create_object(Area(no="S", points=["A", "B", "C", "D"])) == 0
    assert point_load.set_point_load_force(m, "B", "DEAD", [1, 2, -3, 4, 5, 6]) == 0
    raw = m.PointObj.GetLoadForce("B")
    record_native("point_load_force", raw)
    row = point_load.get_point_load_force(m, "B")[0]
    assert [row.f1, row.f2, row.f3, row.m1, row.m2, row.m3] == pytest.approx(
        [1, 2, -3, 4, 5, 6]
    )
    assert frame_load.set_frame_load_distributed(m, "F", "DEAD", 2.5, 4.5) == 0
    raw = m.FrameObj.GetLoadDistributed("F")
    record_native("frame_distributed", raw)
    row = frame_load.get_frame_load_distributed(m, "F")[0]
    assert (row.val1, row.val2, row.dist1, row.dist2) == pytest.approx(
        (2.5, 4.5, 0.0, 3.0)
    )
    for kind, value in [
        ("temperature", 12.5),
        ("strain", 0.002),
        ("deformation", 0.01),
    ]:
        assert (
            getattr(cable_load, "set_cable_load_" + kind)(m, "CB", "DEAD", value) == 0
        )
        native = getattr(m.CableObj, "GetLoad" + kind.title())("CB")
        record_native("cable_" + kind, native)
        rows = getattr(cable_load, "get_cable_load_" + kind)(m, "CB")
        assert len(rows) == 1 and rows[0].value == pytest.approx(value)
    assert live_app.delete_object(Link(no="LK")) == 0
    assert "LK" not in m.LinkObj.GetNameList(0, [])[1]


def test_result_options_and_table_options(live_model, record_native):
    m = live_model
    assert setup.set_option_buckling_mode(m, 2, 4) == 0
    assert m.Results.Setup.GetOptionBucklingMode() == [2, 4, False, 0]
    assert setup.set_option_steady_state(m, 2, 1) == 0
    assert m.Results.Setup.GetOptionSteadyState() == [2, 1, 0]
    options, code = DatabaseTables.get_table_output_options(m)
    assert code == 0 and len(options) == 18
    assert DatabaseTables.set_table_output_options(m, **options) == 0
    readback, code = DatabaseTables.get_table_output_options(m)
    assert code == 0
    normalized = {"start_mode", "end_mode", "start_buckling_mode", "end_buckling_mode"}
    assert {k: v for k, v in options.items() if k not in normalized} == {
        k: v for k, v in readback.items() if k not in normalized
    }
    record_native(
        "table_output_options", m.DatabaseTables.GetTableOutputOptionsForDisplay()
    )
    assert DatabaseTables.set_section_cuts_selected(m, []) == 0


def test_edit_round_trips(live_model, record_native):
    m = live_model
    for name, x, y in [("A", 0, 0), ("B", 4, 0), ("C", 0, 3), ("D", 4, 3)]:
        assert Point(no=name, x=x, y=y)._create(m) == 0
    assert Frame(no="F", start_point="A", end_point="B")._create(m) == 0
    names = edit_frame.divide_frame_at_distance(m, "F", 1.5)
    assert len(names) == 2
    record_native("divided_frame_names", names)
    assert m.SelectObj.ClearSelection() == 0
    assert m.PointObj.SetSelected("C", True) == 0
    before = m.PointObj.Count()
    assert edit_general.replicate_linear(m, 2, 1.0, 0.0, 0.0) == 0
    assert m.PointObj.Count() == before + 2
    assert m.SelectObj.ClearSelection() == 0
    assert m.PointObj.SetSelected("D", True) == 0
    assert edit_general.replicate_mirror(m, 1) == 0
    assert m.SelectObj.ClearSelection() == 0
    assert m.PointObj.SetSelected("D", True) == 0
    assert edit_general.replicate_radial(m, 1, 90.0, 0, 0, 0, 0, 0, 1) == 0


def test_cantilever_analysis_and_results(live_app, live_model, tmp_path, record_native):
    m = live_model
    steel = Material(
        name="TEST_STEEL", type=MaterialType.STEEL, e=2.0e8, u=0.3, a=1.2e-5, w=76.98
    )
    assert live_app.create_object(steel) == 0
    section = FrameSection(
        name="TEST_RECT",
        property_type=FrameSectionType.RECTANGULAR,
        material=steel.name,
        height=0.3,
        width=0.2,
    )
    assert live_app.create_object(section) == 0
    assert live_app.create_object(Point(no="FIX", x=0, y=0, z=0)) == 0
    assert live_app.create_object(Point(no="TIP", x=3, y=0, z=0)) == 0
    assert (
        live_app.create_object(
            Frame(no="BEAM", start_point="FIX", end_point="TIP", section=section.name)
        )
        == 0
    )
    assert m.PointObj.SetRestraint("FIX", [True] * 6)[-1] == 0
    assert m.LoadPatterns.SetSelfWTMultiplier("DEAD", 0.0) == 0
    assert point_load.set_point_load_force(m, "TIP", "DEAD", [0, 0, -10, 0, 0, 0]) == 0
    assert m.LoadCases.ModalEigen.SetCase("MODAL") == 0
    assert m.LoadCases.ModalEigen.SetNumberModes("MODAL", 6, 1) == 0
    assert model_file.save(m, str(tmp_path / "cantilever.sdb")) == 0
    assert live_app.calculate(case_names=["DEAD", "MODAL"]) == 0
    with setup.result_output_selection(m, load_cases=["DEAD"]):
        raw = m.Results.JointDispl("TIP", 0)
        record_native("joint_displ", raw)
        displacements = get_joint_displ(m, "TIP")
        reactions = get_joint_react(m, "FIX")
        forces = get_frame_force(m, "BEAM")
        base = get_base_react(m)
        record_native("joint_react", m.Results.JointReact("FIX", 0))
        record_native("frame_force", m.Results.FrameForce("BEAM", 0))
        record_native("base_react", m.Results.BaseReact())
        assert len(displacements) == 1 and displacements[0].u3 < 0
        assert reactions[0].f3 == pytest.approx(10, rel=1e-5)
        assert abs(reactions[0].m2) == pytest.approx(30, rel=1e-5)
        assert base[0].fz == pytest.approx(10, rel=1e-5)
        assert len(forces) >= 2 and max(abs(row.v2) for row in forces) == pytest.approx(
            10, rel=1e-5
        )
        # Euler-Bernoulli displacement plus Timoshenko shear deflection.
        props = m.PropFrame.GetSectProps(section.name)
        record_native("section_properties", props)
        i33 = props[5]
        shear_area = props[1]
        expected = 10 * 3**3 / (3 * 2e8 * i33) + 10 * 3 / (
            (2e8 / (2 * 1.3)) * shear_area
        )
        assert abs(displacements[0].u3) == pytest.approx(expected, rel=0.02)
    with setup.result_output_selection(m, load_cases=["MODAL"]):
        rows = get_modal_period(m)
        record_native("modal_period", m.Results.ModalPeriod())
        assert rows and all(row.period > 0 and row.frequency > 0 for row in rows)
        assert rows[0].period * rows[0].frequency == pytest.approx(1.0)
    table = DatabaseTables.get_table_for_display(m, "Joint Coordinates")
    assert table is not None and table.num_records == 2
    assert m.Results.Setup.DeselectAllCasesAndCombosForOutput() == 0
    record_native("zero_result_joint_displ", m.Results.JointDispl("TIP", 0))
    from PySap2000.exceptions import COMError
    with pytest.raises(COMError) as error:
        get_joint_displ(m, "TIP")
    assert error.value.details["native_return_code"] == 1


def test_shell_analysis_and_result_arrays(
    live_app, live_model, tmp_path, record_native
):
    from PySap2000.results.area_results import (
        get_area_force_shell,
        get_area_stress_shell,
        get_area_strain_shell,
    )

    m = live_model
    assert (
        live_app.create_object(Material(name="MAT", e=2e8, u=0.3, a=1.2e-5, w=76.98))
        == 0
    )
    assert (
        live_app.create_object(
            AreaSection(
                name="SHELL",
                material="MAT",
                membrane_thickness=0.2,
                bending_thickness=0.2,
            )
        )
        == 0
    )
    for name, x, y in [("A", 0, 0), ("B", 2, 0), ("C", 2, 2), ("D", 0, 2)]:
        assert live_app.create_object(Point(no=name, x=x, y=y)) == 0
    assert (
        live_app.create_object(
            Area(no="SLAB", points=["A", "B", "C", "D"], section="SHELL")
        )
        == 0
    )
    for name in ["A", "D"]:
        assert m.PointObj.SetRestraint(name, [True] * 6)[-1] == 0
    assert m.LoadPatterns.SetSelfWTMultiplier("DEAD", 0.0) == 0
    for name in ["B", "C"]:
        assert (
            point_load.set_point_load_force(m, name, "DEAD", [0, 0, -5, 0, 0, 0]) == 0
        )
    assert model_file.save(m, str(tmp_path / "shell.sdb")) == 0
    assert live_app.calculate(case_names=["DEAD"]) == 0
    with setup.result_output_selection(m, load_cases=["DEAD"]):
        for function, native in [
            (get_area_force_shell, "AreaForceShell"),
            (get_area_stress_shell, "AreaStressShell"),
            (get_area_strain_shell, "AreaStrainShell"),
        ]:
            rows = function(m, "SLAB")
            assert rows and all(row.obj == "SLAB" for row in rows)
            record_native(native, getattr(m.Results, native)("SLAB", 0))


def test_native_edit_operations_and_local_axes(live_model, record_native):
    from PySap2000.point.local_axes import set_point_local_axes_advanced

    m = live_model
    for name, x, y in [("A", 0, 0), ("B", 2, 0), ("C", 2, 2), ("D", 0, 2)]:
        assert Point(no=name, x=x, y=y)._create(m) == 0
    assert Area(no="QUAD", points=["A", "B", "C", "D"])._create(m) == 0
    assert m.SelectObj.ClearSelection() == 0
    assert m.AreaObj.SetSelectedEdge("QUAD", 1, True) == 0
    before = m.AreaObj.GetPoints("QUAD")[0]
    assert edit_area.add_point_to_area(m) == 0
    points = m.AreaObj.GetPoints("QUAD")[1]
    assert len(points) == before + 1
    added = next(p for p in points if p not in ["A", "B", "C", "D"])
    assert m.SelectObj.ClearSelection() == 0
    assert m.AreaObj.SetSelected("QUAD", True) == 0
    assert m.PointObj.SetSelected(added, True) == 0
    assert edit_area.remove_point_from_area(m) == 0
    assert m.AreaObj.GetPoints("QUAD")[0] == before
    result = set_point_local_axes_advanced(
        m,
        "A",
        False,
        1,
        "Global",
        (1, 2),
        ("", ""),
        (1.0, 0.0, 0.0),
        12,
        1,
        "Global",
        (2, 3),
        ("", ""),
        (0.0, 1.0, 0.0),
    )
    from PySap2000.com_helper import com_ret

    assert com_ret(result) == 0
    record_native("point_local_axes_set", result)


def test_point_extrusion(live_model, record_native):
    m = live_model
    assert Point(no="A", x=0, y=0, z=0)._create(m) == 0
    assert Material(name="EXTRUDE_MAT", e=2e8, u=0.3, a=1.2e-5)._create(m) == 0
    assert (
        FrameSection(
            name="EXTRUDE_SEC",
            property_type=FrameSectionType.RECTANGULAR,
            material="EXTRUDE_MAT",
            height=0.3,
            width=0.2,
        )._create(m)
        == 0
    )
    names = edit_general.extrude_point_to_frame_linear(
        m, 2, 0, 0, 1, names=["A"], section="EXTRUDE_SEC"
    )
    assert len(names) == 2
    assert all(m.FrameObj.GetPoints(name)[-1] == 0 for name in names)
    record_native("extruded_frame_names", names)


def test_database_edit_round_trip(live_app, live_model, record_native):
    m = live_model
    assert live_app.create_object(Point(no="DB_POINT", x=1, y=2, z=3)) == 0
    data = DatabaseTables.get_table_for_editing(m, "Joint Coordinates")
    assert data is not None
    point_column = data.field_keys.index("Joint")
    row_index = next(i for i in range(data.num_records) if data.get_row(i)[point_column] == "DB_POINT")
    assert data.set_value(row_index, "XorR", "4.5")
    assert DatabaseTables.set_table_for_editing(m, data) == 0
    result = DatabaseTables.apply_edited_tables(m)
    record_native("database_apply", result.__dict__)
    assert result.success and result.return_code == 0
    assert result.num_fatal_errors == result.num_error_msgs == 0
    assert isinstance(result.import_log, str)
    assert m.PointObj.GetCoordCartesian("DB_POINT")[0] == pytest.approx(4.5)


def test_cable_tension_analysis(live_app, live_model, tmp_path, record_native):
    from PySap2000.cable.enums import CableType
    from PySap2000.section.cable_section import CableSection
    from PySap2000.results.cable_results import CableResults
    m = live_model
    assert live_app.create_object(Material(name="CABLE_MAT", e=2e8, u=0.3)) == 0
    assert live_app.create_object(CableSection(name="CABLE_SEC", material="CABLE_MAT", area=0.01)) == 0
    assert live_app.create_object(Point(no="LEFT")) == 0
    assert live_app.create_object(Point(no="RIGHT", x=5)) == 0
    cable = Cable(no="TIE", start_point="LEFT", end_point="RIGHT", section="CABLE_SEC")
    assert live_app.create_object(cable) == 0
    assert cable.set_cable_data(m, cable_type=CableType.UNDEFORMED_LENGTH, num_segs=1, value=5.0) == 0
    assert m.PointObj.SetRestraint("LEFT", [True] * 6)[-1] == 0
    assert m.PointObj.SetRestraint("RIGHT", [False, True, True, True, True, True])[-1] == 0
    assert m.LoadPatterns.SetSelfWTMultiplier("DEAD", 0.0) == 0
    assert point_load.set_point_load_force(m, "RIGHT", "DEAD", [10, 0, 0, 0, 0, 0]) == 0
    assert m.LoadCases.StaticNonlinear.SetCase("CABLE_NL") == 0
    assert m.LoadCases.StaticNonlinear.SetLoads("CABLE_NL", 1, ["Load"], ["DEAD"], [1.0])[-1] == 0
    assert m.LoadCases.StaticNonlinear.SetGeometricNonlinearity("CABLE_NL", 2) == 0
    assert model_file.save(m, str(tmp_path / "cable.sdb")) == 0
    assert live_app.calculate(case_names=["CABLE_NL"]) == 0
    rows = CableResults(m).get_forces("TIE", load_case="CABLE_NL")
    assert rows and all(row.tension == pytest.approx(10, rel=1e-4) for row in rows)
    record_native("cable_forces", [row.tension for row in rows])


def test_steel_design_summary(live_app, live_model, tmp_path, record_native):
    from PySap2000.design.steel import start_steel_design, get_steel_summary_results
    m = live_model
    assert live_app.create_object(Material(name="DESIGN_MAT", e=2e8, u=0.3, w=76.98)) == 0
    section = FrameSection(name="DESIGN_I", property_type=FrameSectionType.I_SECTION, material="DESIGN_MAT", height=0.3, width=0.2, flange_thickness=0.012, web_thickness=0.008)
    assert live_app.create_object(section) == 0
    assert live_app.create_object(Point(no="BASE")) == 0
    assert live_app.create_object(Point(no="TOP", z=3)) == 0
    assert live_app.create_object(Frame(no="COLUMN", start_point="BASE", end_point="TOP", section="DESIGN_I")) == 0
    assert m.PointObj.SetRestraint("BASE", [True] * 6)[-1] == 0
    assert point_load.set_point_load_force(m, "TOP", "DEAD", [5, 0, -10, 0, 0, 0]) == 0
    assert model_file.save(m, str(tmp_path / "steel_design.sdb")) == 0
    assert live_app.calculate(case_names=["DEAD"]) == 0
    assert start_steel_design(m) == 0
    rows = get_steel_summary_results(m, "COLUMN")
    assert rows and all(row.frame_name == "COLUMN" and row.ratio > 0 for row in rows)
    record_native("steel_design", [row.__dict__ for row in rows])
