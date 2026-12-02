from types import SimpleNamespace
import pytest
from PySap2000.structure_core import Point, Frame, Area, Cable, Link
from PySap2000.structure_core.point import PointCoordinateSystemType
from PySap2000.utils.validation import validate_coordinate, validate_positive


class NoCOM:
    def __getattr__(self, name):
        raise AssertionError("Invalid input reached COM: " + name)


@pytest.mark.parametrize("value", [True, False, float("nan"), float("inf"), -float("inf")])
def test_positive_validation_rejects_nonfinite_and_boolean_values(value):
    with pytest.raises((TypeError, ValueError)):
        validate_positive(value)


@pytest.mark.parametrize("item", [
    Point(x=True), Point(no="bad\x00name"),
    Point(r=float("nan"), coordinate_system_type=PointCoordinateSystemType.CYLINDRICAL),
    Frame(start_x=float("nan"), end_x=1),
    Frame(start_point="a", end_point="a"),
    Cable(start_x=0, end_x=float("inf")),
    Link(start_x=True, end_x=1),
    Area(points=["1", "2"]),
    Area(x_coords=[0, 1, 0], y_coords=[0, 0], z_coords=[0, 0, 0]),
])
def test_invalid_geometry_is_rejected_before_com(item):
    with pytest.raises((ValueError, TypeError)):
        item._create(NoCOM())


def test_failed_point_creation_does_not_overwrite_requested_name():
    point = Point(no="requested")
    api = SimpleNamespace(GetNameList=lambda *args: (0, [], 0), AddCartesian=lambda *args: ("unrelated", 8))
    assert point._create(SimpleNamespace(PointObj=api)) == 8
    assert point.no == "requested"


def test_small_finite_coordinates_are_not_rounded_away():
    assert validate_coordinate(1e-15) == 1e-15
