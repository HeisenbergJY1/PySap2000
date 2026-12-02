"""Live tests always own a new SAP2000 instance and temporary models."""

import json
import os
from pathlib import Path

import pytest


def pytest_addoption(parser):
    parser.addoption(
        "--rhino-live",
        action="store_true",
        help="Run RhinoCommon tests in separate headless documents",
    )
    parser.addoption(
        "--sap2000-live",
        action="store_true",
        help="Start an isolated SAP2000 instance for live tests",
    )


def pytest_collection_modifyitems(config, items):
    for item in items:
        if not Path(str(item.path)).resolve().is_relative_to(Path(__file__).resolve().parent):
            continue
        item.add_marker(pytest.mark.integration)
        if Path(str(item.path)).name == "test_rhino_runtime.py":
            if not config.getoption("--rhino-live"):
                item.add_marker(
                    pytest.mark.skip(reason="Use --rhino-live for isolated Rhino tests")
                )
            continue
        if not config.getoption("--sap2000-live"):
            item.add_marker(
                pytest.mark.skip(reason="Use --sap2000-live to start a separate SAP2000 instance")
            )


@pytest.fixture(scope="session")
def live_app():
    from PySap2000 import Application

    with Application(
        attach_to_instance=False, program_path=os.environ.get("PYSAP2000_EXE", "")
    ) as app:
        app._sap_object.Hide()
        yield app


@pytest.fixture
def live_model(live_app):
    from PySap2000.file import new_blank

    assert new_blank(live_app.model) == 0
    return live_app.model


@pytest.fixture(scope="session")
def record_native():
    records = {}

    def record(name, value):
        records[name] = value

    yield record
    destination = os.environ.get("PYSAP2000_RECORD_DIR")
    if destination:
        folder = Path(destination)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "native-responses.json").write_text(
            json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8"
        )
