"""Native design summaries must contain complete, typed, finite columns."""
from math import isfinite
from numbers import Real
from PySap2000.results._validation import result_count
from PySap2000.exceptions import ResultError


def design_result_count(result, *, context, columns, numeric_columns):
    count = result_count(result, context=context, array_indices=range(1, columns + 1))
    for index in range(1, columns + 1):
        for value in result[index] if count else ():
            valid = (isinstance(value, Real) and not isinstance(value, bool) and isfinite(value)) if index in numeric_columns else isinstance(value, str)
            if not valid:
                raise ResultError("Invalid design result value", details={"context": context, "column": index})
    return count
