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


def creation_names(model, interface, *, refresh=False):
    """Cache only a successful, structurally consistent native name list.

    Read failures must stop the current creation attempt; treating them as an
    empty list could create a native object under an unexpected assigned name.
    A later attempt retries the native query.
    """
    cache = _cache(model)
    if not refresh and cache is not None and interface in cache:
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
    connectivity_attempted: bool = False
    actual_points: tuple = ()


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


def geometry_preflight(model, obj):
    from .batch import occupied_creation_names
    from .structure_core import Area, Frame, Point
    from .structure_core.point import PointCoordinateSystemType

    if not isinstance(obj, (Point, Frame, Area)):
        raise TypeError("Verified creation supports Point, Frame and Area only")
    if isinstance(obj, Point) and obj.coordinate_system_type != PointCoordinateSystemType.CARTESIAN:
        raise ValueError("Verified point creation requires Cartesian coordinates")
    return occupied_creation_names(model, obj._object_type[:-3].lower())


def _coordinates(model, names, system):
    from .structure_core import Point
    return [Point(no=name, coordinate_system=system)._get_coord_cartesian(model) for name in names]


def _coordinates_match(actual, requested):
    from math import isclose

    return len(actual) == len(requested) and all(
        isclose(a, b, rel_tol=1e-10, abs_tol=1e-10)
        for xyz, expected in zip(actual, requested) for a, b in zip(xyz, expected)
    )


def _same_boundary(actual, expected, matches):
    # Starting vertex may rotate. Reversal would change the area normal.
    return len(actual) == len(expected) and any(
        matches(actual[i:] + actual[:i], expected) for i in range(len(actual))
    )


def verify_geometry(model, obj, before, trace, bind_connectivity):
    """Return a mismatch explanation. A failed native read propagates separately."""
    from .structure_core import Area, Frame, Point
    from .frame.property import get_frame_assignment_name

    name = str(obj.no)
    interface = obj._object_type
    if not trace.operation:
        return "No native creation operation was recorded."
    if name in before or name not in read_name_list(model, interface):
        return f"New object creation was not confirmed by native name readback ({name!r})."
    if isinstance(obj, Point):
        if not _coordinates_match(_coordinates(model, [name], obj.coordinate_system), [(obj.x, obj.y, obj.z)]):
            return "Point coordinates were not confirmed."
        return ""
    if isinstance(obj, Frame):
        points = trace.actual_points = Frame.get_endpoints(model, name)
        if obj.start_x is None:
            expected = (str(obj.start_point), str(obj.end_point))
            code = 0
            if points != expected and bind_connectivity:
                trace.connectivity_attempted = True
                trace.operation, trace.native_return_code = "EditFrame.ChangeConnectivity", None
                code = model.EditFrame.ChangeConnectivity(name, *expected)
                trace.native_return_code = native_return_code(code)
                if type(code) is int and code == 0:
                    trace.completed_steps.append(trace.operation)
                points = trace.actual_points = Frame.get_endpoints(model, name)
            if type(code) is not int or code != 0 or points != expected:
                return f"Frame connectivity was not confirmed (status {code!r}, observed {points!r})."
        else:
            expected = [(obj.start_x, obj.start_y or 0, obj.start_z or 0),
                        (obj.end_x, obj.end_y or 0, obj.end_z or 0)]
            if not _coordinates_match(_coordinates(model, points, obj.coordinate_system), expected):
                return "Frame endpoint coordinates were not confirmed."
        if obj.section and obj.section != "Default" and get_frame_assignment_name(model, name) != obj.section:
            return "Frame section was not confirmed."
    elif isinstance(obj, Area):
        area = Area.get_basic(model, name)
        points = trace.actual_points = tuple(area.points)
        if obj.points is not None:
            valid = _same_boundary(points, tuple(map(str, obj.points)), lambda a, b: a == b)
        else:
            xyz = list(zip(obj.x_coords, obj.y_coords, obj.z_coords))
            valid = _same_boundary(_coordinates(model, points, obj.coordinate_system), xyz, _coordinates_match)
        if not valid:
            return "Area vertices or winding were not confirmed."
        if obj.section and obj.section != "Default" and area.section != obj.section:
            return "Area property was not confirmed."
    return ""
