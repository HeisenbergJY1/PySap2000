"""Failures and malformed COM responses must never look like success."""
import pytest
from PySap2000 import config
from PySap2000.com_helper import com_ret, com_data
from PySap2000.exceptions import PySap2000Error


@pytest.mark.parametrize("result", [None, [], (), "0", False, 0.0, ("name", None)])
def test_malformed_return_is_a_nonzero_integer(result, monkeypatch):
    monkeypatch.setattr(config, "strict_mode", False)
    code = com_ret(result, context="PointObj.AddCartesian")
    assert type(code) is int and code != 0


@pytest.mark.parametrize("result", [0, ["name", 0], (3, ["a", "b", "c"], 0)])
def test_valid_success_codes(result):
    assert com_ret(result) == 0


def test_strict_failure_has_structured_diagnostics(monkeypatch):
    monkeypatch.setattr(config, "strict_mode", True)
    with pytest.raises(PySap2000Error) as raised:
        com_ret(("name", 5), context="FrameObj.SetSection(frame=F1)")
    assert raised.value.details["return_code"] == 5
    assert raised.value.details["context"] == "FrameObj.SetSection(frame=F1)"


@pytest.mark.parametrize("index", [-8, 1, 3, 9])
def test_data_out_of_range_and_status_slot_are_malformed(index):
    from PySap2000.exceptions import COMError
    with pytest.raises(COMError) as error:
        com_data(("value", 0), index, "missing")
    assert error.value.details["malformed"] is True


def test_com_data_never_returns_failed_output_or_uses_default(monkeypatch):
    from PySap2000.exceptions import COMError
    monkeypatch.setattr(config, "strict_mode", False)
    with pytest.raises(COMError) as error:
        com_data(("stale", 9), 0, "fallback")
    assert error.value.details["native_return_code"] == 9


def test_com_data_rejects_missing_or_malformed_status_even_with_default():
    from PySap2000.exceptions import COMError
    for raw in (("value",), ("value", None), None, "value"):
        with pytest.raises(COMError):
            com_data(raw, 0, "fallback")


def test_com_data_keeps_negative_data_indices_but_not_the_status_slot():
    assert com_data(("first", "second", 0), -2) == "second"
    with pytest.raises(Exception):
        com_data(("value", 0), -1)
