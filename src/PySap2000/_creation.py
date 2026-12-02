"""Operation-local name snapshots for explicit creation paths.

No cache survives a batch. Direct calls keep their fresh-query behavior.
"""
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from numbers import Integral

from .exceptions import COMError

from .com_helper import readback_data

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
    operation = f"{interface}.GetNameList"
    try:
        count, values = readback_data(
            getattr(model, interface).GetNameList(0, []), 2, context=operation,
        )
    except COMError:
        raise
    except Exception as exc:
        raise COMError("Cannot enumerate names before creation", details={"context": operation}) from exc
    if (isinstance(count, bool) or not isinstance(count, Integral) or count < 0
            or not isinstance(values, (list, tuple)) or count != len(values)
            or any(not isinstance(value, str) or not value for value in values)
            or len(set(values)) != count):
        raise COMError("Invalid object-name list", details={"context": operation})
    names = set(values)
    if cache is not None:
        cache[interface] = names
    return names


def created(model, obj):
    cache = _cache(model)
    if cache is None:
        return
    interface = getattr(obj, "_object_type", None)
    if interface is None:
        cache.clear()  # Custom hooks may create any kind of model entity.
        return
    name = getattr(obj, "no", None) or getattr(obj, "name", None)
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
