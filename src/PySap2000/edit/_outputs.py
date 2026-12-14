"""Decode destructive edit outputs without guessing names or retrying a write."""

from PySap2000._mutation import invalidate_creation_names, invalidate_table_metadata
from PySap2000.com_helper import com_ret, native_return_code, read_name_list, valid_names
from PySap2000.exceptions import COMError


def _edit(model, operation, target, write, decode):
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    details = {"operation": operation, "context": operation, "object": target,
               "retryable": False, "write_completed": "unknown", "side_effects_possible": True,
               "native_return_code": None}
    try:
        reply = write()
        details["native_return_code"] = native_return_code(reply)
        code = com_ret(reply, context=operation)
        details["return_code"] = code
        if code:
            raise COMError("Native edit failed", details=details)
        details["write_completed"] = True
        return decode(reply)
    except Exception as exc:
        if isinstance(exc, COMError) and exc.details.get("operation") == operation:
            exc.details.update(details)
            raise
        if isinstance(exc, COMError):
            details["verification_operation"] = exc.details.get("operation")
            details["readback_native_return_code"] = exc.details.get("native_return_code")
        raise COMError("Cannot confirm edit outcome. Inspect the model before retrying.",
                       details={**details, "error": str(exc)}) from exc


def divided_names(model, operation, name, write, *, size=None):
    def decode(reply):
        if isinstance(reply, (list, tuple)):
            if size is None and len(reply) == 3 and valid_names(reply[0], reply[1]):
                return list(reply[1])
            if size is not None and len(reply) == 2 and valid_names(size, reply[0]):
                return list(reply[0])
        raise ValueError("Invalid output name array from division")

    return _edit(model, operation, name, write, decode)


def merged_name(model, interface, operation, names, write):
    """Join returns a status and Merge has in/out arrays. Verify the actual new or surviving name."""
    if len(names) < 2 or not valid_names(len(names), names):
        raise ValueError("At least two distinct object names are required")
    before = set(read_name_list(model, interface))
    targets = set(names)
    if not targets <= before:
        raise ValueError(f"Missing {interface} objects: {sorted(targets - before)}")
    others = before - targets

    def verify(reply):
        if interface == "FrameObj":
            if type(reply) is not int:
                raise ValueError("Expected scalar Join status")
        elif not (isinstance(reply, (list, tuple)) and len(reply) == 3 and valid_names(reply[0], reply[1])):
            raise ValueError("Invalid Merge output array")
        after = set(read_name_list(model, interface))
        candidates = after - others
        if not others <= after or len(candidates) != 1:
            raise ValueError("Object lists do not identify one merged object")
        return candidates.pop()

    return _edit(model, operation, tuple(names), write, verify)
