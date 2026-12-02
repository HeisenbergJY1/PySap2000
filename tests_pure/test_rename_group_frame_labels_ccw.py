# -*- coding: utf-8 -*-
"""Pure tests for the group frame CCW rename example script."""

from __future__ import annotations

import pytest as _pytest
_pytest.importorskip('examples.rename_group_frame_labels_ccw', reason="Optional workstation example is not included in this checkout")


import pytest


class FakeGroupDef:
    def __init__(self, assignments):
        self.assignments = list(assignments)

    def GetAssignments(self, group_name, number_items, object_types, object_names):
        obj_types = [item[0] for item in self.assignments]
        obj_names = [item[1] for item in self.assignments]
        return len(self.assignments), obj_types, obj_names, 0


class FakeFrameObj:
    def __init__(self, frame_points, names=None):
        self.frame_points = dict(frame_points)
        self.names = list(names if names is not None else frame_points.keys())
        self.rename_calls = []

    def GetNameList(self, number_names, names):
        return len(self.names), list(self.names), 0

    def GetPoints(self, frame_name, point_i="", point_j=""):
        endpoints = self.frame_points.get(frame_name)
        if endpoints is None:
            return "", "", 8
        return endpoints[0], endpoints[1], 0

    def ChangeName(self, old_name, new_name):
        self.rename_calls.append((old_name, new_name))
        if old_name not in self.names:
            return 8
        if new_name in self.names:
            return 9

        index = self.names.index(old_name)
        self.names[index] = new_name
        if old_name in self.frame_points:
            self.frame_points[new_name] = self.frame_points.pop(old_name)
        return 0


class FakePointObj:
    def __init__(self, coords):
        self.coords = dict(coords)

    def GetCoordCartesian(self, point_name, x=0.0, y=0.0, z=0.0, csys="Global"):
        coord = self.coords.get(point_name)
        if coord is None:
            return 0.0, 0.0, 0.0, 8
        return coord[0], coord[1], coord[2], 0


class FakeModel:
    def __init__(self, assignments, frame_points, point_coords, names=None):
        self.GroupDef = FakeGroupDef(assignments)
        self.FrameObj = FakeFrameObj(frame_points, names=names)
        self.PointObj = FakePointObj(point_coords)


def _square_model(names=None):
    frame_points = {
        "top": ("top_i", "top_j"),
        "left": ("left_i", "left_j"),
        "bottom": ("bottom_i", "bottom_j"),
        "right": ("right_i", "right_j"),
    }
    point_coords = {
        "top_i": (-0.5, 1.0, 0.0),
        "top_j": (0.5, 1.0, 0.0),
        "left_i": (-1.0, -0.5, 0.0),
        "left_j": (-1.0, 0.5, 0.0),
        "bottom_i": (-0.5, -1.0, 0.0),
        "bottom_j": (0.5, -1.0, 0.0),
        "right_i": (1.0, -0.5, 0.0),
        "right_j": (1.0, 0.5, 0.0),
    }
    assignments = [
        (5, "area-1"),
        (2, "right"),
        (1, "point-1"),
        (2, "bottom"),
        (2, "top"),
        (2, "left"),
    ]
    return FakeModel(assignments, frame_points, point_coords, names=names)


def _custom_center_model():
    frame_points = {
        "WGZ-1": ("w1_i", "w1_j"),
        "left": ("left_i", "left_j"),
        "bottom": ("bottom_i", "bottom_j"),
    }
    point_coords = {
        "w1_i": (0.5, 10.0, 0.0),
        "w1_j": (1.5, 10.0, 0.0),
        "left_i": (-9.5, 9.0, 0.0),
        "left_j": (-8.5, 9.0, 0.0),
        "bottom_i": (-0.5, -5.0, 0.0),
        "bottom_j": (0.5, -5.0, 0.0),
    }
    assignments = [(2, "WGZ-1"), (2, "left"), (2, "bottom")]
    return FakeModel(assignments, frame_points, point_coords)


def test_build_plan_filters_frames_and_sorts_ccw_from_positive_y():
    from examples.rename_group_frame_labels_ccw import build_group_frame_rename_plan

    summary = build_group_frame_rename_plan(_square_model(), "Ring", prefix="WGZ-")

    assert summary["group_name"] == "Ring"
    assert summary["center"] == pytest.approx((0.0, 0.0))
    assert summary["planned"] == [
        ("top", "WGZ-1"),
        ("left", "WGZ-2"),
        ("bottom", "WGZ-3"),
        ("right", "WGZ-4"),
    ]
    assert [item["midpoint"] for item in summary["items"]] == [
        pytest.approx((0.0, 1.0, 0.0)),
        pytest.approx((-1.0, 0.0, 0.0)),
        pytest.approx((0.0, -1.0, 0.0)),
        pytest.approx((1.0, 0.0, 0.0)),
    ]


def test_build_plan_can_use_custom_center_to_keep_existing_top_label_first():
    from examples.rename_group_frame_labels_ccw import build_group_frame_rename_plan

    auto_summary = build_group_frame_rename_plan(_custom_center_model(), "Ring", prefix="WGZ-")
    custom_summary = build_group_frame_rename_plan(
        _custom_center_model(),
        "Ring",
        prefix="WGZ-",
        center_xy=(1.0, 0.0),
    )

    assert auto_summary["planned"][-1] == ("WGZ-1", "WGZ-3")
    assert custom_summary["center"] == pytest.approx((1.0, 0.0))
    assert custom_summary["center_source"] == "custom"
    assert custom_summary["planned"] == [
        ("WGZ-1", "WGZ-1"),
        ("left", "WGZ-2"),
        ("bottom", "WGZ-3"),
    ]


def test_parse_args_accepts_custom_center_coordinates():
    from examples.rename_group_frame_labels_ccw import _parse_args

    args = _parse_args(
        [
            "WGZ",
            "--prefix",
            "WGZ-",
            "--dry-run",
            "--center-x",
            "199467",
            "--center-y",
            "157548",
        ]
    )

    assert args.group_name == "WGZ"
    assert args.prefix == "WGZ-"
    assert args.dry_run is True
    assert args.center_x == 199467.0
    assert args.center_y == 157548.0


def test_dry_run_reports_plan_without_renaming_frames():
    from examples.rename_group_frame_labels_ccw import rename_group_frame_labels

    model = _square_model()

    summary = rename_group_frame_labels(model, "Ring", prefix="WGZ-", dry_run=True)

    assert summary["dry_run"] is True
    assert summary["success_count"] == 0
    assert summary["failed"] == []
    assert model.FrameObj.rename_calls == []
    assert model.FrameObj.names == ["top", "left", "bottom", "right"]


def test_rename_uses_two_phase_rename_to_avoid_group_target_collisions():
    from examples.rename_group_frame_labels_ccw import (
        TEMP_NAME_PREFIX,
        rename_group_frame_labels,
    )

    assignments = [(2, "A"), (2, "WGZ-1"), (2, "B")]
    frame_points = {
        "A": ("top_i", "top_j"),
        "WGZ-1": ("left_i", "left_j"),
        "B": ("bottom_i", "bottom_j"),
    }
    point_coords = {
        "top_i": (-0.5, 1.0, 0.0),
        "top_j": (0.5, 1.0, 0.0),
        "left_i": (-1.3660254, -0.5, 0.0),
        "left_j": (-0.3660254, -0.5, 0.0),
        "bottom_i": (0.3660254, -0.5, 0.0),
        "bottom_j": (1.3660254, -0.5, 0.0),
    }
    model = FakeModel(assignments, frame_points, point_coords, names=["A", "WGZ-1", "B"])

    summary = rename_group_frame_labels(model, "Ring", prefix="WGZ-", dry_run=False)

    assert summary["success_count"] == 3
    assert summary["failed"] == []
    assert model.FrameObj.names == ["WGZ-1", "WGZ-2", "WGZ-3"]
    assert model.FrameObj.rename_calls[:3] == [
        ("A", f"{TEMP_NAME_PREFIX}Frame_1"),
        ("WGZ-1", f"{TEMP_NAME_PREFIX}Frame_2"),
        ("B", f"{TEMP_NAME_PREFIX}Frame_3"),
    ]
    assert model.FrameObj.rename_calls[3:] == [
        (f"{TEMP_NAME_PREFIX}Frame_1", "WGZ-1"),
        (f"{TEMP_NAME_PREFIX}Frame_2", "WGZ-2"),
        (f"{TEMP_NAME_PREFIX}Frame_3", "WGZ-3"),
    ]


def test_rename_rejects_target_names_used_by_frames_outside_group_before_mutating():
    from examples.rename_group_frame_labels_ccw import rename_group_frame_labels

    model = _square_model(names=["top", "left", "bottom", "right", "WGZ-2"])

    with pytest.raises(ValueError, match="already used by frames outside group"):
        rename_group_frame_labels(model, "Ring", prefix="WGZ-", dry_run=False)

    assert model.FrameObj.rename_calls == []


def test_build_plan_rejects_groups_without_frame_members():
    from examples.rename_group_frame_labels_ccw import build_group_frame_rename_plan

    model = FakeModel(
        assignments=[(1, "P1"), (5, "A1")],
        frame_points={},
        point_coords={},
        names=[],
    )

    with pytest.raises(ValueError, match="does not contain frame objects"):
        build_group_frame_rename_plan(model, "EmptyGroup")
