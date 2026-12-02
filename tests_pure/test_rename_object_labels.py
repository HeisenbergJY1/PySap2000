# -*- coding: utf-8 -*-
"""Pure tests for the object-label rename example script."""

from __future__ import annotations

import pytest as _pytest
_pytest.importorskip('examples.rename_object_labels', reason="Optional workstation example is not included in this checkout")



class FakeObjectApi:
    def __init__(self, names):
        self.names = list(names)
        self.rename_calls = []

    def GetNameList(self, number_names, names):
        return len(self.names), list(self.names), 0

    def ChangeName(self, old_name, new_name):
        self.rename_calls.append((old_name, new_name))
        if old_name not in self.names:
            return 8
        if new_name in self.names:
            return 9

        index = self.names.index(old_name)
        self.names[index] = new_name
        return 0


def test_build_rename_plan_sorts_numeric_names_before_text_names():
    from examples.rename_object_labels import build_rename_plan

    plan = build_rename_plan(["10", "A2", "2", "B1", "3"], prefix="P")

    assert plan == [
        ("2", "P1"),
        ("3", "P2"),
        ("10", "P3"),
        ("A2", "P4"),
        ("B1", "P5"),
    ]


def test_rename_labels_uses_two_phase_rename_to_avoid_name_collisions():
    from examples.rename_object_labels import TEMP_NAME_PREFIX, rename_labels

    api = FakeObjectApi(["2", "P1", "1"])

    summary = rename_labels(api, object_type="Point", prefix="P")

    assert summary["total"] == 3
    assert summary["success_count"] == 3
    assert summary["failed"] == []
    assert api.names == ["P2", "P3", "P1"]
    assert api.rename_calls[:3] == [
        ("1", f"{TEMP_NAME_PREFIX}Point_1"),
        ("2", f"{TEMP_NAME_PREFIX}Point_2"),
        ("P1", f"{TEMP_NAME_PREFIX}Point_3"),
    ]
    assert api.rename_calls[3:] == [
        (f"{TEMP_NAME_PREFIX}Point_1", "P1"),
        (f"{TEMP_NAME_PREFIX}Point_2", "P2"),
        (f"{TEMP_NAME_PREFIX}Point_3", "P3"),
    ]


def test_rename_labels_dry_run_reports_plan_without_mutating_model():
    from examples.rename_object_labels import rename_labels

    api = FakeObjectApi(["9", "3", "X1"])

    summary = rename_labels(api, object_type="Area", prefix="A", dry_run=True)

    assert summary["dry_run"] is True
    assert summary["total"] == 3
    assert summary["success_count"] == 0
    assert summary["planned"] == [
        ("3", "A1"),
        ("9", "A2"),
        ("X1", "A3"),
    ]
    assert summary["failed"] == []
    assert api.names == ["9", "3", "X1"]
    assert api.rename_calls == []
