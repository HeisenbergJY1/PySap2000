"""Machine-readable logs keep failure context without changing host logging."""

import importlib
import io
import json
import logging

import pytest

from PySap2000.com_helper import com_ret
from PySap2000.config import config
from PySap2000.exceptions import COMError
from types import SimpleNamespace


@pytest.fixture
def configured_logging(monkeypatch):
    module = importlib.import_module("PySap2000.logger")
    saved_handlers = list(module.logger.handlers)
    saved_level = module.logger.level
    saved_propagate = module.logger.propagate
    stream = io.StringIO()
    monkeypatch.setattr(module, "sys", SimpleNamespace(stdout=stream, stderr=stream))
    yield module, stream
    for handler in list(module.logger.handlers):
        if handler not in saved_handlers:
            handler.close()
    module.logger.handlers[:] = saved_handlers
    module.logger.setLevel(saved_level)
    module.logger.propagate = saved_propagate


def test_json_log_is_one_unicode_record_per_line(configured_logging, tmp_path):
    module, stream = configured_logging
    path = tmp_path / "operations.jsonl"
    module.setup_logger(log_file=str(path), log_format="json")
    module.get_logger("model").info(
        "模型已打开\n可以分析", extra={"event": "model_opened", "request_id": "run-42"}
    )
    console = stream.getvalue()
    assert len(console.splitlines()) == 1
    assert "模型已打开" in console
    record = json.loads(console)
    assert record["level"] == "INFO"
    assert record["logger"] == "pysap2000.model"
    assert record["event"] == "model_opened"
    assert record["request_id"] == "run-42"
    assert record["message"] == "模型已打开\n可以分析"
    assert record["timestamp"].endswith("+00:00")
    assert json.loads(path.read_text(encoding="utf-8")) == record


@pytest.mark.parametrize("strict", [False, True])
def test_com_failure_logs_operation_and_return_code(configured_logging, monkeypatch, strict):
    module, stream = configured_logging
    module.setup_logger(log_format="json")
    monkeypatch.setattr(config, "strict_mode", strict)
    if strict:
        with pytest.raises(COMError):
            com_ret(7, context="FrameObj.SetSection")
    else:
        assert com_ret(7, context="FrameObj.SetSection") == 7
    record = json.loads(stream.getvalue())
    assert record["event"] == "com_failure"
    assert record["operation"] == "FrameObj.SetSection"
    assert record["return_code"] == 7
    assert record["strict_mode"] is strict
    assert record["malformed"] is False


def test_json_exception_preserves_traceback(configured_logging):
    module, stream = configured_logging
    module.setup_logger(log_format="json")
    try:
        raise ValueError("invalid section")
    except ValueError:
        module.get_logger("section").exception("Section assignment failed")
    record = json.loads(stream.getvalue())
    assert record["error_type"] == "ValueError"
    assert "ValueError: invalid section" in record["exception"]
    assert len(stream.getvalue().splitlines()) == 1


def test_default_logging_remains_text(configured_logging):
    module, stream = configured_logging
    module.setup_logger(use_colors=False)
    module.get_logger("model").info("Ready")
    assert "pysap2000.model - INFO - Ready" in stream.getvalue()


def test_invalid_log_format_does_not_replace_handlers(configured_logging):
    module, _ = configured_logging
    original = list(module.logger.handlers)
    with pytest.raises(ValueError, match="log_format"):
        module.setup_logger(log_format="yaml")
    assert module.logger.handlers == original


def test_json_exception_without_active_exception_is_still_emitted(configured_logging):
    module, stream = configured_logging
    module.setup_logger(log_format="json")
    module.get_logger("model").exception("No active exception")
    record = json.loads(stream.getvalue())
    assert record["message"] == "No active exception"
    assert "error_type" not in record
