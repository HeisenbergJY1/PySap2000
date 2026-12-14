"""A successful COM status is not sufficient write evidence."""
from types import SimpleNamespace

import pytest
from PySap2000.com_helper import execute_verified_write
from PySap2000.exceptions import COMError


def test_write_is_read_back_before_success_is_reported():
    state = {"section": "S1"}
    writes = []
    def write():
        writes.append("once")
        state["section"] = "S2"
        return 0
    result = execute_verified_write(write, lambda: dict(state), operation="FrameObj.SetSection",
        verification_operation="FrameObj.GetSection", object_type="frame", object_name="F1",
        expected={"section": "S2"})
    assert result == 0 and writes == ["once"]


def test_mismatch_reports_possible_write_and_never_retries():
    writes = []
    with pytest.raises(COMError) as error:
        execute_verified_write(lambda: writes.append(1) or 0, lambda: {"section": "S1"},
            operation="FrameObj.SetSection", verification_operation="FrameObj.GetSection",
            object_type="frame", object_name="F1", expected={"section": "S2"},
            completed_objects=["F0"])
    details = error.value.details
    assert details["write_completed"] is True and details["retryable"] is False
    assert details["verification_status"] == "mismatch" and details["actual"] == {"section": "S1"}
    assert details["completed_objects"] == ["F0"] and writes == [1]


def test_readback_failure_preserves_native_read_diagnostics():
    def failed():
        raise COMError("native read failed", details={"operation": "PointObj.GetRestraint", "native_return_code": 8})
    with pytest.raises(COMError, match="readback failed") as error:
        execute_verified_write(lambda: 0, failed, operation="PointObj.SetRestraint",
            verification_operation="PointObj.GetRestraint", object_type="point", object_name="P1",
            expected={"restraints": [True]*6})
    assert error.value.details["write_completed"] is True
    assert error.value.details["readback_native_return_code"] == 8


def test_native_write_exception_is_unknown_and_non_retryable():
    calls=[]
    def failed():
        calls.append(1)
        raise OSError("RPC disconnected")
    with pytest.raises(COMError) as error:
        execute_verified_write(failed, lambda: {}, operation="AreaObj.SetProperty",
            verification_operation="AreaObj.GetProperty", object_type="area", object_name="A1",
            expected={"section": "S1"})
    assert error.value.details["write_completed"] == "unknown"
    assert error.value.details["retryable"] is False and calls == [1]


def test_numeric_tolerance_is_explicit_and_booleans_never_equal_integers():
    execute_verified_write(lambda:0, lambda:{"value":1.00001,"flag":True}, operation="X.Set",
        verification_operation="X.Get", object_type="x", object_name="1",
        expected={"value":1.0,"flag":True}, absolute_tolerance=0.00002)
    with pytest.raises(COMError):
        execute_verified_write(lambda:0, lambda:{"value":1.0,"flag":1}, operation="X.Set",
            verification_operation="X.Get", object_type="x", object_name="1",
            expected={"value":1.0,"flag":True})
