# -*- coding: utf-8 -*-
"""Pure tests for selected frame local-axis alignment helpers."""

from __future__ import annotations

import pytest as _pytest
_pytest.importorskip('examples.align_selected_frame_local_axis_to_reference', reason="Optional workstation example is not included in this checkout")


import math

import pytest

from examples.align_selected_frame_local_axis_to_reference import (
    align_selected_frame_local_axis_to_reference,
    _dot,
    _get_frame_transformation_axes,
    _make_plane_reference_vector,
    _project_target_direction,
    _resolve_plane2,
)


def test_project_target_direction_removes_component_along_frame_axis():
    target = _project_target_direction(
        (1.0, 2.0, 3.0),
        (0.0, 0.0, 1.0),
        projection_tol=1e-9,
    )

    assert target is not None
    assert math.isclose(_dot(target, (0.0, 0.0, 1.0)), 0.0, abs_tol=1e-9)
    assert math.isclose(target[0], 1.0 / math.sqrt(5.0), abs_tol=1e-9)
    assert math.isclose(target[1], 2.0 / math.sqrt(5.0), abs_tol=1e-9)
    assert math.isclose(target[2], 0.0, abs_tol=1e-9)


def test_project_target_direction_returns_none_when_reference_is_parallel():
    target = _project_target_direction(
        (0.0, 0.0, 2.0),
        (0.0, 0.0, 1.0),
        projection_tol=1e-9,
    )

    assert target is None


def test_target_axis_3_uses_12_plane_reference_vector():
    axis_1 = (0.0, 1.0, 0.0)
    target_direction = (1.0, 0.0, 0.0)

    reference_vector = _make_plane_reference_vector(axis_1, target_direction, target_axis=3)

    assert _resolve_plane2(3) == 12
    assert reference_vector == (0.0, 0.0, 1.0)
    assert math.isclose(_dot(reference_vector, axis_1), 0.0, abs_tol=1e-9)
    assert math.isclose(_dot(reference_vector, target_direction), 0.0, abs_tol=1e-9)


def test_target_axis_2_uses_13_plane_reference_vector():
    axis_1 = (0.0, 1.0, 0.0)
    target_direction = (1.0, 0.0, 0.0)

    reference_vector = _make_plane_reference_vector(axis_1, target_direction, target_axis=2)

    assert _resolve_plane2(2) == 13
    assert reference_vector == (0.0, 0.0, -1.0)
    assert math.isclose(_dot(reference_vector, axis_1), 0.0, abs_tol=1e-9)
    assert math.isclose(_dot(reference_vector, target_direction), 0.0, abs_tol=1e-9)


def test_invalid_target_axis_is_rejected():
    with pytest.raises(ValueError, match="target_axis must be 2 or 3"):
        _resolve_plane2(1)


class _FakeTransformationFrameObj:
    def GetTransformationMatrix(self, _frame_name, _values, _is_global):
        return (
            [
                0.0, 0.5, 0.8660254038,
                0.0, 0.8660254038, -0.5,
                -1.0, 0.0, 0.0,
            ],
            0,
        )


class _FakeTransformationModel:
    def __init__(self):
        self.FrameObj = _FakeTransformationFrameObj()


def test_get_frame_transformation_axes_reads_sap_matrix_columns():
    axes = _get_frame_transformation_axes(_FakeTransformationModel(), "target")

    assert axes == (
        (0.0, 0.0, -1.0),
        (0.5, 0.8660254038, 0.0),
        (0.8660254038, -0.5, 0.0),
    )


class _FakeFrameObj:
    def __init__(self):
        self.set_calls = []
        self.matrix_calls = 0
        self.local_axis_calls = []

    def GetPoints(self, frame_name, *_args):
        points = {
            "ref": ("r1", "r2"),
            "target": ("a", "b"),
        }
        return (*points[frame_name], 0)

    def SetLocalAxes(self, frame_name, angle, item_type):
        self.local_axis_calls.append((frame_name, angle, item_type))
        return 0

    def SetLocalAxesAdvanced(
        self,
        frame_name,
        active,
        plane2,
        pl_vect_opt,
        pl_csys,
        pl_dir,
        pl_pt,
        pl_vect,
        item_type,
    ):
        self.set_calls.append(
            {
                "frame_name": frame_name,
                "active": active,
                "plane2": plane2,
                "pl_vect_opt": pl_vect_opt,
                "pl_csys": pl_csys,
                "pl_vect": tuple(pl_vect),
                "item_type": item_type,
            }
        )
        return 0

    def GetTransformationMatrix(self, frame_name, _values, is_global):
        self.matrix_calls += 1
        if self.matrix_calls == 1:
            values = [
                0.0, 1.0, 0.0,
                1.0, 0.0, 0.0,
                0.0, 0.0, 1.0,
            ]
        else:
            values = [
                0.0, 0.0, 1.0,
                1.0, 0.0, 0.0,
                0.0, -1.0, 0.0,
            ]
        return (values, 0)


class _FakePointObj:
    def GetCoordCartesian(self, point_name, *_args):
        coords = {
            "r1": (0.0, 0.0, 0.0),
            "r2": (1.0, 0.0, 0.0),
            "a": (0.0, 0.0, 0.0),
            "b": (0.0, 1.0, 0.0),
        }
        return (*coords[point_name], 0)


class _FakeView:
    def __init__(self):
        self.refresh_calls = 0

    def RefreshView(self, *_args):
        self.refresh_calls += 1
        return 0


class _FakeModel:
    def __init__(self):
        self.FrameObj = _FakeFrameObj()
        self.PointObj = _FakePointObj()
        self.View = _FakeView()


def test_alignment_verifies_requested_axis_and_does_not_refresh_view():
    model = _FakeModel()

    summary = align_selected_frame_local_axis_to_reference(
        model,
        "ref",
        target_axis=3,
        frame_names=["target"],
        projection_tol=1e-9,
    )

    assert summary["frames_adjusted"] == 1
    assert summary["failed"] == 0
    assert model.FrameObj.matrix_calls == 2
    assert len(model.FrameObj.set_calls) == 2
    assert model.FrameObj.set_calls[1]["plane2"] == 13
    assert model.View.refresh_calls == 0


class _AngleSensitiveFrameObj:
    def __init__(self):
        self.local_axis_angle = 90.0
        self.local_axis_calls = []
        self.set_calls = []

    def GetPoints(self, frame_name, *_args):
        points = {
            "ref": ("r1", "r2"),
            "target": ("a", "b"),
        }
        return (*points[frame_name], 0)

    def SetLocalAxes(self, frame_name, angle, item_type):
        self.local_axis_angle = float(angle)
        self.local_axis_calls.append((frame_name, float(angle), item_type))
        return 0

    def SetLocalAxesAdvanced(
        self,
        frame_name,
        active,
        plane2,
        pl_vect_opt,
        pl_csys,
        pl_dir,
        pl_pt,
        pl_vect,
        item_type,
    ):
        self.set_calls.append((frame_name, plane2, tuple(pl_vect), item_type))
        return 0

    def GetTransformationMatrix(self, frame_name, _values, is_global):
        if self.local_axis_angle == 0.0:
            values = [
                0.0, 0.0, 1.0,
                1.0, 0.0, 0.0,
                0.0, 1.0, 0.0,
            ]
        else:
            values = [
                0.0, 1.0, 0.0,
                1.0, 0.0, 0.0,
                0.0, 0.0, -1.0,
            ]
        return (values, 0)


class _AngleSensitiveModel:
    def __init__(self):
        self.FrameObj = _AngleSensitiveFrameObj()
        self.PointObj = _FakePointObj()


def test_alignment_resets_basic_local_axis_angle_before_advanced_axes():
    model = _AngleSensitiveModel()

    summary = align_selected_frame_local_axis_to_reference(
        model,
        "ref",
        target_axis=3,
        frame_names=["target"],
        projection_tol=1e-9,
    )

    assert summary["frames_adjusted"] == 1
    assert summary["failed"] == 0
    assert model.FrameObj.local_axis_calls == [("target", 0.0, 0)]
