
import pytest as _pytest
_pytest.importorskip('examples.Project', reason="Optional workstation example is not included in this checkout")
_pytest.importorskip('examples.Project.apply_selected_point_sine_imperfection', reason="Optional workstation example is not included in this checkout")

import pytest
import PySap2000

from examples.Project import apply_selected_point_sine_imperfection as imperfection

from examples.Project.apply_selected_point_sine_imperfection import (
    PointCoordinate,
    apply_imperfection,
    compute_imperfect_coordinates,
)


def test_compute_imperfection_sorts_by_x_and_preserves_endpoints():
    points = [
        PointCoordinate("3", 10.0, 4.0, 7.0),
        PointCoordinate("1", 0.0, 1.0, 7.0),
        PointCoordinate("2", 5.0, 2.0, 7.0),
    ]

    updated, span, amplitude = compute_imperfect_coordinates(points, denominator=10.0)

    assert [point.name for point in updated] == ["1", "2", "3"]
    assert span == pytest.approx(10.0)
    assert amplitude == pytest.approx(1.0)
    assert updated[0].y == 1.0
    assert updated[1].y == pytest.approx(3.0)
    assert updated[2].y == 4.0
    assert [(point.x, point.z) for point in updated] == [
        (0.0, 7.0),
        (5.0, 7.0),
        (10.0, 7.0),
    ]


def test_compute_imperfection_supports_negative_global_y_side():
    points = [
        PointCoordinate("1", 0.0, 0.0, 0.0),
        PointCoordinate("2", 5.0, 0.0, 0.0),
        PointCoordinate("3", 10.0, 0.0, 0.0),
    ]

    updated, _, _ = compute_imperfect_coordinates(points, denominator=10.0, sign=-1.0)

    assert updated[1].y == pytest.approx(-1.0)


@pytest.mark.parametrize(
    "points, denominator, message",
    [
        ([PointCoordinate("1", 0.0, 0.0, 0.0)], 10.0, "at least two"),
        (
            [
                PointCoordinate("1", 1.0, 0.0, 0.0),
                PointCoordinate("2", 1.0, 2.0, 0.0),
            ],
            10.0,
            "span",
        ),
        (
            [
                PointCoordinate("1", 0.0, 0.0, 0.0),
                PointCoordinate("2", 1.0, 0.0, 0.0),
            ],
            0.0,
            "denominator",
        ),
        (
            [
                PointCoordinate("1", 0.0, 0.0, 0.0),
                PointCoordinate("2", 1.0, 0.0, 0.0),
            ],
            1.0e-320,
            "amplitude",
        ),
    ],
)
def test_compute_imperfection_rejects_invalid_geometry(points, denominator, message):
    with pytest.raises(ValueError, match=message):
        compute_imperfect_coordinates(points, denominator)


class _FakeSelectObj:
    def GetSelected(self, *_args):
        return (4, [2, 1, 1, 1], ["frame-1", "p3", "p1", "p2"], 0)


class _FakePointObj:
    def __init__(self):
        self.coordinates = {
            "p1": (0.0, 1.0, 7.0, 0),
            "p2": (5.0, 2.0, 7.0, 0),
            "p3": (10.0, 4.0, 7.0, 0),
        }

    def GetCoordCartesian(self, point_name, *_args):
        return self.coordinates[str(point_name)]


class _FakeEditPoint:
    def __init__(self):
        self.changes = []

    def ChangeCoordinates_1(self, name, x, y, z, csys):
        self.changes.append((str(name), x, y, z, csys))
        return 0


class _FakeModel:
    def __init__(self):
        self.SelectObj = _FakeSelectObj()
        self.PointObj = _FakePointObj()
        self.EditPoint = _FakeEditPoint()


def test_apply_imperfection_uses_only_selected_points_and_updates_global_y():
    model = _FakeModel()

    updated, span, amplitude = apply_imperfection(model, denominator=10.0)

    assert [point.name for point in updated] == ["p1", "p2", "p3"]
    assert span == pytest.approx(10.0)
    assert amplitude == pytest.approx(1.0)
    assert model.EditPoint.changes == [
        ("p1", 0.0, pytest.approx(1.0), 7.0, "Global"),
        ("p2", 5.0, pytest.approx(3.0), 7.0, "Global"),
        ("p3", 10.0, pytest.approx(4.0), 7.0, "Global"),
    ]


def test_apply_imperfection_reports_point_when_update_fails():
    model = _FakeModel()

    def fail_update(name, *_args):
        return 1 if name == "p2" else 0

    model.EditPoint.ChangeCoordinates_1 = fail_update

    with pytest.raises(RuntimeError, match="point p2"):
        apply_imperfection(model, denominator=10.0)


class _FakeApplication:
    def __init__(self, model):
        self.model = model
        self.begin_calls = 0
        self.finish_calls = 0
        self.delete_results_calls = 0

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def begin_modification(self):
        self.begin_calls += 1

    def finish_modification(self):
        self.finish_calls += 1

    def delete_results(self):
        self.delete_results_calls += 1
        return 0


def test_main_updates_points_without_refreshing_view(monkeypatch):
    model = _FakeModel()
    fake_app = _FakeApplication(model)
    monkeypatch.setattr(PySap2000, "Application", lambda: fake_app)
    monkeypatch.setattr(
        imperfection,
        "get_selected_point_coordinates",
        lambda _model: [
            PointCoordinate("p1", 0.0, 1.0, 7.0),
            PointCoordinate("p2", 5.0, 2.0, 7.0),
            PointCoordinate("p3", 10.0, 4.0, 7.0),
        ],
    )

    assert imperfection.main(["--ratio", "10", "--keep-results"]) == 0
    assert fake_app.begin_calls == 0
    assert fake_app.finish_calls == 0
    assert fake_app.delete_results_calls == 0
