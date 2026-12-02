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

import sys
import logging
import os
from typing import Any
from numbers import Integral

_log = logging.getLogger("pysap2000.com")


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
    if isinstance(result, (list, tuple)):
        ret = result[-1] if result else -1
    else:
        ret = result

    malformed = isinstance(ret, bool) or not isinstance(ret, Integral)
    ret = -1 if malformed else int(ret)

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
                "malformed": malformed,
            })

    return ret


def com_data(result, index: int = 0, default=None) -> Any:
    """
    Extract data from a specific position in a COM result value.

    Args:
        result: Raw return value from a COM call
        index: Position of the desired value, default `0`
        default: Value returned when extraction fails

    Returns:
        The extracted data item

    Example:
        result = model.FrameObj.GetNameList(0, [])
        names = com_data(result, index=1, default=[])
    """
    if isinstance(result, (list, tuple)):
        if com_ret(result) != 0:
            return default
        if -len(result) <= index < len(result):
            return result[index]
    return default


def propagate_com_error(exc: Exception, *, context: str = "") -> None:
    """Keep library failures visible; promote other read errors in strict mode."""
    from PySap2000.config import config
    from PySap2000.exceptions import PySap2000Error, COMError
    if isinstance(exc, PySap2000Error):
        raise exc
    _log.warning("COM operation failed: %s: %s", context, exc,
                 extra={"event": "com_exception", "operation": context,
                        "strict_mode": config.strict_mode},
                 exc_info=(type(exc), exc, exc.__traceback__))
    if config.strict_mode:
        raise COMError("COM operation failed", details={"context": context, "error": str(exc)}) from exc


def checked_result(result, *, context: str = ""):
    """Validate an output-bearing write while preserving its public raw shape."""
    com_ret(result, context=context)
    return result


def run_write_steps(steps, *, context: str) -> int:
    """Execute named writes in order, stopping at the first failed step.

    Completed writes are not rolled back. Diagnostics always include their names.
    """
    from PySap2000.exceptions import COMError
    completed = []
    for name, operation in steps:
        details = {"context": context, "failed_step": name,
                   "completed_steps": list(completed), "write_completed": bool(completed)}
        try:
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


def commit_write(obj, operation, refresh, *, context: str, item_type=0):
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
    except Exception as exc:
        details = {"context": context, "write_completed": True,
                   "object": getattr(obj, "no", getattr(obj, "name", None)),
                   "operation": context, "completed_steps": [context], "failed_step": "readback"}
        if isinstance(exc, COMError):
            details["read_operation"] = exc.details.get("context")
        if isinstance(exc, COMError):
            exc.details.update(details)
            raise
        raise COMError("Write succeeded but readback failed", details=details) from exc
    vars(obj).update(state)
    return result
