# -*- coding: utf-8 -*-
"""Pure tests for the quad Area grouping example script."""

import pytest as _pytest
_pytest.importorskip('examples.select_quad_areas_to_group', reason="Optional workstation example is not included in this checkout")


from types import SimpleNamespace


class FakeGroupDef:
    def __init__(self):
        self.created_groups = []

    def SetGroup(self, *args):
        self.created_groups.append(args)
        return 0


class FakeAreaObj:
    def __init__(self, points_by_area):
        self.points_by_area = points_by_area
        self.group_assignments = []

    def GetNameList(self, number_names, names):
        area_names = list(self.points_by_area)
        return len(area_names), area_names, 0

    def GetPoints(self, area_name, *args):
        points = self.points_by_area[area_name]
        return len(points), points, 0

    def SetGroupAssign(self, area_name, group_name, remove, item_type):
        self.group_assignments.append((area_name, group_name, remove, item_type))
        return 0


def test_add_quad_areas_to_group_assigns_only_four_point_areas():
    from examples.select_quad_areas_to_group import (
        DEFAULT_GROUP_NAME,
        add_quad_areas_to_group,
    )

    area_obj = FakeAreaObj(
        {
            "A1": ["P1", "P2", "P3", "P4"],
            "A2": ["P1", "P2", "P3"],
            "A3": ["P1", "P2", "P3", "P4", "P5"],
            "A4": ["P5", "P6", "P7", "P8"],
        }
    )
    group_def = FakeGroupDef()
    model = SimpleNamespace(AreaObj=area_obj, GroupDef=group_def)

    summary = add_quad_areas_to_group(model)

    assert summary["group_name"] == DEFAULT_GROUP_NAME
    assert summary["areas_total"] == 4
    assert summary["quad_areas"] == 2
    assert summary["assigned"] == 2
    assert summary["skipped_non_quad"] == 2
    assert summary["failed"] == []
    assert area_obj.group_assignments == [
        ("A1", DEFAULT_GROUP_NAME, False, 0),
        ("A4", DEFAULT_GROUP_NAME, False, 0),
    ]
    assert group_def.created_groups[0][0] == DEFAULT_GROUP_NAME


def test_add_quad_areas_to_group_reports_assignment_failures():
    from examples.select_quad_areas_to_group import add_quad_areas_to_group

    class FailingAreaObj(FakeAreaObj):
        def SetGroupAssign(self, area_name, group_name, remove, item_type):
            super().SetGroupAssign(area_name, group_name, remove, item_type)
            return 7

    area_obj = FailingAreaObj({"A1": ["P1", "P2", "P3", "P4"]})
    model = SimpleNamespace(AreaObj=area_obj, GroupDef=FakeGroupDef())

    summary = add_quad_areas_to_group(model, group_name="MY_QUADS")

    assert summary["quad_areas"] == 1
    assert summary["assigned"] == 0
    assert summary["failed"] == [("A1", "set group failed: ret=7")]
