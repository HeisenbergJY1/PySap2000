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


@pytest.mark.parametrize("pid", [True, -1, 0, "123", 1.2])
def test_process_id_rejects_invalid_values_before_connecting(pid):
    with pytest.raises(ValueError, match="process_id"):
        Application(process_id=pid)


def test_process_id_cannot_be_combined_with_starting_a_new_instance():
    with pytest.raises(ValueError, match="process_id"):
        Application(attach_to_instance=False, process_id=123)


def test_attach_specific_process_uses_native_helper(monkeypatch):
    import comtypes.client
    calls = []
    native = SimpleNamespace(SapModel=object())
    helper = SimpleNamespace(GetObjectProcess=lambda name, pid: calls.append((name, pid)) or native)
    helper.QueryInterface = lambda interface: helper
    monkeypatch.setattr(comtypes.client, "CreateObject", lambda name: helper)
    monkeypatch.setattr(Application, "_check_version", lambda self: None)
    monkeypatch.setattr(Application, "_print_connection_info", lambda self: None)
    with Application(attach_to_instance=True, process_id=123) as app:
        assert app.model is native.SapModel
        assert app.process_id == 123
    assert calls == [("CSI.SAP2000.API.SapObject", 123)]
