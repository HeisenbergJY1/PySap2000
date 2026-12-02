
import pytest as _pytest
_pytest.importorskip('examples.delete_unused_frame_sections', reason="Optional workstation example is not included in this checkout")

# -*- coding: utf-8 -*-

from examples.delete_unused_frame_sections import (
    delete_unused_frame_sections,
    find_unused_frame_sections,
)


class _FakeTable:
    def __init__(self, rows):
        self._rows = rows
        self.num_records = len(rows)

    def to_dict_list(self):
        return list(self._rows)


class _FakeDatabaseTables:
    def __init__(self, table):
        self._table = table

    def get_table_for_display(self, model, table_key):
        assert table_key == "Frame Section Assignments"
        return self._table


class _FakePropFrame:
    def __init__(self):
        self.deleted = []
        self.names = [
            "Default",
            "UsedRect",
            "UsedVar",
            "UsedStart",
            "UsedEnd",
            "UnusedVar",
            "UnusedChild",
            "UnusedRect",
        ]
        self.section_types = {
            "UsedVar": 14,
            "UnusedVar": 14,
        }
        self.nonprismatic = {
            "UsedVar": (1, ["UsedStart"], ["UsedEnd"], [], [], [], [], 0, "", "", 0),
            "UnusedVar": (1, ["UnusedChild"], ["UnusedChild"], [], [], [], [], 0, "", "", 0),
        }

    def GetNameList(self, *args):
        return (len(self.names), list(self.names), 0)

    def GetTypeOAPI(self, name):
        return (self.section_types.get(name, 1), 0)

    def GetNonPrismatic(self, name, *args):
        return self.nonprismatic.get(name, (0, [], [], [], [], [], [], 0, "", "", 1))

    def Delete(self, name):
        self.deleted.append(name)
        return 0


class _FakeFrameObjNoArgNameList:
    def __init__(self, assignments):
        self.assignments = dict(assignments)

    def GetNameList(self, *args):
        if args:
            raise TypeError("GetNameList takes no arguments")
        names = list(self.assignments)
        return (len(names), names, 0)

    def GetSection(self, frame_name, *args):
        return (self.assignments[str(frame_name)], "", 0)


class _FakeModel:
    def __init__(self):
        self.PropFrame = _FakePropFrame()
        self.locked = True
        self.lock_changes = []

    def GetModelIsLocked(self):
        return self.locked

    def SetModelIsLocked(self, locked):
        self.lock_changes.append(locked)
        self.locked = locked
        return 0


def test_find_unused_frame_sections_keeps_used_variable_children(monkeypatch):
    model = _FakeModel()
    table = _FakeTable([
        {"Frame": "F1", "AnalSect": "UsedRect", "AutoSelect": ""},
        {"Frame": "F2", "AnalSect": "UsedVar", "AutoSelect": ""},
    ])

    monkeypatch.setattr(
        "examples.delete_unused_frame_sections.DatabaseTables",
        _FakeDatabaseTables(table),
    )

    summary = find_unused_frame_sections(model)

    assert summary["sections_total"] == 8
    assert summary["used_sections"] == ["UsedEnd", "UsedRect", "UsedStart", "UsedVar"]
    assert summary["protected_sections"] == ["Default"]
    assert summary["unused_sections"] == ["UnusedChild", "UnusedRect", "UnusedVar"]


def test_find_unused_frame_sections_falls_back_to_no_arg_frame_name_list(monkeypatch):
    model = _FakeModel()
    model.FrameObj = _FakeFrameObjNoArgNameList(
        {"F1": "UsedRect", "F2": "UsedVar"}
    )

    monkeypatch.setattr(
        "examples.delete_unused_frame_sections.DatabaseTables",
        _FakeDatabaseTables(None),
    )

    summary = find_unused_frame_sections(model)

    assert summary["used_source"] == "frame_objects"
    assert summary["used_sections"] == ["UsedEnd", "UsedRect", "UsedStart", "UsedVar"]
    assert summary["unused_sections"] == ["UnusedChild", "UnusedRect", "UnusedVar"]


def test_delete_unused_frame_sections_orders_variables_first_and_restores_lock(monkeypatch):
    model = _FakeModel()
    table = _FakeTable([
        {"Frame": "F1", "AnalSect": "UsedRect", "AutoSelect": ""},
        {"Frame": "F2", "AnalSect": "UsedVar", "AutoSelect": ""},
    ])

    monkeypatch.setattr(
        "examples.delete_unused_frame_sections.DatabaseTables",
        _FakeDatabaseTables(table),
    )

    summary = delete_unused_frame_sections(model)

    assert model.PropFrame.deleted == ["UnusedVar", "UnusedChild", "UnusedRect"]
    assert model.lock_changes == [False, True]
    assert summary["deleted_sections"] == ["UnusedVar", "UnusedChild", "UnusedRect"]
    assert summary["failed_sections"] == []


def test_delete_unused_frame_sections_dry_run_does_not_unlock_or_delete(monkeypatch):
    model = _FakeModel()
    table = _FakeTable([
        {"Frame": "F1", "AnalSect": "UsedRect", "AutoSelect": ""},
    ])

    monkeypatch.setattr(
        "examples.delete_unused_frame_sections.DatabaseTables",
        _FakeDatabaseTables(table),
    )

    summary = delete_unused_frame_sections(model, dry_run=True)

    assert model.PropFrame.deleted == []
    assert model.lock_changes == []
    assert summary["dry_run"] is True
    assert summary["deleted_sections"] == []
