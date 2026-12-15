"""Creation evidence must be checked against fresh native reads."""
from types import SimpleNamespace as NS

import pytest

from PySap2000 import Application, COMError
from PySap2000.structure_core import Area, Frame, Point


def names(values):
    return lambda *_: (len(values), list(values), 0)


def host(**kwargs):
    app = Application.__new__(Application)
    app._model = NS(**kwargs)
    app._in_modification = True
    return app


def test_point_verified_batch_checks_coordinates_and_stops_on_mismatch():
    values = {}

    def add(x, y, z, _, name, *args):
        values[name] = (x, y, z)
        return name, 0

    app = host(PointObj=NS(GetNameList=names(values), AddCartesian=add,
        GetCoordCartesian=lambda name, *_: (0., 0., 0., 0)))
    report = app.create_objects([Point(no="A"), Point(no="B", x=2), Point(no="C")], verify=True)
    assert report.partial_success and report.created == 1 and report.failed == 1
    assert list(values) == ["A", "B"] and report.items[0].verification_status == "verified"
    assert report.items[1].verification_status == "mismatch" and report.items[1].write_completed


def test_frame_preflight_checks_line_namespace():
    app = host(FrameObj=NS(GetNameList=names([])), CableObj=NS(GetNameList=names(["F"])),
               TendonObj=NS(GetNameList=names([])))
    result = app.create_object_result(Frame(no="F", start_point="P", end_point="Q"), verify=True)
    assert result.status == "skipped" and not result.write_completed


@pytest.mark.parametrize("vertices,section,verified", [
    (["B", "C", "A"], "S", True), (["C", "B", "A"], "S", False), (["A", "B", "C"], "T", False),
])
def test_area_preserves_winding_and_section(vertices, section, verified):
    areas = []
    app = host(AreaObj=NS(GetNameList=names(areas),
        AddByPoint=lambda *_: areas.append("NEW") or ("NEW", 0),
        GetPoints=lambda *_: (3, vertices, 0), GetProperty=lambda *_: (section, 0)))
    result = app.create_object_result(Area(no="A1", points=list("ABC"), section="S"), verify=True)
    assert result.success is verified and result.actual_name == "NEW"
    assert result.actual_points == tuple(vertices)


def test_bad_read_after_add_preserves_native_write_evidence():
    points = []
    app = host(PointObj=NS(GetNameList=names(points),
        AddCartesian=lambda *_: points.append("P") or ("P", 0),
        GetCoordCartesian=lambda *_: (0, 0, 0, 5)))
    with pytest.raises(COMError) as error:
        app.create_objects([Point(no="P"), Point(no="Q")], verify=True)
    item = error.value.batch_result.items[0]
    assert item.actual_name == "P" and item.verification_status == "readback_failed"
    assert item.write_completed and points == ["P"] and error.value.details["retryable"] is False


def test_rotated_area_coordinates_read_each_point_only_once():
    areas, calls, snapshots = [], [], []
    xyz = {"A": (0., 0., 0.), "B": (1., 0., 0.), "C": (0., 1., 0.)}
    app = host(AreaObj=NS(
        GetNameList=lambda *_: snapshots.append(list(areas)) or (len(areas), list(areas), 0),
        AddByCoord=lambda *_: areas.append("AREA") or ("AREA", 0),
        GetPoints=lambda *_: (3, ["B", "C", "A"], 0), GetProperty=lambda *_: ("S", 0)),
        PointObj=NS(GetCoordCartesian=lambda name, *_: calls.append(name) or (*xyz[name], 0)))
    area = Area(no="AREA", x_coords=[0., 1., 0.], y_coords=[0., 0., 1.], z_coords=[0.] * 3)
    assert app.create_object_result(area, verify=True).verification_status == "verified"
    assert calls == ["B", "C", "A"] and snapshots == [[], ["AREA"]]


def test_fake_named_area_is_rejected_before_write():
    fake = type("Area", (), {"_create": lambda *_: pytest.fail("must not write")})
    with pytest.raises(TypeError, match="Verified creation"):
        host().create_object_result(fake(), verify=True)
