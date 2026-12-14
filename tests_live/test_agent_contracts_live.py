"""Exercise public Agent contracts only in a separate, owned SAP2000 session."""

import json

from PySap2000 import config
from PySap2000.database_tables import DatabaseTables
from PySap2000.section import FrameSection
from PySap2000.structure_core import Area, Cable, Frame, Link, Material, Point


def test_creation_and_read_only_contracts(live_model, live_app, monkeypatch):
    monkeypatch.setattr(config, "strict_mode", True)
    m = live_model
    assert Frame.get_all(m) == [] and Point.get_all(m) == []
    objects = [
        Point(no="A"),
        Point(no="B", x=3.0),
        Point(no="C", x=3.0, y=2.0),
        Point(no="D", y=2.0),
        Frame(no="F", start_point="A", end_point="B"),
        Cable(no="C1", start_point="C", end_point="D"),
        Link(no="L", start_point="B", end_point="C"),
        Area(no="S", points=["A", "B", "C", "D"]),
    ]
    batch = live_app.create_objects(objects)
    assert batch.success and batch.created == len(objects)
    for row, obj in zip(json.loads(json.dumps(batch.to_dict()))["items"], objects):
        assert row["actual_name"] == obj.no and row["native_return_code"] == 0 and row["operation"]
        assert type(obj).get_basic(m, obj.no).no == obj.no
    assert live_app.create_object_result(Point(no="A")).status == "skipped"
    point = live_app.create_object_result(Point(x=10.0, y=10.0))
    assert point.actual_name and point.actual_name in Point.get_name_list(m) and point.requested_name is None
    assert DatabaseTables.get_available_tables(m)
    assert DatabaseTables.get_all_tables(m)
    assert len(Point.get_all(m)) == 5
    assert [f.no for f in Frame.get_all(m, include_length=False)] == ["F"]
    assert Frame.get_all(m)[0].length == 3.0
    frame = Frame.get_by_name(m, "F", calculate_weight=False)
    assert frame.weight is None and frame.section in FrameSection.get_name_list(m)
    section = FrameSection.get_basic(m, frame.section)
    assert section.weight_per_meter is None and section.material in Material.get_name_list(m)
    assert Material.get_by_name(m, section.material).m >= 0


def test_native_verified_write_reads_back_actual_restraints(live_app, live_model):
    from PySap2000.com_helper import execute_verified_write
    from PySap2000.point.support import get_point_restraint, set_point_restraint

    assert live_app.create_object(Point(no="VERIFY")) == 0
    expected = {"restraints": (True, False, True, False, True, False)}
    result = execute_verified_write(
        lambda: set_point_restraint(live_model, "VERIFY", expected["restraints"]),
        lambda: {"restraints": get_point_restraint(live_model, "VERIFY")},
        operation="PointObj.SetRestraint",
        verification_operation="PointObj.GetRestraint",
        object_type="point",
        object_name="VERIFY",
        expected=expected,
    )
    assert result == 0