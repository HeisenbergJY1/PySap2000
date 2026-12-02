"""Metadata caching is opt-in, context-local and bounded by a read operation."""

import asyncio
from contextvars import Context, copy_context
import gc
import weakref

import pytest

from PySap2000.config import config
from PySap2000.database_tables import DatabaseTables, TableData, TableInfo
from PySap2000.exceptions import COMError


class FakeTables:
    def __init__(self, *keys):
        self.keys = list(keys)
        self.available_calls = 0
        self.all_calls = 0
        self.display_calls = 0
        self.available_error = None
        self.available_code = 0
        self.value = "before"

    def GetAvailableTables(self, *args):
        self.available_calls += 1
        if self.available_error is not None:
            raise self.available_error
        return (len(self.keys), self.keys[:], self.keys[:], [1] * len(self.keys), self.available_code)

    def GetAllTables(self, *args):
        self.all_calls += 1
        return (len(self.keys), self.keys[:], self.keys[:], [1] * len(self.keys), 0)

    def GetTableForDisplayArray(self, *args):
        self.display_calls += 1
        return (1, ["Value"], 1, [self.value], 0)

    def ApplyEditedTables(self, *args):
        return (0, 0, 0, 0, "", 0)


class Model:
    def __init__(self, *keys):
        self.DatabaseTables = FakeTables(*keys)


@pytest.fixture(autouse=True)
def reset_cache():
    DatabaseTables.clear_table_cache()
    yield
    DatabaseTables.clear_table_cache()


def test_available_tables_are_fresh_by_default():
    model = Model("Before")
    first = DatabaseTables.get_available_tables(model)
    model.DatabaseTables.keys = ["After"]
    second = DatabaseTables.get_available_tables(model)
    assert first == [TableInfo("Before", "Before", 1, False)]
    assert second == [TableInfo("After", "After", 1, False)]
    assert model.DatabaseTables.available_calls == 2


def test_resolved_keys_are_fresh_by_default():
    model = Model("Before - Coordinates")
    assert DatabaseTables.resolve_table_key(model, "Coordinates") == "Before - Coordinates"
    model.DatabaseTables.keys = ["After - Coordinates"]
    assert DatabaseTables.resolve_table_key(model, "Coordinates") == "After - Coordinates"
    assert model.DatabaseTables.available_calls == 2


def test_missing_key_is_not_remembered_between_calls():
    model = Model("Existing")
    assert DatabaseTables.resolve_table_key(model, "Added") == ""
    model.DatabaseTables.keys.append("Added")
    assert DatabaseTables.resolve_table_key(model, "Added") == "Added"


def test_scope_reuses_metadata_and_releases_it_on_exit():
    model = Model("Joint Coordinates")
    with DatabaseTables.read_scope(model):
        assert DatabaseTables.get_available_table_keys(model) == ["Joint Coordinates"]
        assert DatabaseTables.resolve_table_key(model, "Coordinates") == "Joint Coordinates"
        assert DatabaseTables.resolve_table_key(model, "Coordinates") == "Joint Coordinates"
        assert model.DatabaseTables.available_calls == 1
    model.DatabaseTables.keys = ["Frame Coordinates"]
    assert DatabaseTables.resolve_table_key(model, "Coordinates") == "Frame Coordinates"
    with DatabaseTables.read_scope(model):
        assert DatabaseTables.resolve_table_key(model, "Coordinates") == "Frame Coordinates"
    assert model.DatabaseTables.available_calls == 3


def test_scope_returns_defensive_metadata_copies():
    model = Model("Original")
    with DatabaseTables.read_scope(model):
        first = DatabaseTables.get_available_tables(model)
        first[0].table_key = "Corrupted"
        first[0].table_name = "Corrupted"
        first[0].import_type = 0
        first[0].is_empty = True
        first.clear()
        assert DatabaseTables.get_available_tables(model) == [TableInfo("Original", "Original", 1, False)]
        assert DatabaseTables.resolve_table_key(model, "Original") == "Original"
        assert model.DatabaseTables.available_calls == 1


def test_same_model_nested_scope_reuses_outer_metadata():
    model = Model("Original")
    with DatabaseTables.read_scope(model):
        DatabaseTables.get_available_tables(model)
        with DatabaseTables.read_scope(model):
            assert DatabaseTables.resolve_table_key(model, "Original") == "Original"
        DatabaseTables.get_available_tables(model)
        assert model.DatabaseTables.available_calls == 1


def test_different_models_nest_without_losing_outer_updates():
    first, second = Model("First"), Model("Second")
    with DatabaseTables.read_scope(first):
        with DatabaseTables.read_scope(second):
            DatabaseTables.get_available_tables(first)
            DatabaseTables.get_available_tables(second)
            with DatabaseTables.read_scope(first):
                assert DatabaseTables.resolve_table_key(first, "First") == "First"
        DatabaseTables.get_available_tables(first)
        DatabaseTables.get_available_tables(second)
    assert first.DatabaseTables.available_calls == 1
    assert second.DatabaseTables.available_calls == 2


def test_model_outside_active_scope_remains_fresh():
    scoped, unscoped = Model("Scoped"), Model("Before")
    with DatabaseTables.read_scope(scoped):
        DatabaseTables.get_available_tables(unscoped)
        unscoped.DatabaseTables.keys = ["After"]
        assert DatabaseTables.get_available_table_keys(unscoped) == ["After"]
    assert unscoped.DatabaseTables.available_calls == 2


def test_scope_supports_unhashable_non_weakref_models_by_identity():
    class Adapter:
        __slots__ = ("DatabaseTables",)
        __hash__ = None

        def __init__(self, key):
            self.DatabaseTables = FakeTables(key)

        def __eq__(self, other):
            return True

    first, second = Adapter("First"), Adapter("Second")
    with DatabaseTables.read_scope(first), DatabaseTables.read_scope(second):
        assert DatabaseTables.get_available_table_keys(first) == ["First"]
        assert DatabaseTables.get_available_table_keys(second) == ["Second"]
        assert DatabaseTables.get_available_table_keys(first) == ["First"]
        assert DatabaseTables.get_available_table_keys(second) == ["Second"]
    assert first.DatabaseTables.available_calls == second.DatabaseTables.available_calls == 1


def test_clear_one_model_invalidates_outer_scope_only():
    first, second = Model("First - Coordinates"), Model("Second - Coordinates")
    with DatabaseTables.read_scope(first), DatabaseTables.read_scope(second):
        DatabaseTables.resolve_table_key(first, "Coordinates")
        DatabaseTables.resolve_table_key(second, "Coordinates")
        first.DatabaseTables.keys = ["Changed - Coordinates"]
        DatabaseTables.clear_table_cache(first)
        assert DatabaseTables.resolve_table_key(first, "Coordinates") == "Changed - Coordinates"
        assert DatabaseTables.resolve_table_key(second, "Coordinates") == "Second - Coordinates"
    assert first.DatabaseTables.available_calls == 2
    assert second.DatabaseTables.available_calls == 1


def test_clear_all_invalidates_every_nested_model():
    first, second = Model("First"), Model("Second")
    with DatabaseTables.read_scope(first), DatabaseTables.read_scope(second):
        DatabaseTables.get_available_tables(first)
        DatabaseTables.get_available_tables(second)
        DatabaseTables.clear_table_cache()
        DatabaseTables.get_available_tables(first)
        DatabaseTables.get_available_tables(second)
    assert first.DatabaseTables.available_calls == second.DatabaseTables.available_calls == 2


def test_clearing_a_same_model_nested_scope_does_not_restore_stale_metadata():
    model = Model("Before - Coordinates")
    with DatabaseTables.read_scope(model):
        DatabaseTables.resolve_table_key(model, "Coordinates")
        with DatabaseTables.read_scope(model):
            model.DatabaseTables.keys = ["After - Coordinates"]
            DatabaseTables.clear_table_cache(model)
            assert DatabaseTables.resolve_table_key(model, "Coordinates") == "After - Coordinates"
        assert DatabaseTables.resolve_table_key(model, "Coordinates") == "After - Coordinates"
        assert model.DatabaseTables.available_calls == 2


def test_misses_refresh_metadata_even_inside_scope():
    model = Model("Existing")
    with DatabaseTables.read_scope(model):
        assert DatabaseTables.resolve_table_key(model, "Added") == ""
        model.DatabaseTables.keys.append("Added")
        assert DatabaseTables.resolve_table_key(model, "Added") == "Added"
        assert model.DatabaseTables.available_calls == 2


def test_empty_metadata_fallback_does_not_poison_resolution():
    model = Model()
    with DatabaseTables.read_scope(model):
        assert DatabaseTables.resolve_table_key(model, "Coordinates") == "Coordinates"
        model.DatabaseTables.keys = ["Joint Coordinates"]
        assert DatabaseTables.resolve_table_key(model, "Coordinates") == "Joint Coordinates"
        assert model.DatabaseTables.available_calls == 2


@pytest.mark.parametrize("failure", ["return_code", "exception"])
def test_metadata_failure_fallback_is_retried(failure, monkeypatch):
    monkeypatch.setattr(config, "strict_mode", False)
    model = Model("Joint Coordinates")
    db = model.DatabaseTables
    if failure == "return_code":
        db.available_code = 1
    else:
        db.available_error = RuntimeError("metadata unavailable")
    with DatabaseTables.read_scope(model):
        assert DatabaseTables.resolve_table_key(model, "Coordinates") == "Coordinates"
        db.available_code = 0
        db.available_error = None
        assert DatabaseTables.resolve_table_key(model, "Coordinates") == "Joint Coordinates"
        assert db.available_calls == 2


def test_strict_metadata_failure_propagates_and_cleans_up_scope(monkeypatch):
    monkeypatch.setattr(config, "strict_mode", True)
    model = Model("Original")
    model.DatabaseTables.available_code = 1
    with pytest.raises(COMError), DatabaseTables.read_scope(model):
        DatabaseTables.resolve_table_key(model, "Original")
    model.DatabaseTables.available_code = 0
    DatabaseTables.get_available_tables(model)
    DatabaseTables.get_available_tables(model)
    assert model.DatabaseTables.available_calls == 3


@pytest.mark.parametrize("query", ["Joint Coordinates", " JOINT   coordinates ", "Coordinates", "Joint"])
def test_matching_rules_are_preserved(query):
    model = Model("Joint Coordinates")
    with DatabaseTables.read_scope(model):
        assert DatabaseTables.resolve_table_key(model, query) == "Joint Coordinates"


def test_ambiguous_keys_and_empty_requests_keep_existing_results():
    model = Model("Joint Coordinates", "Frame Coordinates")
    with DatabaseTables.read_scope(model):
        assert DatabaseTables.resolve_table_key(model, " ") == ""
        assert model.DatabaseTables.available_calls == 0
        assert DatabaseTables.resolve_table_key(model, "Coordinates") == ""
        assert DatabaseTables.get_table_for_display(model, "Missing") is None
        assert model.DatabaseTables.display_calls == 0


def test_display_rows_are_never_cached():
    model = Model("Joint Coordinates")
    with DatabaseTables.read_scope(model):
        first = DatabaseTables.get_table_for_display(model, "Coordinates")
        model.DatabaseTables.value = "after"
        second = DatabaseTables.get_table_for_display(model, "Coordinates")
        assert isinstance(first, TableData) and isinstance(second, TableData)
        assert first.data == ["before"]
        assert second.data == ["after"]
        assert first is not second
        assert model.DatabaseTables.available_calls == 1
        assert model.DatabaseTables.display_calls == 2


def test_get_all_metadata_contract_remains_fresh_and_separate():
    model = Model("Before")
    with DatabaseTables.read_scope(model):
        assert DatabaseTables.get_all_tables(model) == [TableInfo("Before", "Before", 1, True)]
        model.DatabaseTables.keys = ["After"]
        assert DatabaseTables.get_all_table_keys(model) == ["After"]
        assert DatabaseTables.get_available_tables(model) == [TableInfo("After", "After", 1, False)]
    assert model.DatabaseTables.all_calls == 2
    assert model.DatabaseTables.available_calls == 1


def test_apply_edited_tables_invalidates_active_scope():
    model = Model("Before - Coordinates")
    with DatabaseTables.read_scope(model):
        DatabaseTables.resolve_table_key(model, "Coordinates")
        model.DatabaseTables.keys = ["After - Coordinates"]
        assert DatabaseTables.apply_edited_tables(model).success
        assert DatabaseTables.resolve_table_key(model, "Coordinates") == "After - Coordinates"
        assert model.DatabaseTables.available_calls == 2


def test_exception_exit_releases_scope():
    model = Model("Before")
    with pytest.raises(RuntimeError, match="operation failed"):
        with DatabaseTables.read_scope(model):
            DatabaseTables.get_available_tables(model)
            raise RuntimeError("operation failed")
    model.DatabaseTables.keys = ["After"]
    assert DatabaseTables.get_available_table_keys(model) == ["After"]
    assert model.DatabaseTables.available_calls == 2


def test_completed_scope_does_not_retain_model():
    model = Model("Original")
    reference = weakref.ref(model)
    with DatabaseTables.read_scope(model):
        DatabaseTables.get_available_tables(model)
        inherited = copy_context()
    del model
    gc.collect()
    assert reference() is None
    assert inherited is not None


def test_independent_context_does_not_inherit_scope():
    model = Model("Original")
    with DatabaseTables.read_scope(model):
        DatabaseTables.get_available_tables(model)
        isolated = Context()
        isolated.run(DatabaseTables.get_available_tables, model)
        isolated.run(DatabaseTables.get_available_tables, model)
        DatabaseTables.get_available_tables(model)
    assert model.DatabaseTables.available_calls == 3


def test_copied_context_metadata_updates_do_not_leak_to_parent():
    model = Model("Before")
    with DatabaseTables.read_scope(model):
        child = copy_context()
        assert child.run(DatabaseTables.get_available_table_keys, model) == ["Before"]
        model.DatabaseTables.keys = ["After"]
        assert DatabaseTables.get_available_table_keys(model) == ["After"]
        assert child.run(DatabaseTables.get_available_table_keys, model) == ["Before"]
    assert model.DatabaseTables.available_calls == 2


def test_copied_context_cannot_use_scope_after_owner_exits():
    model = Model("Before")
    with DatabaseTables.read_scope(model):
        DatabaseTables.get_available_tables(model)
        child = copy_context()
    model.DatabaseTables.keys = ["After"]
    assert child.run(DatabaseTables.get_available_table_keys, model) == ["After"]
    assert model.DatabaseTables.available_calls == 2


def test_clear_invalidates_scopes_in_other_contexts():
    model = Model("Before")
    scope = DatabaseTables.read_scope(model)
    other = Context()
    other.run(scope.__enter__)
    try:
        assert other.run(DatabaseTables.get_available_table_keys, model) == ["Before"]
        model.DatabaseTables.keys = ["After"]
        DatabaseTables.clear_table_cache(model)
        assert other.run(DatabaseTables.get_available_table_keys, model) == ["After"]
    finally:
        other.run(scope.__exit__, None, None, None)


def test_async_tasks_keep_independent_operation_scopes():
    model = Model("Before")

    async def run():
        ready = asyncio.Event()
        updated = asyncio.Event()

        async def first():
            with DatabaseTables.read_scope(model):
                assert DatabaseTables.get_available_table_keys(model) == ["Before"]
                ready.set()
                await updated.wait()
                assert DatabaseTables.get_available_table_keys(model) == ["Before"]

        async def second():
            await ready.wait()
            model.DatabaseTables.keys = ["After"]
            with DatabaseTables.read_scope(model):
                assert DatabaseTables.get_available_table_keys(model) == ["After"]
                updated.set()

        await asyncio.gather(first(), second())

    asyncio.run(run())
    assert model.DatabaseTables.available_calls == 2


def test_invalidation_during_metadata_read_does_not_cache_old_resolution(monkeypatch):
    model = Model("Before - Coordinates")
    db = model.DatabaseTables
    read = db.GetAvailableTables

    def read_then_invalidate(*args):
        result = read(*args)
        if db.available_calls == 1:
            db.keys = ["After - Coordinates"]
            DatabaseTables.clear_table_cache(model)
        return result

    monkeypatch.setattr(db, "GetAvailableTables", read_then_invalidate)
    with DatabaseTables.read_scope(model):
        assert DatabaseTables.resolve_table_key(model, "Coordinates") == "Before - Coordinates"
        assert DatabaseTables.resolve_table_key(model, "Coordinates") == "After - Coordinates"
        assert db.available_calls == 2


def test_same_model_nested_exception_leaves_outer_scope_active():
    model = Model("Original")
    with DatabaseTables.read_scope(model):
        DatabaseTables.get_available_tables(model)
        with pytest.raises(RuntimeError, match="inner operation failed"):
            with DatabaseTables.read_scope(model):
                raise RuntimeError("inner operation failed")
        assert DatabaseTables.get_available_table_keys(model) == ["Original"]
        assert model.DatabaseTables.available_calls == 1


def test_clear_invalidates_independent_scopes_for_the_same_model():
    model = Model("Before")
    other = Context()
    scope = DatabaseTables.read_scope(model)
    with DatabaseTables.read_scope(model):
        DatabaseTables.get_available_tables(model)
        other.run(scope.__enter__)
        try:
            assert other.run(DatabaseTables.get_available_table_keys, model) == ["Before"]
            model.DatabaseTables.keys = ["After"]
            DatabaseTables.clear_table_cache(model)
            assert DatabaseTables.get_available_table_keys(model) == ["After"]
            assert other.run(DatabaseTables.get_available_table_keys, model) == ["After"]
        finally:
            other.run(scope.__exit__, None, None, None)
    assert model.DatabaseTables.available_calls == 4
