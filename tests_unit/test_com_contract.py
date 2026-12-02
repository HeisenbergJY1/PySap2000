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


@pytest.mark.parametrize("index", [-8, 3, 9])
def test_data_out_of_range_returns_default(index):
    assert com_data(("value", 0), index, "missing") == "missing"


def test_data_negative_indices_retain_normal_sequence_semantics():
    assert com_data(("value", 0), -1) == 0
