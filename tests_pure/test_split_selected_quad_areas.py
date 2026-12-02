# -*- coding: utf-8 -*-
"""Pure tests for splitting selected SAP2000 quad areas into triangles."""

from __future__ import annotations

import pytest as _pytest
_pytest.importorskip('examples.split_selected_quad_areas', reason="Optional workstation example is not included in this checkout")


import examples.split_selected_quad_areas as split_mod
from examples.split_selected_quad_areas import (
    DIRECT_RUN_DIAGONAL,
    _parse_args,
    main,
    split_selected_quad_areas,
)


class _FakeAreaObj:
    def __init__(self):
        self.points = {"A1": ["P1", "P2", "P3", "P4"]}
        self.names = {"A1"}
        self.properties = {"A1": "SLAB200"}
        self.groups = {"A1": ["ALL", "Roof"]}
        self.uniform_loads = {
            "A1": [
                {
                    "load_pattern": "DEAD",
                    "csys": "Global",
                    "direction": 10,
                    "value": -2.5,
                }
            ]
        }
        self.uniform_to_frame_loads = {
            "A1": [
                {
                    "load_pattern": "LIVE",
                    "csys": "Global",
                    "direction": 10,
                    "value": -1.0,
                    "dist_type": 2,
                }
            ]
        }
        self.added = []
        self.deleted = []
        self.group_assignments = []
        self.set_uniform = []
        self.set_uniform_to_frame = []

    def GetNameList(self, number_names, names):
        return (len(self.names), list(self.names), 0)

    def GetPoints(self, name, number_points=0, points=None):
        area_points = self.points.get(str(name), [])
        return (len(area_points), list(area_points), 0)

    def AddByPoint(self, number_points, points, name, prop_name, user_name):
        self.names.add(user_name)
        self.points[user_name] = list(points)
        self.properties[user_name] = prop_name
        self.added.append((user_name, list(points), prop_name))
        return (user_name, 0)

    def GetProperty(self, name, prop_name=""):
        return (self.properties.get(str(name), "Default"), 0)

    def Delete(self, name, item_type):
        self.deleted.append((str(name), item_type))
        self.names.discard(str(name))
        return 0

    def GetGroupAssign(self, name, number_groups, groups):
        area_groups = self.groups.get(str(name), [])
        return (len(area_groups), list(area_groups), 0)

    def SetGroupAssign(self, name, group_name, remove, item_type):
        self.group_assignments.append((str(name), group_name, remove, item_type))
        return 0

    def GetLoadGravity(self, name, *args):
        return (0, [], [], [], [], [], [], 0)

    def GetLoadUniform(self, name, *args):
        loads = self.uniform_loads.get(str(name), [])
        return (
            len(loads),
            [str(name)] * len(loads),
            [load["load_pattern"] for load in loads],
            [load["csys"] for load in loads],
            [load["direction"] for load in loads],
            [load["value"] for load in loads],
            0,
        )

    def SetLoadUniform(self, name, load_pattern, value, direction, replace, csys, item_type):
        self.set_uniform.append((str(name), load_pattern, value, direction, replace, csys, item_type))
        return 0

    def GetLoadSurfacePressure(self, name, *args):
        return (0, [], [], [], [], [], 0)

    def GetLoadTemperature(self, name, *args):
        return (0, [], [], [], [], [], 0)

    def GetLoadPorePressure(self, name, *args):
        return (0, [], [], [], [], 0)

    def GetLoadStrain(self, name, *args):
        return (0, [], [], [], [], [], 0)

    def GetLoadRotate(self, name, *args):
        return (0, [], [], [], 0)

    def GetLoadUniformToFrame(self, name, *args):
        loads = self.uniform_to_frame_loads.get(str(name), [])
        return (
            len(loads),
            [str(name)] * len(loads),
            [load["load_pattern"] for load in loads],
            [load["csys"] for load in loads],
            [load["direction"] for load in loads],
            [load["value"] for load in loads],
            [load["dist_type"] for load in loads],
            0,
        )

    def SetLoadUniformToFrame(
        self,
        name,
        load_pattern,
        value,
        direction,
        dist_type,
        replace,
        csys,
        item_type,
    ):
        self.set_uniform_to_frame.append(
            (str(name), load_pattern, value, direction, dist_type, replace, csys, item_type)
        )
        return 0

    def GetLoadWindPressure_1(self, name, *args):
        return (0, [], [], [], [], 0)


class _FakeModel:
    def __init__(self):
        self.AreaObj = _FakeAreaObj()


def test_parse_args_accepts_diagonal_option():
    args = _parse_args(["--diagonal", "24"])

    assert args.diagonal == "24"


def test_parse_args_accepts_counterclockwise_direction_option():
    args = _parse_args(["--direction", "counterclockwise"])

    assert args.diagonal == "24"


def test_parse_args_uses_editable_direct_run_diagonal_by_default():
    args = _parse_args([])

    assert args.diagonal == DIRECT_RUN_DIAGONAL


def test_main_accepts_direct_diagonal_argument(monkeypatch):
    calls = {}

    def fake_run(area_names=None, diagonal="13"):
        calls["area_names"] = area_names
        calls["diagonal"] = diagonal
        return {"ok": True}

    monkeypatch.setattr(split_mod, "run", fake_run)

    result = main(diagonal="24")

    assert result == {"ok": True}
    assert calls == {"area_names": None, "diagonal": "24"}


def test_main_accepts_direct_chinese_direction_argument(monkeypatch):
    calls = {}

    def fake_run(area_names=None, diagonal=None, direction=None):
        calls["area_names"] = area_names
        calls["diagonal"] = diagonal
        calls["direction"] = direction
        return {"ok": True}

    monkeypatch.setattr(split_mod, "run", fake_run)

    result = main(direction="逆时针")

    assert result == {"ok": True}
    assert calls == {"area_names": None, "diagonal": None, "direction": "逆时针"}


def test_split_quad_area_creates_two_triangles_copies_loads_groups_and_deletes_source():
    model = _FakeModel()

    summary = split_selected_quad_areas(model, area_names=["A1"])

    assert summary["areas_total"] == 1
    assert summary["areas_split"] == 1
    assert summary["failed"] == []
    assert model.AreaObj.added == [
        ("A1-1", ["P1", "P2", "P3"], "SLAB200"),
        ("A1-2", ["P1", "P3", "P4"], "SLAB200"),
    ]
    assert model.AreaObj.group_assignments == [
        ("A1-1", "Roof", False, 0),
        ("A1-2", "Roof", False, 0),
    ]
    assert model.AreaObj.set_uniform == [
        ("A1-1", "DEAD", -2.5, 10, False, "Global", 0),
        ("A1-2", "DEAD", -2.5, 10, False, "Global", 0),
    ]
    assert model.AreaObj.set_uniform_to_frame == [
        ("A1-1", "LIVE", -1.0, 10, 2, False, "Global", 0),
        ("A1-2", "LIVE", -1.0, 10, 2, False, "Global", 0),
    ]
    assert model.AreaObj.deleted == [("A1", 0)]


def test_split_quad_area_can_use_point_2_to_4_diagonal():
    model = _FakeModel()

    summary = split_selected_quad_areas(model, area_names=["A1"], diagonal="24")

    assert summary["areas_split"] == 1
    assert summary["failed"] == []
    assert model.AreaObj.added == [
        ("A1-1", ["P1", "P2", "P4"], "SLAB200"),
        ("A1-2", ["P2", "P3", "P4"], "SLAB200"),
    ]
    assert model.AreaObj.deleted == [("A1", 0)]


def test_split_quad_area_can_use_counterclockwise_direction():
    model = _FakeModel()

    summary = split_selected_quad_areas(
        model,
        area_names=["A1"],
        direction="counterclockwise",
    )

    assert summary["areas_split"] == 1
    assert summary["failed"] == []
    assert model.AreaObj.added == [
        ("A1-1", ["P1", "P2", "P4"], "SLAB200"),
        ("A1-2", ["P2", "P3", "P4"], "SLAB200"),
    ]


def test_split_quad_area_skips_when_target_name_exists_and_keeps_source():
    model = _FakeModel()
    model.AreaObj.names.add("A1-1")

    summary = split_selected_quad_areas(model, area_names=["A1"])

    assert summary["areas_split"] == 0
    assert summary["failed"] == [("A1", "target area already exists: A1-1")]
    assert model.AreaObj.added == []
    assert model.AreaObj.deleted == []


def test_split_quad_area_skips_non_quad_area_and_keeps_source():
    model = _FakeModel()
    model.AreaObj.points["A1"] = ["P1", "P2", "P3"]

    summary = split_selected_quad_areas(model, area_names=["A1"])

    assert summary["areas_split"] == 0
    assert summary["areas_skipped"] == 1
    assert summary["targets_created"] == 0
    assert summary["failed"] == [("A1", "source area is not a quad: 3 points")]
    assert model.AreaObj.added == []
    assert model.AreaObj.deleted == []
