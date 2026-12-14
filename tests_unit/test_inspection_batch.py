"""Bulk reads for large models should have bounded native-call growth."""
from types import SimpleNamespace

import pytest

from PySap2000.database_tables import DatabaseTables
from PySap2000.exceptions import COMError
from PySap2000.inspection import members
from PySap2000.structure_core import Frame


class TableBatchModel:
    def __init__(self, count):
        self.calls = []
        names = [f"F{i:05d}" for i in range(count)]
        self.FrameObj = SimpleNamespace(GetNameList=lambda *_: (len(names), names, 0))
        frame_rows = [{"Frame": name, "JointI": f"P{i}", "JointJ": f"P{i+1}"}
                      for i, name in enumerate(names)]
        assignment_rows = [{"Frame": name, "AnalSect": "S", "AutoSelect": ""} for name in names]
        joint_rows = [{"Joint": f"P{i}", "XorR": str(i), "Y": "0", "Z": "0", "CoordSys": "Global"}
                      for i in range(count + 1)]
        self.tables = {
            "Connectivity - Frame": frame_rows,
            "Frame Section Assignments": assignment_rows,
            "Joint Coordinates": joint_rows,
        }
        keys = list(self.tables)
        self.DatabaseTables = SimpleNamespace(
            GetAvailableTables=lambda *_: (len(keys), keys, keys, [1] * len(keys), 0),
            GetTableForDisplayArray=self._read_table,
        )

    def _read_table(self, key, requested, *_):
        self.calls.append(("table", key))
        if hasattr(self, "SelectObj"):
            self.SelectObj.ClearSelection()
        rows = self.tables[key]
        fields = list(requested)
        flat = [row[field] for row in rows for field in fields]
        return 1, fields, len(rows), flat, 0


def _attach_point_selection(model):
    selection = [(1, "P0")]

    def get_selected(*_):
        codes, names = zip(*selection) if selection else ((), ())
        return len(selection), codes, names, 0

    def set_point_selected(name, selected):
        item = (1, name)
        if selected and item not in selection:
            selection.append(item)
        elif not selected and item in selection:
            selection.remove(item)
        return 0

    model.SelectObj = SimpleNamespace(
        GetSelected=get_selected,
        ClearSelection=lambda: selection.clear() or 0,
    )
    model.PointObj = SimpleNamespace(SetSelected=set_point_selected)
    return selection


@pytest.mark.smoke
def test_ten_thousand_frame_geometry_uses_bounded_validated_table_reads():
    model = TableBatchModel(10_000)
    result = members.read_frames(model)
    assert len(result) == 10_000
    assert result[0].no == "F00000" and result[-1].no == "F09999"
    assert result[4321].length == pytest.approx(1.0)
    assert model.calls == [
        ("table", "Connectivity - Frame"),
        ("table", "Frame Section Assignments"),
        ("table", "Joint Coordinates"),
    ]


def test_bulk_frame_geometry_keeps_offline_object_fallback(monkeypatch):
    model = SimpleNamespace(DatabaseTables=None)
    monkeypatch.setattr(Frame, "get_name_list", lambda model: ["F1"])
    monkeypatch.setattr(members, "_frame", lambda model, name, cache: Frame(
        no=name, start_point="A", end_point="B", section="S", length=2.0))
    assert members.read_frames(model)[0].length == 2.0


def test_database_table_batch_restores_exact_active_selection():
    model = TableBatchModel(1)
    selection = _attach_point_selection(model)

    result = members.read_frames(model)

    assert len(result) == 1
    assert selection == [(1, "P0")]
    assert [event for event in model.calls if event[0] == "table"] == [
        ("table", "Connectivity - Frame"),
        ("table", "Frame Section Assignments"),
        ("table", "Joint Coordinates"),
    ]


def test_direct_display_table_read_restores_exact_active_selection():
    model = TableBatchModel(1)
    selection = _attach_point_selection(model)

    table = DatabaseTables.get_table_for_display(
        model, "Connectivity - Frame", ["Frame", "JointI", "JointJ"], required=True
    )

    assert table.num_records == 1
    assert selection == [(1, "P0")]


def test_failed_table_read_still_restores_active_selection():
    model = TableBatchModel(1)
    selection = _attach_point_selection(model)

    def failed_table_read(*_):
        model.SelectObj.ClearSelection()
        return 0, [], 0, [], 9

    model.DatabaseTables.GetTableForDisplayArray = failed_table_read
    with pytest.raises(COMError):
        members.read_frames(model)

    assert selection == [(1, "P0")]