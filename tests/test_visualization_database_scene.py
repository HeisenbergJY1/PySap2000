# -*- coding: utf-8 -*-

from __future__ import annotations

from PySap2000.visualization.database_scene import extract_scene_from_database_tables


class FakeTable:
    def __init__(self, rows):
        self._rows = rows

    def to_dict_list(self):
        return [dict(row) for row in self._rows]


def test_extract_scene_from_database_tables_uses_batch_tables(monkeypatch):
    calls: list[str] = []
    tables = {
        "Joint Coordinates": FakeTable(
            [
                {"Joint": "A", "XorR": "0", "Y": "0", "Z": "0"},
                {"Joint": "B", "XorR": "4", "Y": "0", "Z": "3"},
                {"Joint": "C", "XorR": "4", "Y": "5", "Z": "3"},
            ]
        ),
        "Connectivity - Frame": FakeTable(
            [
                {"Frame": "F1", "JointI": "A", "JointJ": "B"},
            ]
        ),
        "Frame Section Assignments": FakeTable(
            [
                {"Frame": "F1", "AnalSect": "R1"},
            ]
        ),
        "Connectivity - Area": FakeTable(
            [
                {"Area": "A1", "Joint1": "A", "Joint2": "B", "Joint3": "C"},
            ]
        ),
        "Area Section Assignments": FakeTable(
            [
                {"Area": "A1", "Section": "Slab"},
            ]
        ),
    }

    def fake_get_table_for_display(model, table_key, field_keys=None, group_name=""):
        del model, field_keys, group_name
        calls.append(table_key)
        return tables.get(table_key)

    from PySap2000.visualization import database_scene

    monkeypatch.setattr(database_scene.DatabaseTables, "get_table_for_display", fake_get_table_for_display)

    scene = extract_scene_from_database_tables(object(), model_name="Batch Demo", units="kN-m-C")

    assert [node.name for node in scene.nodes] == ["A", "B", "C"]
    assert scene.frames[0].name == "F1"
    assert scene.frames[0].start_node == "A"
    assert scene.frames[0].end_node == "B"
    assert scene.frames[0].section_name == "R1"
    assert scene.areas[0].points == ("A", "B", "C")
    assert scene.areas[0].section_name == "Slab"
    assert scene.metadata.model_name == "Batch Demo"
    assert calls == [
        "Joint Coordinates",
        "Connectivity - Frame",
        "Frame Section Assignments",
        "Connectivity - Area",
        "Area Section Assignments",
    ]
