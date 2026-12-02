from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace
from threading import get_ident
import pytest
from PySap2000 import Application, SAPConnectionError


@pytest.mark.parametrize("attach, expected_exits", [(False, [False]), (True, [])])
def test_failed_initialization_releases_handles_and_only_closes_owned_instance(monkeypatch, attach, expected_exits):
    exits = []
    instances = []
    def connect(app, *args):
        instances.append(app)
        app._sap_object = SimpleNamespace(ApplicationExit=lambda save: exits.append(save) or 0)
        app._model = object()
    def reject(app, filename):
        raise SAPConnectionError("wrong model")
    monkeypatch.setattr(Application, "_attach_to_instance", connect)
    monkeypatch.setattr(Application, "_start_application", connect)
    monkeypatch.setattr(Application, "_check_version", lambda app: None)
    monkeypatch.setattr(Application, "_verify_model_file", reject)
    with pytest.raises(SAPConnectionError, match="wrong model"):
        Application(attach_to_instance=attach, model_file="expected.sdb")
    assert exits == expected_exits
    assert instances[0]._model is None and instances[0]._sap_object is None


def test_connection_cannot_be_used_from_another_thread():
    app = object.__new__(Application)
    app._thread_id = get_ident()
    app._model = object()
    with ThreadPoolExecutor(max_workers=1) as pool:
        with pytest.raises(SAPConnectionError, match="thread"):
            pool.submit(lambda: app.model).result()
    assert app.model is not None


@pytest.mark.parametrize("version", [("v30", 30.0, 7), ("v?", float("nan"), 0)])
def test_invalid_version_response_is_not_silently_accepted(version):
    app = object.__new__(Application)
    app._model = SimpleNamespace(GetVersion=lambda: version)
    with pytest.raises(SAPConnectionError):
        app._check_version()


def test_disconnect_is_idempotent_and_attached_instance_survives():
    exits = []
    app = object.__new__(Application)
    app._thread_id = get_ident()
    app._model = object()
    app._sap_object = SimpleNamespace(ApplicationExit=lambda save: exits.append(save) or 0)
    app._owns_instance = False
    app._in_modification = False
    app.disconnect()
    app.disconnect()
    assert not exits and app._model is None and app._sap_object is None
