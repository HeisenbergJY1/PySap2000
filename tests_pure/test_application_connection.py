# -*- coding: utf-8 -*-

from __future__ import annotations

import pytest

import PySap2000.application as application_module
from PySap2000.application import Application


class _FakeSapObject:
    def __init__(self):
        self.SapModel = object()


class _FakeHelper:
    def __init__(self, sap_object):
        self.sap_object = sap_object

    def QueryInterface(self, _interface):
        return self

    def GetObject(self, prog_id):
        assert prog_id == "CSI.SAP2000.API.SapObject"
        return self.sap_object


class _FakeComClient:
    def __init__(self, helper):
        self.helper = helper
        self.get_active_object_calls = 0
        self.get_active_object_interface = None

    def CreateObject(self, prog_id):
        assert prog_id == "SAP2000v1.Helper"
        return self.helper

    def GetActiveObject(self, prog_id, interface=None):
        self.get_active_object_calls += 1
        assert prog_id == "CSI.SAP2000.API.SapObject"
        self.get_active_object_interface = interface
        return self.helper.sap_object


def _disable_connection_retry(monkeypatch):
    import PySap2000.utils.retry as retry_module

    def no_retry(*_args, **_kwargs):
        return lambda func: func

    monkeypatch.setattr(retry_module, "retry_on_com_error", no_retry)


def test_attach_to_instance_uses_typed_sap2000_interface(monkeypatch):
    sap_object = _FakeSapObject()
    fake_client = _FakeComClient(_FakeHelper(sap_object))
    fake_c_oapi = object()

    _disable_connection_retry(monkeypatch)
    monkeypatch.setattr(application_module.comtypes, "client", fake_client)
    monkeypatch.setattr(
        application_module.comtypes,
        "gen",
        type(
            "Gen",
            (),
            {
                "SAP2000v1": type(
                    "SAP2000v1",
                    (),
                    {"cHelper": object, "cOAPI": fake_c_oapi},
                )
            },
        ),
        raising=False,
    )
    monkeypatch.setattr(Application, "_print_connection_info", lambda self: None)

    app = object.__new__(Application)
    app._sap_object = None
    app._model = None

    app._attach_to_instance()

    assert app._sap_object is sap_object
    assert app._model is sap_object.SapModel
    assert fake_client.get_active_object_calls == 1
    assert fake_client.get_active_object_interface is fake_c_oapi
