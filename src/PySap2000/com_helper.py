# -*- coding: utf-8 -*-
"""
com_helper.py - Utilities for handling COM return values.

When `comtypes` calls the SAP2000 COM API, the return value is usually a
tuple or list:
- the last element is the return code, where `0` means success
- preceding elements contain data

This module centralizes extraction logic so individual wrappers do not need to
repeat the same parsing and logging code.

Usage:
    from PySap2000.com_helper import com_ret, com_data

    # Extract the return code.
    ret = com_ret(model.FrameObj.Delete("1"))

    # Extract data.
    names = com_data(model.FrameObj.GetNameList(0, []), index=1, default=[])
"""

import logging
import os
import sys
from math import isfinite
from numbers import Integral, Real
from operator import attrgetter
from typing import Any

_log = logging.getLogger("pysap2000.com")


def native_return_code(result):
    """Keep a missing status distinct from a real negative native status."""
    if isinstance(result, (list, tuple)):
        result = result[-1] if result else None
    return int(result) if isinstance(result, Integral) and not isinstance(result, bool) else None


def com_ret(result, *, context: str = "") -> int:
    """
    Extract the return code from a COM result value.

    For tuple/list results, the return code is expected at `result[-1]`.
    If a scalar integer is returned, it is treated as the return code directly.
    Missing or malformed return codes are reported as ``-1`` (failure).
    When the return code is non-zero:
      - a warning is logged automatically
      - `PySap2000Error` is raised when `config.strict_mode` is enabled

    Args:
        result: Raw return value from a COM call
        context: Optional manual context description

    Returns:
        The return code, where `0` means success

    Raises:
        PySap2000Error: Raised when strict mode is enabled and the code is non-zero

    Example:
        ret = com_ret(model.FrameObj.Delete("1"))
        assert ret == 0
    """
    native = native_return_code(result)
    malformed = native is None
    ret = -1 if malformed else native

    if ret != 0:
        # `sys._getframe()` is much cheaper than `inspect.stack()` here.
        if context:
            caller_info = context
        else:
            try:
                frame = sys._getframe(1)
                filename = os.path.basename(frame.f_code.co_filename)
                func_name = frame.f_code.co_name
                caller_info = f"{filename}:{func_name}()"
            except (AttributeError, ValueError):
                caller_info = "<unknown>"

        from PySap2000.config import config

        msg = f"COM call failed: {caller_info}, return_code={ret}"
        _log.warning(msg, extra={
            "event": "com_failure",
            "operation": caller_info,
            "return_code": ret,
            "malformed": malformed,
            "strict_mode": config.strict_mode,
        })

        if config.strict_mode:
            from PySap2000.exceptions import COMError
            raise COMError(msg, details={
                "return_code": ret,
                "context": caller_info,
                "operation": caller_info,
                "native_return_code": native,
                "malformed": malformed,
            })

    return ret


def native_read(operation, obj, callback):
    """Retain the native operation and exception cause when COM raises before returning a status."""
    from PySap2000.exceptions import COMError, PySap2000Error
    try:
        return callback()
    except PySap2000Error:
        raise
    except Exception as exc:
        raise COMError("Native query raised", details={
            "operation": operation, "context": operation, "object": obj,
            "native_return_code": None, "error": str(exc),
        }) from exc


def required_fields(operation, obj, callback, count, *, validate=None):
    """Read a fixed native signature. Neither errors nor short replies are data.

    Only the fields *before* the status are passed to the optional predicate.
    This is intentionally independent of the process-wide compatibility mode.
    """
    from PySap2000.exceptions import COMError
    details = {"operation": operation, "context": operation, "object": obj, "native_return_code": None}
    try:
        raw = callback()
        details["native_return_code"] = native_return_code(raw)
        code = com_ret(raw, context=operation)
        details["return_code"] = code
        if details["native_return_code"] is None:
            details["malformed"] = True
        if code:
            raise COMError("Required COM read failed", details=details)
        expected = (count,) if isinstance(count, int) else count
        if not isinstance(raw, (list, tuple)) or len(raw) - 1 not in expected:
            raise COMError("Unexpected COM field count", details={
                **details, "malformed": True, "expected_fields": count,
                "actual_fields": len(raw) - 1 if isinstance(raw, (list, tuple)) else 0,
            })
        fields = tuple(raw[:-1])
        if validate is not None and not validate(*fields):
            raise COMError("Invalid COM fields", details={**details, "malformed": True})
        return fields
    except COMError as exc:
        for key, value in details.items():
            exc.details.setdefault(key, value)
        raise
    except Exception as exc:
        raise COMError("Required COM read failed", details={**details, "error": str(exc)}) from exc



def required_scalar(operation, obj, callback, validate):
    """Validate a native scalar-valued getter that has no explicit status output."""
    from PySap2000.exceptions import COMError
    details = {"operation": operation, "context": operation, "object": obj, "native_return_code": None}
    try:
        value = callback()
    except Exception as exc:
        raise COMError("Native scalar query failed", details={**details, "error": str(exc)}) from exc
    try:
        valid = validate(value)
    except Exception as exc:
        raise COMError("Scalar response validation failed", details={**details, "error": str(exc)}) from exc
    if not valid:
        raise COMError("Malformed native scalar response", details={**details, "malformed": True})
    return value

def valid_numbers(*values):
    return all(isinstance(v, Real) and not isinstance(v, bool) and isfinite(v) for v in values)


def valid_name(value):
    return isinstance(value, str) and bool(value.strip())


def valid_names(count, values):
    return (isinstance(count, Integral) and not isinstance(count, bool) and count >= 0
            and isinstance(values, (tuple, list)) and len(values) == count
            and all(valid_name(value) for value in values) and len(set(values)) == count)


def valid_columns(count, *columns):
    """Require exact alignment. Null SAFEARRAYs only represent confirmed zero rows."""
    return (type(count) is int and count >= 0 and all(
        (count == 0 and values is None) or
        (isinstance(values, (tuple, list)) and len(values) == count)
        for values in columns
    ))


def required_rows(operation, obj, callback, validators, make_row):
    """Decode a counted COM column set without returning a partial prefix."""
    from PySap2000.exceptions import COMError
    count, *columns = required_fields(operation, obj, callback, len(validators) + 1, validate=valid_columns)
    rows = []
    for index in range(count):
        values = tuple(column[index] for column in columns)
        try:
            for position, (value, check) in enumerate(zip(values, validators), 1):
                if not check(value):
                    raise ValueError(f"Invalid column {position}")
            rows.append(make_row(*values))
        except (ValueError, TypeError, OverflowError) as exc:
            raise COMError("Invalid COM row", details={
                "operation": operation, "context": operation, "object": obj, "row": index,
                "malformed": True, "return_code": 0, "native_return_code": 0, "error": str(exc),
            }) from exc
    return rows


def integer(value):
    return type(value) is int


def boolean(value):
    return type(value) is bool


def text(value):
    return isinstance(value, str)


def optional_text(value):
    return value is None or isinstance(value, str)


def vector(size, check=valid_numbers):
    """A native SAFEARRAY with a fixed dimension and typed entries."""
    def validate(values):
        return (isinstance(values, (list, tuple)) and len(values) == size
                and all(check(value) for value in values))
    return validate


def required_values(operation, obj, callback, *validators):
    """Validate each field of a fixed COM signature before exposing any of it."""
    from PySap2000.exceptions import COMError

    def validate(*values):
        for index, (check, value) in enumerate(zip(validators, values)):
            if not check(value):
                raise COMError("Invalid COM fields", details={"field_index": index, "malformed": True})
        return True
    return required_fields(operation, obj, callback, len(validators), validate=validate)


def required_names(operation, obj, callback):
    _, names = required_fields(
        operation, obj, callback, 2,
        validate=lambda n, values: (type(n) is int and n == 0 and values is None) or valid_names(n, values),
    )
    return list(names or ())


def read_groups(model, interface, name):
    return required_names(f"{interface}.GetGroupAssign", str(name),
                          lambda: getattr(model, interface).GetGroupAssign(str(name), 0, []))


def read_object_members(operation, obj, callback, allowed_types):
    """Selection and group arrays: names can legitimately repeat across types."""
    def valid(count, codes, names):
        return (type(count) is int and count >= 0
                and all(isinstance(c, (tuple, list)) and len(c) == count for c in (codes, names))
                and all(type(code) is int and code in allowed_types for code in codes)
                and all(map(valid_name, names)) and len(set(zip(codes, names))) == count)

    _, codes, names = required_fields(operation, obj, callback, 3, validate=valid)
    return list(zip(codes, names))


def read_name_list(model, interface, *filters, method="GetNameList"):
    """The empty list is authoritative only after validating both output fields."""
    return required_names(
        f"{interface}.{method}", interface,
        lambda: getattr(attrgetter(interface)(model), method)(0, [], *filters),
    )


def com_data(result, index: int = 0, default=None) -> Any:
    """Extract one field only from a successful, explicitly status-bearing COM tuple.

    ``default`` remains accepted while callers migrate, but is deliberately never
    used to disguise a failed/malformed read or a missing native field.
    """
    from PySap2000.exceptions import COMError
    try:
        frame = sys._getframe(1)
        caller = f"{frame.f_globals.get('__name__', '<unknown>')}.{frame.f_code.co_name}"
    except (AttributeError, ValueError):
        caller = "COM output extraction"
    if not isinstance(result, (list, tuple)) or not result:
        raise COMError("Malformed COM response has no explicit return code", details={
            "operation": caller, "context": caller, "native_return_code": native_return_code(result),
            "return_code": -1, "malformed": True,
        })
    native = native_return_code(result)
    if native is None:
        com_ret(result, context=caller)
        raise COMError("Malformed COM response has no integer return code", details={
            "operation": caller, "context": caller, "native_return_code": None,
            "return_code": -1, "malformed": True,
        })
    if native != 0:
        com_ret(result, context=caller)  # structured logging and strict-mode diagnostics
        raise COMError("COM query failed; output fields are unavailable", details={
            "operation": caller, "context": caller, "native_return_code": native,
            "return_code": native, "malformed": False,
        })
    normalized = index if index >= 0 else len(result) + index
    if not 0 <= normalized < len(result) - 1:
        raise COMError("COM response is missing the requested output field", details={
            "operation": caller, "context": caller, "native_return_code": native,
            "return_code": native, "index": index, "field_count": len(result) - 1,
            "malformed": True,
        })
    return result[normalized]


def propagate_com_error(exc: Exception, *, context: str = "") -> None:
    """Convert a failed native read into a contextual SDK exception.

    Read reliability is independent of ``config.strict_mode``. Non-strict mode
    remains useful for write return-code reporting, but may not turn a failed
    engineering read into False, None, an empty list, or a zero-valued object.
    """
    from PySap2000.exceptions import PySap2000Error, COMError
    if isinstance(exc, PySap2000Error):
        raise exc
    from PySap2000.config import config
    _log.warning("COM operation failed: %s: %s", context, exc,
                 extra={"event": "com_exception", "operation": context,
                        "strict_mode": config.strict_mode},
                 exc_info=(type(exc), exc, exc.__traceback__))
    raise COMError("COM read failed", details={"context": context, "operation": context,
                    "native_return_code": None, "error": str(exc)}) from exc


def checked_result(result, *, context: str = ""):
    """Validate an output-bearing write while preserving its public raw shape."""
    com_ret(result, context=context)
    return result



def _evidence_matches(expected, actual, *, absolute_tolerance, relative_tolerance):
    if isinstance(expected, bool) or isinstance(actual, bool):
        return type(expected) is bool and type(actual) is bool and expected is actual
    if isinstance(expected, Real) and isinstance(actual, Real):
        if not isfinite(float(expected)) or not isfinite(float(actual)):
            return False
        return abs(float(expected) - float(actual)) <= (
            absolute_tolerance + relative_tolerance * max(abs(float(expected)), abs(float(actual)))
        )
    if isinstance(expected, dict) and isinstance(actual, dict):
        return expected.keys() == actual.keys() and all(
            _evidence_matches(expected[key], actual[key], absolute_tolerance=absolute_tolerance,
                              relative_tolerance=relative_tolerance) for key in expected
        )
    if isinstance(expected, (tuple, list)) and isinstance(actual, (tuple, list)):
        return len(expected) == len(actual) and all(
            _evidence_matches(left, right, absolute_tolerance=absolute_tolerance,
                              relative_tolerance=relative_tolerance)
            for left, right in zip(expected, actual)
        )
    return type(expected) is type(actual) and expected == actual


def execute_verified_write(write, readback, *, operation, verification_operation, object_type,
                           object_name, expected, completed_objects=(), absolute_tolerance=0.0,
                           relative_tolerance=0.0):
    """Run one write once, then require matching native evidence before reporting success.

    This is not a transaction: writes are never rolled back. Any exception after
    entering the native write is conservatively marked non-retryable because the
    caller may not know whether SAP2000 applied it.
    """
    from PySap2000.exceptions import COMError
    details = {"operation": operation, "context": operation, "object_type": object_type,
               "object": object_name, "expected": expected, "completed_objects": list(completed_objects),
               "retryable": False}
    try:
        result = write()
        code = com_ret(result, context=operation)
    except Exception as exc:
        native = getattr(exc, "details", {})
        details.update({"write_completed": "unknown", "side_effects_possible": True,
                       "native_return_code": native.get("native_return_code", native.get("return_code")),
                       "verification_status": "not_verified"})
        if isinstance(exc, COMError):
            exc.details.update({key: value for key, value in details.items() if key not in {"expected"}})
            raise
        raise COMError("Native write outcome is unknown; inspect the model before retrying",
                       details={**details, "error": str(exc)}) from exc
    if code != 0:
        return result

    verify_write_readback(readback, operation=operation, object_name=object_name,
                          object_type=object_type, verification_operation=verification_operation,
                          expected=expected, completed_objects=completed_objects,
                          absolute_tolerance=absolute_tolerance, relative_tolerance=relative_tolerance)
    return result


def verify_write_readback(readback, *, operation, object_name, expected, object_type=None,
                          verification_operation=None, completed_objects=(),
                          absolute_tolerance=1e-12, relative_tolerance=1e-8):
    """Check final state after one or more successful native steps, without replaying them."""
    from PySap2000.exceptions import COMError
    details = {"operation": operation, "context": operation, "object_type": object_type,
               "object": object_name, "expected": expected, "completed_objects": list(completed_objects),
               "retryable": False}
    details.update({"write_completed": True, "side_effects_possible": True,
                    "native_return_code": 0, "verification_operation": verification_operation})
    try:
        actual = readback()
    except Exception as exc:
        native = getattr(exc, "details", {})
        details.update({"verification_status": "readback_failed",
                        "readback_error": str(exc),
                        "readback_native_return_code": native.get("native_return_code", native.get("return_code"))})
        raise COMError("Write returned success but readback failed; inspect SAP2000 and do not retry",
                       details=details) from exc
    if not _evidence_matches(expected, actual, absolute_tolerance=absolute_tolerance,
                             relative_tolerance=relative_tolerance):
        details.update({"verification_status": "mismatch", "actual": actual})
        raise COMError("Write returned success but the model does not match the requested state",
                       details=details)
    return actual


def run_write_steps(steps, *, context: str, create_interface: str = "") -> int:
    """Execute named writes in order, stopping at the first failed step.

    Completed writes are not rolled back. Diagnostics always include their names.
    """
    from PySap2000.exceptions import COMError
    completed = []
    for name, operation in steps:
        details = {"context": context, "failed_step": name,
                   "completed_steps": list(completed), "write_completed": bool(completed)}
        try:
            if create_interface:
                from ._creation import creation_write
                code = creation_write(operation, context=f"{create_interface}.{name}")
            else:
                code = com_ret(operation(), context=f"{context}.{name}")
        except Exception as exc:
            if isinstance(exc, COMError):
                exc.details.update(details)
                raise
            raise COMError("Native write failed", details={**details, "error": str(exc)}) from exc
        if code:
            _log.warning("Write sequence stopped", extra={"event": "write_sequence_failed",
                "return_code": code, **details})
            return code
        completed.append(name)
    return 0


def readback_data(result, count: int, *, context: str):
    """Required readback: never substitute defaults after a successful write."""
    from PySap2000.exceptions import COMError
    code = com_ret(result, context=context)
    if code or not isinstance(result, (list, tuple)) or len(result) != count + 1:
        raise COMError("Cannot read back written state", details={
            "context": context, "return_code": code, "expected_fields": count})
    return tuple(result[:-1])


def commit_write(obj, operation, refresh, *, context: str, item_type=0, expected=None):
    """Stage a readback dictionary and commit it only when every read succeeds.

    Preserve the historical return shape. A failed refresh is a partial success:
    SAP2000 was written, while the Python object's fields remain unchanged.
    """
    from PySap2000.exceptions import COMError
    result = operation()
    if com_ret(result, context=context):
        return result
    # Group/selection operations do not identify this object's resulting state.
    if int(item_type) != 0:
        return result
    try:
        state = refresh()
        if expected is not None:
            actual = {key: state[key] for key in expected}
            # Physical values may be tiny in display units (e.g. mass per mm³).
            # Use a relative tolerance only; a requested zero must read as zero.
            if not _evidence_matches(expected, actual, absolute_tolerance=0.0, relative_tolerance=1e-8):
                raise COMError("Write readback differs from request", details={
                    "expected": expected, "actual": actual, "verification_status": "mismatch",
                })
    except Exception as exc:
        details = {"context": context, "write_completed": True, "retryable": False,
                   "side_effects_possible": True,
                   "object": getattr(obj, "no", getattr(obj, "name", None)),
                   "operation": context, "completed_steps": [context], "failed_step": "readback"}
        if isinstance(exc, COMError):
            details["read_operation"] = exc.details.get("context")
        if isinstance(exc, COMError):
            exc.details.update(details)
            raise
        raise COMError("Write succeeded but readback failed", details=details) from exc
    vars(obj).update(state)
    if hasattr(type(obj), "_mark_loaded"):
        obj._mark_loaded(*state)
    return result
