from types import SimpleNamespace
import pytest
from PySap2000 import Application, CreateSkip


def app_with_refreshes():
    refreshes = []
    app = object.__new__(Application)
    app._in_modification = False
    app._model = SimpleNamespace(View=SimpleNamespace(RefreshView=lambda *args: refreshes.append(args) or 0))
    return app, refreshes


class Item:
    def __init__(self, code=0, name="item"):
        self.code, self.no = code, name
    def _create(self, model):
        if isinstance(self.code, Exception):
            raise self.code
        return self.code


def test_legacy_batch_does_not_report_success_when_an_item_fails():
    app, _ = app_with_refreshes()
    assert app.create_object_list([Item(), Item(7), Item()]) == 7


def test_structured_batch_records_success_skips_and_failures_for_generators():
    app, refreshes = app_with_refreshes()
    events = []
    result = app.create_objects((Item(code, str(i)) for i, code in enumerate([0, CreateSkip.ALREADY_EXISTS, 7, 0])), stop_on_error=False, on_progress=events.append)
    assert (result.created, result.skipped, result.failed, result.attempted) == (2, 1, 1, 4)
    assert result.return_code == 7 and not result.success
    assert [x.status for x in result.items] == ["created", "skipped", "failed", "created"]
    assert list(result.items) == events
    assert refreshes == [(0, True)]


def test_batch_stops_at_first_failure_when_requested():
    app, _ = app_with_refreshes()
    result = app.create_objects([Item(), Item(3), Item()])
    assert result.attempted == 2 and result.return_code == 3


def test_empty_batch_does_not_refresh_the_model():
    app, refreshes = app_with_refreshes()
    assert app.create_objects([]).success
    assert refreshes == []


def test_nested_batch_keeps_outer_modification_scope_open():
    app, refreshes = app_with_refreshes()
    with app.modification():
        app.create_objects([Item()])
        assert app._in_modification and refreshes == []
    assert not app._in_modification and refreshes == [(0, True)]


def test_cleanup_error_does_not_hide_the_original_exception():
    app, _ = app_with_refreshes()
    def broken_refresh(*args):
        raise RuntimeError("refresh failed")
    app._model.View.RefreshView = broken_refresh
    with pytest.raises(ValueError, match="object failed"):
        app.create_objects([Item(ValueError("object failed"))])
    assert not app._in_modification


def test_batch_exception_exposes_completed_and_failed_items():
    app, _ = app_with_refreshes()
    with pytest.raises(ValueError) as raised:
        app.create_objects([Item(name="done"), Item(ValueError("failed"), "bad"), Item(name="untouched")])
    result = raised.value.batch_result
    assert [(row.name, row.status) for row in result.items] == [("done", "created"), ("bad", "failed")]


def test_strict_batch_records_returned_failure(monkeypatch):
    from PySap2000 import config
    from PySap2000.exceptions import COMError
    monkeypatch.setattr(config, "strict_mode", True)
    app, _ = app_with_refreshes()
    with pytest.raises(COMError) as raised:
        app.create_objects([Item(name="done"), Item(7, "bad")])
    assert [(row.name, row.status) for row in raised.value.batch_result.items] == [("done", "created"), ("bad", "failed")]


def test_unmarked_minus_one_is_a_failure_even_for_custom_hooks():
    app, _ = app_with_refreshes()
    result = app.create_objects([Item(-1), Item()])
    assert not result.success and result.failed == 1 and result.skipped == 0
    assert result.return_code == -1 and result.attempted == 1
