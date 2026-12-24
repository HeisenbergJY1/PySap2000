"""Validate complete SAP result signatures before any engineering row is built."""
from numbers import Integral

from PySap2000.com_helper import com_ret, native_return_code, valid_numbers
from PySap2000.exceptions import COMError, ResultError


def result_count(result, *, context, array_indices, string_indices=(), integer_indices=(),
                 scalar_indices=(), step_type_index=None, allow_trailing_values=False, joint_identity=False):
    """All remaining columns are finite doubles. SAP omits StepType for static steps."""
    native = native_return_code(result)
    code = com_ret(result, context=context)
    details = {"operation": context, "context": context, "native_return_code": native,
               "return_code": code, "malformed": native is None}
    if code:
        raise COMError("Native result query failed", details=details)

    def invalid(message, **where):
        raise ResultError(message, details={**details, "malformed": True, **where})

    if not isinstance(result, (tuple, list)) or len(result) != len(array_indices) + len(scalar_indices) + 2:
        invalid("Unexpected result field count")
    count = result[0]
    if isinstance(count, bool) or not isinstance(count, Integral) or count < 0:
        invalid("Invalid result count", count=count)
    for index in scalar_indices:
        if not valid_numbers(result[index]):
            invalid("Invalid numeric result scalar", index=index)
    for index in array_indices:
        values = result[index]
        if count == 0 and values is None:
            continue
        if (not isinstance(values, (tuple, list)) or len(values) < count
                or (not allow_trailing_values and len(values) != count)):
            invalid("Result array length does not match result count", index=index, count=int(count))
        if allow_trailing_values:
            values = values[:count]
        if index in string_indices:
            # Generated analysis points can lack a geometric object. Only
            # point readers opt in, and the element remains mandatory.
            nullable = index == step_type_index or (joint_identity and index == 1)
            if any(not isinstance(v, str) and not (v is None and nullable) for v in values):
                invalid("Invalid text result value", index=index)
            if joint_identity and index == 2 and any(not v.strip() for v in values):
                invalid("Missing point element identifier", index=index)
        elif index in integer_indices:
            if any(type(v) is not int for v in values):
                invalid("Invalid integer result value", index=index)
        elif not all(valid_numbers(value) for value in values):
            invalid("Invalid numeric result value", index=index)
    return int(count)
