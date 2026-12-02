from types import SimpleNamespace
import pytest

pytestmark = pytest.mark.smoke
from PySap2000.exceptions import ResultError
from PySap2000.results.cable_results import CableResults
from PySap2000.results._validation import result_count


def test_empty_cable_envelope_has_no_fabricated_infinity():
    model = SimpleNamespace(CableObj=SimpleNamespace(GetNameList=lambda: (0, [], 0)))
    with pytest.raises(ResultError, match="No cable"):
        CableResults(model).get_max_tension()


def test_nonfinite_numeric_result_is_rejected():
    with pytest.raises(ResultError):
        result_count((1, [float("nan")], 0), context="Result", array_indices=(1,))
