"""Only run through the isolated live_app and live_model fixtures."""

import pytest

from PySap2000.global_parameters import Units, UnitSystem
from PySap2000.section import FrameSection, FrameSectionType
from PySap2000.statistics import ConcreteUsage, FrameMass, MaterialUsage, SteelUsage
from PySap2000.structure_core import Frame, Material, MaterialType, Point


def test_steel_and_concrete_frame_quantities(live_app, live_model):
    model = live_model
    assert Units.set_present_units(model, UnitSystem.N_M_C) == 0
    objects = [
        Material(name="QS", type=MaterialType.STEEL, e=2e11, u=0.3, a=1e-5, m=7850.0),
        Material(name="QC", type=MaterialType.CONCRETE, e=3e10, u=0.2, a=1e-5, m=2400.0),
        FrameSection(name="RS", material="QS", property_type=FrameSectionType.RECTANGULAR,
                     height=0.2, width=0.1),
        FrameSection(name="RC", material="QC", property_type=FrameSectionType.RECTANGULAR,
                     height=0.4, width=0.25),
        Point(no="A"), Point(no="B", x=10.0), Point(no="C", x=13.0),
        Frame(no="FS", start_point="A", end_point="B", section="RS"),
        Frame(no="FC", start_point="B", end_point="C", section="RC"),
    ]
    batch = live_app.create_objects(objects)
    assert batch.created == len(objects), batch.to_dict()
    assert Units.set_present_units(model, UnitSystem.KN_MM_C) == 0
    assert SteelUsage.calculate(model).total == pytest.approx(1570.0)
    concrete = ConcreteUsage.calculate(model)
    assert concrete.volume_m3 == pytest.approx(0.3)
    assert concrete.mass_kg == pytest.approx(720.0)
    report = MaterialUsage.calculate(model, group_by="section")
    assert report.by_type[MaterialType.STEEL].volume_m3 == pytest.approx(0.2)
    assert report.by_section["RC"].mass_kg == pytest.approx(720.0)
    assert report.mass_kg == pytest.approx(2290.0)
    assert FrameMass.calculate(model).total == pytest.approx(2290.0)
    assert Frame.calculate_weights_batch(model) == pytest.approx({"FS": 1570.0, "FC": 720.0})
    assert Units.get_present_units(model) == UnitSystem.KN_MM_C
