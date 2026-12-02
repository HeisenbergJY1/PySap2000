# -*- coding: utf-8 -*-
from PySap2000.database_tables import DatabaseTables, TableData


class _FakeDatabaseTables:
    def __init__(self, display_results, available_tables=None):
        self.display_results = list(display_results)
        self.available_tables = available_tables or []
        self.calls = []

    def GetAvailableTables(self, _n, _keys, _names, _types):
        count = len(self.available_tables)
        keys = [item[0] for item in self.available_tables]
        names = [item[1] for item in self.available_tables]
        types = [item[2] for item in self.available_tables]
        return (count, keys, names, types, 0)

    def GetTableForDisplayArray(self, table_key, field_keys, group_name, table_version, included_fields, number_records, table_data):
        self.calls.append((table_key, list(field_keys), group_name, table_version, list(included_fields), number_records, list(table_data)))
        return self.display_results.pop(0)


class _FakeModel:
    def __init__(self, database_tables):
        self.DatabaseTables = database_tables


def test_get_table_for_display_uses_empty_field_request_before_legacy_blank():
    db = _FakeDatabaseTables(
        display_results=[
            ([], 0, [], 0, [], -96),
            ([""], 3, ["Joint", "XorR"], 1, ["J1", "0.0"], 0),
        ],
        available_tables=[("Joint Coordinates", "Joint Coordinates", 1)],
    )
    model = _FakeModel(db)
    DatabaseTables.clear_table_cache(model)

    table = DatabaseTables.get_table_for_display(model, "Joint Coordinates")

    assert isinstance(table, TableData)
    assert db.calls[0][1] == []
    assert db.calls[1][1] == [""]
    assert table.field_keys == ["Joint", "XorR"]
    assert table.num_records == 1
    assert table.get_value(0, "Joint") == "J1"


def test_get_table_for_display_parses_comtypes_style_payload_with_input_fields_prefix():
    db = _FakeDatabaseTables(
        display_results=[
            (["Joint"], 7, ["Joint", "U1"], 2, ["J1", "0.1", "J2", "0.2"], 0),
        ],
        available_tables=[("Joint Displacements", "Joint Displacements", 1)],
    )
    model = _FakeModel(db)
    DatabaseTables.clear_table_cache(model)

    table = DatabaseTables.get_table_for_display(model, "Joint Displacements", ["Joint"])

    assert table.table_version == 7
    assert table.field_keys == ["Joint", "U1"]
    assert table.num_records == 2
    assert table.get_value(1, "U1") == "0.2"


def test_resolve_table_key_uses_available_table_cache_for_suffix_match():
    db = _FakeDatabaseTables(
        display_results=[
            (5, ["Material", "E1"], 1, ["Q355B", "206000000000"], 0),
        ],
        available_tables=[
            ("Material Properties 02 - Basic Mechanical Properties", "Material Properties 02 - Basic Mechanical Properties", 1),
        ],
    )
    model = _FakeModel(db)
    DatabaseTables.clear_table_cache(model)

    resolved = DatabaseTables.resolve_table_key(model, "Basic Mechanical Properties")
    table = DatabaseTables.get_table_for_display(model, "Basic Mechanical Properties")

    assert resolved == "Material Properties 02 - Basic Mechanical Properties"
    assert db.calls[0][0] == "Material Properties 02 - Basic Mechanical Properties"
    assert table.get_value(0, "Material") == "Q355B"


def test_get_table_for_display_short_circuits_when_available_tables_prove_key_missing():
    db = _FakeDatabaseTables(
        display_results=[],
        available_tables=[("Joint Coordinates", "Joint Coordinates", 1)],
    )
    model = _FakeModel(db)
    DatabaseTables.clear_table_cache(model)

    resolved = DatabaseTables.resolve_table_key(model, "Definitely Missing Table")
    table = DatabaseTables.get_table_for_display(model, "Definitely Missing Table")

    assert resolved == ""
    assert table is None
    assert db.calls == []
