# -*- coding: utf-8 -*-

from __future__ import annotations

import pytest


delete_mod = pytest.importorskip(
    "examples.delete_geometry_and_groups",
    reason="Optional workstation example is not included in this checkout",
)


class _FakeArea:
    @classmethod
    def get_name_list(cls, model):
        return list(model.area_names)

    def __init__(self, no=None, **kwargs):
        self.no = str(no)

    def _delete(self, model):
        model.calls.append(("area_delete", self.no))
        if self.no in model.area_failures:
            return 1
        if self.no in model.area_names:
            model.area_names.remove(self.no)
        model.point_names = [name for name in model.point_names if name != "P2"]
        return 0


class _FakeFrame:
    @classmethod
    def get_name_list(cls, model):
        return list(model.frame_names)

    def __init__(self, no=None, **kwargs):
        self.no = str(no)

    def _delete(self, model):
        model.calls.append(("frame_delete", self.no))
        if self.no in model.frame_failures:
            return 1
        if self.no in model.frame_names:
            model.frame_names.remove(self.no)
        model.point_names = [name for name in model.point_names if name != "P2"]
        return 0


class _FakePoint:
    @classmethod
    def get_name_list(cls, model):
        return list(model.point_names)

    def __init__(self, no=None, **kwargs):
        self.no = str(no)

    def get_special_point(self, model):
        return self.no in model.special_points

    def _delete(self, model):
        model.calls.append(("point_delete_special", self.no))
        if self.no in model.point_failures:
            return 1
        if self.no in model.point_names:
            model.point_names.remove(self.no)
        model.special_points.discard(self.no)
        return 0


class _FakeGroup:
    @classmethod
    def get_name_list(cls, model):
        return list(model.group_names)

    def __init__(self, name="", **kwargs):
        self.name = str(name)

    def clear(self, model):
        model.calls.append(("group_clear", self.name))
        if self.name in model.group_clear_failures:
            return 1
        return 0

    def _delete(self, model):
        model.calls.append(("group_delete", self.name))
        if self.name in model.group_delete_failures:
            return 1
        if self.name in model.group_names:
            model.group_names.remove(self.name)
        return 0


class _FakeSectCut:
    def __init__(self, model):
        self.model = model

    def GetNameList(self, number_names, names):
        return [len(self.model.section_cut_names), list(self.model.section_cut_names), 0]

    def Delete(self, name):
        self.model.calls.append(("section_cut_delete", str(name)))
        if name in self.model.section_cut_delete_failures:
            return 1
        if name in self.model.section_cut_names:
            self.model.section_cut_names.remove(name)
        return 0


class _FakeModel:
    def __init__(self):
        self.area_names = ["A1"]
        self.frame_names = ["F1"]
        self.point_names = ["P1", "P2"]
        self.group_names = ["ALL", "G1"]
        self.constraint_names = ["1000549", "2000471", "NULL"]
        self.section_cut_names = ["SC1", "SC2"]
        self.point_constraint_assignments = {"P1": ["1000549"], "P2": ["2000471"]}
        self.special_points = {"P1"}
        self.area_failures = set()
        self.frame_failures = set()
        self.point_failures = set()
        self.point_constraint_failures = set()
        self.constraint_delete_failures = set()
        self.section_cut_delete_failures = set()
        self.group_clear_failures = set()
        self.group_delete_failures = set()
        self.locked = True
        self.lock_changes = []
        self.calls = []
        self.SectCut = _FakeSectCut(self)

    def GetModelIsLocked(self):
        return self.locked

    def SetModelIsLocked(self, locked):
        self.locked = locked
        self.lock_changes.append(locked)
        return 0


def _patch_api(monkeypatch):
    monkeypatch.setattr(delete_mod, "Area", _FakeArea)
    monkeypatch.setattr(delete_mod, "Frame", _FakeFrame)
    monkeypatch.setattr(delete_mod, "Point", _FakePoint)
    monkeypatch.setattr(delete_mod, "Group", _FakeGroup)
    monkeypatch.setattr(
        delete_mod,
        "get_constraint_name_list",
        lambda model: list(model.constraint_names),
        raising=False,
    )

    def fake_get_point_constraint(model, point_name):
        return [
            type("PointConstraint", (), {"constraint_name": constraint_name})()
            for constraint_name in model.point_constraint_assignments.get(point_name, [])
        ]

    def fake_delete_point_constraint(model, point_name):
        model.calls.append(("point_constraint_delete", point_name))
        if point_name in model.point_constraint_failures:
            return 1
        model.point_constraint_assignments.pop(point_name, None)
        return 0

    def fake_delete_constraint(model, name):
        model.calls.append(("constraint_delete", name))
        if name in model.constraint_delete_failures:
            return False
        if name in model.constraint_names:
            model.constraint_names.remove(name)
        return True

    monkeypatch.setattr(
        delete_mod, "get_point_constraint", fake_get_point_constraint, raising=False
    )
    monkeypatch.setattr(
        delete_mod, "delete_point_constraint", fake_delete_point_constraint, raising=False
    )
    monkeypatch.setattr(delete_mod, "delete_constraint", fake_delete_constraint, raising=False)


def test_parse_args_defaults_to_preview_and_accepts_execute_flag():
    args = delete_mod._parse_args([])
    assert args.execute is False

    args = delete_mod._parse_args(["--execute"])
    assert args.execute is True


def test_cleanup_model_preview_lists_targets_without_deleting(monkeypatch):
    model = _FakeModel()
    _patch_api(monkeypatch)

    summary = delete_mod.cleanup_model(model, execute=False)

    assert model.calls == []
    assert model.lock_changes == []
    assert summary["execute"] is False
    assert summary["areas_initial"] == ["A1"]
    assert summary["frames_initial"] == ["F1"]
    assert summary["points_initial"] == ["P1", "P2"]
    assert summary["special_points"] == ["P1"]
    assert summary["point_constraints_initial"] == [("P1", "1000549"), ("P2", "2000471")]
    assert summary["point_constraints_cleared"] == []
    assert summary["constraints_initial"] == ["1000549", "2000471", "NULL"]
    assert summary["constraints_deleted"] == []
    assert summary["section_cuts_initial"] == ["SC1", "SC2"]
    assert summary["section_cuts_deleted"] == []
    assert summary["points_deleted"] == []
    assert summary["points_remaining"] == ["P1", "P2"]
    assert summary["protected_groups"] == ["ALL"]
    assert summary["groups_initial"] == ["ALL", "G1"]
    assert summary["groups_deleted"] == []


def test_cleanup_model_execute_deletes_geometry_special_points_and_groups_in_order(monkeypatch):
    model = _FakeModel()
    _patch_api(monkeypatch)

    summary = delete_mod.cleanup_model(model, execute=True)

    assert model.lock_changes == [False, True]
    assert model.calls == [
        ("area_delete", "A1"),
        ("frame_delete", "F1"),
        ("point_constraint_delete", "P1"),
        ("point_delete_special", "P1"),
        ("constraint_delete", "1000549"),
        ("constraint_delete", "2000471"),
        ("constraint_delete", "NULL"),
        ("section_cut_delete", "SC1"),
        ("section_cut_delete", "SC2"),
        ("group_clear", "G1"),
        ("group_delete", "G1"),
    ]
    assert summary["execute"] is True
    assert summary["areas_deleted"] == ["A1"]
    assert summary["frames_deleted"] == ["F1"]
    assert summary["point_constraints_initial"] == [("P1", "1000549"), ("P2", "2000471")]
    assert summary["point_constraints_cleared"] == ["P1"]
    assert summary["points_deleted"] == ["P1"]
    assert summary["constraints_initial"] == ["1000549", "2000471", "NULL"]
    assert summary["constraints_deleted"] == ["1000549", "2000471", "NULL"]
    assert summary["section_cuts_initial"] == ["SC1", "SC2"]
    assert summary["section_cuts_deleted"] == ["SC1", "SC2"]
    assert summary["points_remaining"] == []
    assert summary["protected_groups"] == ["ALL"]
    assert summary["groups_deleted"] == ["G1"]


def test_cleanup_model_continues_after_delete_failure(monkeypatch):
    model = _FakeModel()
    model.area_failures.add("A1")
    _patch_api(monkeypatch)

    summary = delete_mod.cleanup_model(model, execute=True)

    assert ("area_delete", "A1") in model.calls
    assert ("frame_delete", "F1") in model.calls
    assert ("point_constraint_delete", "P1") in model.calls
    assert ("point_delete_special", "P1") in model.calls
    assert ("constraint_delete", "1000549") in model.calls
    assert ("section_cut_delete", "SC1") in model.calls
    assert ("group_delete", "G1") in model.calls
    assert summary["area_failures"] == [("A1", "delete returned 1")]
    assert summary["frames_deleted"] == ["F1"]
    assert summary["constraints_deleted"] == ["1000549", "2000471", "NULL"]
    assert summary["section_cuts_deleted"] == ["SC1", "SC2"]
    assert summary["groups_deleted"] == ["G1"]


def test_cleanup_model_continues_to_groups_after_constraint_failure(monkeypatch):
    model = _FakeModel()
    model.constraint_delete_failures.add("NULL")
    _patch_api(monkeypatch)

    summary = delete_mod.cleanup_model(model, execute=True)

    assert ("constraint_delete", "NULL") in model.calls
    assert ("group_clear", "G1") in model.calls
    assert ("group_delete", "G1") in model.calls
    assert summary["constraints_deleted"] == ["1000549", "2000471"]
    assert summary["constraint_failures"] == [("NULL", "delete returned False")]
    assert summary["groups_deleted"] == ["G1"]


def test_cleanup_model_continues_to_groups_after_section_cut_failure(monkeypatch):
    model = _FakeModel()
    model.section_cut_delete_failures.add("SC2")
    _patch_api(monkeypatch)

    summary = delete_mod.cleanup_model(model, execute=True)

    assert ("section_cut_delete", "SC2") in model.calls
    assert ("group_clear", "G1") in model.calls
    assert ("group_delete", "G1") in model.calls
    assert summary["section_cuts_deleted"] == ["SC1"]
    assert summary["section_cut_failures"] == [("SC2", "delete returned 1")]
    assert summary["groups_deleted"] == ["G1"]
