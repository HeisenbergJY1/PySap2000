"""Never use an attached instance: live_model owns an isolated blank model."""

import pytest

from PySap2000.global_parameters import Units, UnitSystem
from PySap2000.section import CableSection, FrameSection, FrameSectionType
from PySap2000.statistics import CableUsage, SteelUsage
from PySap2000.structure_core import Cable, Frame, Material, Point


def test_all_mass_display_units(live_app, live_model):
    m = live_model
    assert Units.set_present_units(m, UnitSystem.N_M_C) == 0
    assert live_app.create_object(Material(name="TESTMAT", e=2e11, u=0.3, a=1e-5, m=7850.0)) == 0
    objects = [
        FrameSection(
            name="TESTRECT",
            material="TESTMAT",
            property_type=FrameSectionType.RECTANGULAR,
            height=0.2,
            width=0.1,
        ),
        CableSection(name="TESTCAB", material="TESTMAT", area=0.02),
        Point(no="A"),
        Point(no="B", x=10.0),
        Frame(no="F", start_point="A", end_point="B", section="TESTRECT"),
        Cable(no="C", start_point="A", end_point="B", section="TESTCAB"),
    ]
    assert live_app.create_objects(objects).created == len(objects)

    class ReadOnly:
        def __getattr__(self, attr):
            assert attr != "SetPresentUnits", "queries must not set display units even temporarily"
            return getattr(m, attr)

    model = ReadOnly()
    for unit in UnitSystem:
        assert Units.set_present_units(m, unit) == 0
        assert FrameSection.get_by_name(model, "TESTRECT").weight_per_meter == pytest.approx(
            157.0, rel=1e-6
        ), unit.name
        # SAP exports table lengths with display-dependent precision.
        assert Frame.calculate_weights_batch(model)["F"] == pytest.approx(1570.0, rel=1e-5), unit.name
        assert SteelUsage.calculate(model).total == pytest.approx(1570.0, rel=1e-5), unit.name
        assert CableUsage.calculate(model).total == pytest.approx(1570.0, rel=1e-5), unit.name
        assert Units.get_present_units(m) == unit


def test_nonprismatic_section_does_not_imply_uniform_mass(live_app, live_model):
    from PySap2000 import COMError

    m = live_model
    assert Units.set_present_units(m, UnitSystem.N_M_C) == 0
    objects = [Material(name="STEEL_NP", e=2e11, u=0.3, a=1e-5, m=7850.0)]
    for name, height in [("SMALL", 0.2), ("LARGE", 0.4)]:
        objects.append(
            FrameSection(
                name=name,
                material="STEEL_NP",
                property_type=FrameSectionType.RECTANGULAR,
                height=height,
                width=0.1,
            )
        )
    objects.extend(
        [
            FrameSection(
                name="TAPER",
                property_type=FrameSectionType.VARIABLE,
                np_num_segments=1,
                np_start_secs=["SMALL"],
                np_end_secs=["LARGE"],
                np_lengths=[1.0],
                np_length_types=[1],
                np_ei33=[3],
                np_ei22=[1],
            ),
            Point(no="A"),
            Point(no="B", x=10.0),
            Frame(no="F", start_point="A", end_point="B", section="TAPER"),
        ]
    )
    batch = live_app.create_objects(objects)
    assert batch.created == len(objects), batch.to_dict()
    section = FrameSection.get_by_name(m, "TAPER")
    assert section.np_start_secs == ["SMALL"] and section.np_end_secs == ["LARGE"]
    assert section.weight_per_meter is None
    assert Frame.get_basic(m, "F").section == "TAPER"
    with pytest.raises(COMError) as error:
        Frame.calculate_weights_batch(m)
    assert error.value.details["section"] == "TAPER"


def test_box_section_round_trip_in_display_units(live_app, live_model):
    m = live_model
    assert Units.set_present_units(m, UnitSystem.N_M_C) == 0
    assert live_app.create_object(Material(name="STEELBOX", e=2e11, u=0.3, a=1e-5, m=7850.0)) == 0
    box = FrameSection(
        name="BOX01",
        material="STEELBOX",
        property_type=FrameSectionType.BOX,
        height=0.4,
        width=0.3,
        web_thickness=0.01,
        flange_thickness=0.012,
        fillet_radius=0.024,
    )
    created = live_app.create_object_result(box)
    assert created.success and created.actual_name == box.name
    assert Units.set_present_units(m, UnitSystem.KN_MM_C) == 0
    read = FrameSection.get_by_name(m, created.actual_name)
    assert read.fillet_radius == pytest.approx(24.0)
    assert read.area > 0 and read.weight_per_meter == pytest.approx(read.area * 1e-6 * 7850.0)
    assert Units.get_present_units(m) == UnitSystem.KN_MM_C
