import importlib
import logging
from types import SimpleNamespace
import pytest
from PySap2000 import Application
from PySap2000.config import PySap2000Config


def test_configuration_roundtrip_keeps_all_settings_and_existing_nested_references():
    config = PySap2000Config()
    config.strict_mode = True
    config.connection.retry_delay = 2.5
    config.connection.program_path = "C:/SAP/SAP2000.exe"
    config.visualization.area_color = "#112233"
    config.visualization.show_grid = False
    exported = config.to_dict()
    restored = PySap2000Config()
    connection = restored.connection
    restored.update_from_dict(exported)
    assert restored.to_dict() == exported
    assert restored.connection is connection
    assert exported["strict_mode"] is True
    assert exported["connection"]["retry_delay"] == 2.5
    assert exported["visualization"]["show_grid"] is False


def test_invalid_config_update_is_atomic():
    config = PySap2000Config()
    before = config.to_dict()
    with pytest.raises((ValueError, TypeError)):
        config.update_from_dict({"log_level": "DEBUG", "connection": {"max_retries": -1}})
    assert config.to_dict() == before


def test_numeric_environment_values_accept_whitespace(monkeypatch):
    monkeypatch.setenv("PYSAP_CONNECTION_TIMEOUT", " 12 ")
    assert PySap2000Config().connection.connection_timeout == 12


def test_logger_configuration_only_closes_handlers_it_owns():
    module = importlib.import_module("PySap2000.logger")
    class Handler(logging.Handler):
        closed = False
        def close(self):
            self.closed = True
            super().close()
        def emit(self, record):
            pass
    external = Handler()
    owned = Handler()
    owned._pysap2000_owned = True
    saved_handlers = list(module.logger.handlers)
    saved_level, saved_propagate = module.logger.level, module.logger.propagate
    module.logger.handlers[:] = [external, owned]
    try:
        module.setup_logger("WARNING")
        assert external in module.logger.handlers and not external.closed
        assert owned not in module.logger.handlers and owned.closed
    finally:
        for handler in module.logger.handlers:
            if handler not in saved_handlers and handler is not external:
                handler.close()
        module.logger.handlers[:] = saved_handlers
        module.logger.setLevel(saved_level)
        module.logger.propagate = saved_propagate


def test_connecting_does_not_reset_logging_or_create_model_directory_logs(monkeypatch):
    module = importlib.import_module("PySap2000.logger")
    monkeypatch.setattr(module, "setup_logger", lambda **kwargs: pytest.fail("Connection must not reconfigure logging"))
    app = object.__new__(Application)
    app._model = SimpleNamespace(GetVersion=lambda: ("30", 30.0, 0), GetModelFilename=lambda *args: "model.sdb", GetModelFilepath=lambda: "C:/model")
    app._print_connection_info()
