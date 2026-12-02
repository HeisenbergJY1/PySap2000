"""Public object operations retain their behavior across internal refactoring."""
from types import SimpleNamespace
import pytest
from PySap2000 import Application, ObjectError, SAPConnectionError


def make_app():
    app = object.__new__(Application)
    app._model = SimpleNamespace(events=[], View=SimpleNamespace(RefreshView=lambda *args: 0))
    app._in_modification = False
    return app


class Object:
    no = "first"
    def _create(self, model):
        model.events.append("create")
        return 0
    def _get(self, model):
        model.events.append("get")
        return self
    def _update(self, model):
        model.events.append("update")
        return 0
    def _delete(self, model):
        model.events.append("delete")
        return 0
    def change_name(self, model, name):
        model.events.append(("rename", name))
        self.no = name
        return 0


def test_public_crud_uses_same_model_and_returns_hook_results():
    app = make_app()
    obj = Object()
    assert app.create_object(obj) == 0
    assert app.get_object(obj) is obj
    assert app.update_object(obj) == 0
    assert app.rename_object(obj, "second") == 0
    assert app.delete_object(obj) == 0
    assert app.model.events == ["create", "get", "update", ("rename", "second"), "delete"]


def test_public_bulk_get_passes_names_without_loading_every_object():
    app = make_app()
    class Objects:
        @staticmethod
        def get_all(model, names=None):
            model.events.append(names)
            return names or ["all"]
    assert app.get_object_list(Objects, ["a", "b"]) == ["a", "b"]
    assert app.model.events == [["a", "b"]]
    assert app.get_object_list(Objects) == ["all"]


@pytest.mark.parametrize("method", ["create_object", "get_object", "update_object", "delete_object"])
def test_unsupported_object_raises_library_error(method):
    with pytest.raises(ObjectError):
        getattr(make_app(), method)(object())


def test_closed_connection_is_checked_before_object_hook():
    app = make_app()
    app._model = None
    with pytest.raises(SAPConnectionError):
        app.create_object(Object())


@pytest.mark.parametrize("keyword", ["names", "nos"])
def test_bulk_get_supports_keyword_only_identifiers(keyword):
    def get_names(model, *, names=None):
        return names
    def get_nos(model, *, nos=None):
        return nos
    cls = type("Objects", (), {"get_all": staticmethod(get_names if keyword == "names" else get_nos)})
    assert make_app().get_object_list(cls, ["a"]) == ["a"]


def test_empty_filter_does_not_query_or_return_the_whole_model():
    class Objects:
        @staticmethod
        def get_all(model, names=None):
            raise AssertionError("An empty filter must not query COM")
    assert make_app().get_object_list(Objects, []) == []


def test_bulk_get_does_not_retry_a_typeerror_from_inside_the_getter():
    calls = []
    class Objects:
        @staticmethod
        def get_all(model, names=None):
            calls.append(names)
            raise TypeError("data parsing failed")
    with pytest.raises(TypeError, match="data parsing failed"):
        make_app().get_object_list(Objects, ["a"])
    assert calls == [["a"]]
