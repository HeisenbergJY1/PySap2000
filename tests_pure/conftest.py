# -*- coding: utf-8 -*-

import sys
from pathlib import Path

# Optional workstation examples are outside the installed package.
_repo_root = str(Path(__file__).resolve().parents[1])
if _repo_root not in sys.path:
    sys.path.insert(0, _repo_root)


import pytest


@pytest.fixture(autouse=True)
def prohibit_live_com_connections(monkeypatch):
    """Pure tests use the same no-live-connection boundary as unit tests."""
    import comtypes.client
    def blocked(*args, **kwargs):
        raise AssertionError("Offline test attempted real COM access; use tests_live --sap2000-live")
    for name in ("CreateObject", "GetActiveObject", "CoGetObject"):
        monkeypatch.setattr(comtypes.client, name, blocked)
