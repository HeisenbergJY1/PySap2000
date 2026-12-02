"""Direct core writes must invalidate read-scope catalogs, even on failure."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from PySap2000.database_tables import DatabaseTables
from PySap2000.structure_core import Frame
from PySap2000._creation import creation_scope, creation_names


@pytest.mark.parametrize("outcome", [0, 7, RuntimeError("native partial failure")])
def test_direct_frame_assignment_invalidates_catalog_before_native_attempt(outcome):
    keys = ["Before"]
    def available(*args):
        return len(keys), keys[:], keys[:], [1] * len(keys), 0
    def write(*args):
        keys.append("Frame Section Assignments")
        if isinstance(outcome, Exception):
            raise outcome
        return outcome
    model = SimpleNamespace(
        DatabaseTables=SimpleNamespace(GetAvailableTables=Mock(side_effect=available)),
        PropFrame=SimpleNamespace(GetNameList=Mock(return_value=(1, ["S"], 0))),
        FrameObj=SimpleNamespace(SetSection=write),
    )
    with DatabaseTables.read_scope(model):
        assert DatabaseTables.get_available_table_keys(model) == ["Before"]
        if isinstance(outcome, Exception):
            with pytest.raises(RuntimeError): Frame(no="F", section="S")._update(model)
        else:
            assert Frame(no="F", section="S")._update(model) == outcome
        assert DatabaseTables.get_available_table_keys(model) == keys
    assert model.DatabaseTables.GetAvailableTables.call_count == 2


@pytest.mark.parametrize("action", ["delete", "rename"])
def test_direct_core_name_mutation_invalidates_active_names(action):
    current = {"F"}
    def names(*args):
        return len(current), sorted(current), 0
    def delete(name):
        current.remove(name)
        return 0
    def rename(old, new):
        current.remove(old)
        current.add(new)
        return 0
    model = SimpleNamespace(FrameObj=SimpleNamespace(GetNameList=names, Delete=delete, ChangeName=rename))
    with creation_scope(model):
        assert creation_names(model, "FrameObj") == {"F"}
        if action == "delete": Frame(no="F")._delete(model)
        else: Frame(no="F").change_name(model, "G")
        assert creation_names(model, "FrameObj") == current
