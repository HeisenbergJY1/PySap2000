from types import SimpleNamespace
import pytest

pytestmark = pytest.mark.smoke
from PySap2000 import Application, config


def test_connection_uses_config_defaults(monkeypatch):
    calls = []
    monkeypatch.setattr(config.connection, "attach_to_instance", False)
    monkeypatch.setattr(config.connection, "program_path", "chosen.exe")
    monkeypatch.setattr(Application, "_start_application", lambda self, path: calls.append(path))
    monkeypatch.setattr(Application, "_check_version", lambda self: None)
    Application()
    assert calls == ["chosen.exe"]


def test_new_model_uses_config_units(monkeypatch):
    calls = []
    app = object.__new__(Application)
    app._model = SimpleNamespace(InitializeNewModel=lambda units: calls.append(units) or 0)
    monkeypatch.setattr(config.connection, "default_units", 9)
    assert app.new_model() == 0
    assert calls == [9]


def test_get_results_dispatches_and_rejects_unknown_type(monkeypatch):
    import PySap2000.results as results
    app = object.__new__(Application)
    app._model = object()
    monkeypatch.setattr(results, "get_joint_displ", lambda model, name, item_type: [name, int(item_type)])
    assert app.get_results("displacement") == ["ALL", 2]
    with pytest.raises(ValueError, match="result_type"):
        app.get_results("typo")


def test_reserved_timeouts_warn_instead_of_claiming_deadlines():
    from PySap2000.config import PySap2000Config
    with pytest.warns(DeprecationWarning, match="does not enforce"):
        PySap2000Config().update_from_dict({"connection": {"operation_timeout": 10}})
