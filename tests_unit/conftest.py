# -*- coding: utf-8 -*-
"""
Shared test setup for tests_unit.
"""

from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def prohibit_live_com_connections(monkeypatch):
    """Offline tests must replace COM entry points before exercising a connection."""
    import comtypes.client
    def blocked(*args, **kwargs):
        raise AssertionError("Offline test attempted real COM access; use tests_live --sap2000-live")
    for name in ("CreateObject", "GetActiveObject", "CoGetObject"):
        monkeypatch.setattr(comtypes.client, name, blocked)
