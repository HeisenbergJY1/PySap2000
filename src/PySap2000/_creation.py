"""Operation-local name snapshots for explicit creation paths.

No cache survives a batch. Direct calls keep their fresh-query behavior.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Optional

from .com_helper import com_ret, native_return_code, read_name_list, valid_name
from .exceptions import COMError

_scopes = ContextVar("pysap_creation_scopes", default=())


@dataclass
class _CreationScope:
    model: object
    names: dict = field(default_factory=dict)


def _cache(model):
    return next((scope.names for scope in reversed(_scopes.get()) if scope.model is model), None)


@contextmanager
def creation_scope(model):
    if _cache(model) is not None:
        yield
        return
    scope = _CreationScope(model)
    token = _scopes.set((*_scopes.get(), scope))
    try:
        yield
    finally:
        scope.model = None
        scope.names.clear()
        _scopes.reset(token)


def creation_names(model, interface):
    """Cache only a successful, structurally consistent native name list.

    Read failures must stop the current creation attempt; treating them as an
    empty list could create a native object under an unexpected assigned name.
    A later attempt retries the native query.
    """
    cache = _cache(model)
    if cache is not None and interface in cache:
        return cache[interface]
    names = set(read_name_list(model, interface))
    if cache is not None:
        cache[interface] = names
    return names


@dataclass
class _WriteTrace:
    operation: Optional[str] = None
    native_return_code: Optional[int] = None
    completed_steps: list = field(default_factory=list)


_trace = ContextVar("pysap_creation_trace", default=None)


@contextmanager
def creation_trace():
    """Record only explicit creation writes, never incidental reads or refreshes."""
    trace = _WriteTrace()
    token = _trace.set(trace)
    try:
        yield trace
    finally:
        _trace.reset(token)


def creation_write(callback, *, context, assign_to=None):
    """Keep the integer hook API, tracing the native step even if it raises."""
    trace = _trace.get()
    if trace is not None:
        trace.operation, trace.native_return_code = context, None
    result = callback()
    if trace is not None:
        trace.native_return_code = native_return_code(result)
    code = com_ret(result, context=context)
    if code:
        return code
    if trace is not None:
        trace.completed_steps.append(context)
    if assign_to is None:
        return code
    # Area adds can echo point/coordinate arrays before the name.
    lengths = {"AreaObj.AddByPoint": (2, 3), "AreaObj.AddByCoord": (2, 5)}
    if (not isinstance(result, (list, tuple)) or len(result) not in lengths.get(context, (2,))
            or not valid_name(result[-2])):
        raise COMError("Native add reported success without a valid assigned name", details={
            "operation": context, "context": context, "object": assign_to.no,
            "write_completed": True, "return_code": 0, "malformed": True,
        })
    assign_to.no = result[-2]
    return code


def created(model, obj):
    cache = _cache(model)
    if cache is None:
        return
    interface = getattr(obj, "_object_type", None)
    if interface is None:
        cache.clear()  # Custom hooks may create any kind of model entity.
        return
    name = getattr(obj, "no", None)
    if name is None:
        name = getattr(obj, "name", None)
    if name is not None and interface in cache:
        cache[interface].add(str(name))
    if interface in {"FrameObj", "AreaObj", "CableObj", "LinkObj"} and (getattr(obj, "start_x", None) is not None
            or getattr(obj, "x_coords", None) is not None):
        cache.pop("PointObj", None)  # Coordinate creation can add/merge joints.


def invalidate_creation_names(model):
    """A failed or external write can leave partially created native objects."""
    cache = _cache(model)
    if cache is not None:
        cache.clear()
