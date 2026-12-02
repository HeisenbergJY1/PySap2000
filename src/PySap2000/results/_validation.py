"""Validate parallel COM result arrays before constructing engineering rows."""
from math import isfinite
from numbers import Integral, Real
from PySap2000.com_helper import com_ret
from PySap2000.exceptions import ResultError


def result_count(result, *, context: str, array_indices, numeric_indices=()) -> int:
    if com_ret(result, context=context) != 0:
        return 0
    if not isinstance(result, (tuple, list)) or len(result) < 2:
        raise ResultError("Malformed result response", details={"context": context})
    count = result[0]
    if isinstance(count, bool) or not isinstance(count, Integral) or count < 0:
        raise ResultError("Invalid result count", details={"context": context, "count": count})
    for index in array_indices:
        if index >= len(result) - 1:
            raise ResultError("Missing result array", details={"context": context, "index": index})
        values = result[index]
        if not isinstance(values, (tuple, list)) or len(values) != count:
            raise ResultError("Result array length does not match result count", details={"context": context, "index": index, "count": int(count)})
        if index in numeric_indices and any(isinstance(value, bool) or not isinstance(value, Real) for value in values):
            raise ResultError("Invalid numeric result value", details={"context": context, "index": index})
        if any(isinstance(value, Real) and not isfinite(value) for value in values):
            raise ResultError("Nonfinite result value", details={"context": context, "index": index})
    return int(count)
