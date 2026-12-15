"""Internal implementation of Application's public object operations.

Connection ownership and model lifecycle remain in ``application``; this module
only dispatches object CRUD hooks. Users should continue to use ``Application``.
"""
from __future__ import annotations

import inspect
from itertools import chain
from time import perf_counter
from typing import Callable, Iterable, List, Type, TypeVar, Union

from ._creation import (
    created, creation_scope, creation_trace, geometry_preflight, invalidate_creation_names, verify_geometry,
)
from .batch import BatchItemResult, BatchResult, CreateSkip
from .com_helper import com_ret
from .contracts import model_operation
from .exceptions import ObjectError
from .logger import get_logger
from .utils.protocols import Creatable, Deletable, Gettable, Updatable

_logger = get_logger("application")
T = TypeVar("T")


class ObjectOperations:
    """Object-operation implementation shared by Application."""

    @staticmethod
    def _obj_desc(obj) -> str:
        """Build a short object description for log messages."""
        from PySap2000.structure_core.point import Point
        from PySap2000.structure_core.frame import Frame
        from PySap2000.structure_core.area import Area
        from PySap2000.structure_core.cable import Cable
        from PySap2000.structure_core.link import Link

        type_name = type(obj).__name__
        no = getattr(obj, 'no', None) or getattr(obj, 'name', None)
        if isinstance(obj, Point):
            x = getattr(obj, 'x', 0)
            y = getattr(obj, 'y', 0)
            z = getattr(obj, 'z', 0)
            return f"Point({no}, x={x}, y={y}, z={z})"
        elif isinstance(obj, Frame):
            sp = getattr(obj, 'start_point', '')
            ep = getattr(obj, 'end_point', '')
            sec = getattr(obj, 'section', '')
            return f"Frame({no}, {sp}->{ep}, sec={sec})"
        elif isinstance(obj, Area):
            return f"Area({no})"
        elif isinstance(obj, Cable):
            return f"Cable({no})"
        elif isinstance(obj, Link):
            return f"Link({no})"
        elif no is not None:
            return f"{type_name}({no})"
        return type_name

    @staticmethod
    def _object_name(obj):
        value = getattr(obj, "no", None)
        if value is None:
            value = getattr(obj, "name", None)
        return None if value is None or value == "" else str(value)

    @model_operation(read_only=False)
    def create_object(self, obj: Creatable) -> int:
        """Legacy integer API. Use create_object_result to distinguish skips from native -1."""
        return self.create_object_result(obj).return_code

    @model_operation(read_only=False)
    def create_object_result(self, obj: Creatable, *, verify: bool = False,
                             bind_connectivity: bool = False) -> BatchItemResult:
        """Run exactly one creation and return its outcome (index 0).

        For Point, Frame and Area, verify=True checks the new name, geometry and
        any explicitly assigned section. With explicit endpoint names, setting
        bind_connectivity=True permits one connectivity edit on the new frame.
        Raised errors, including strict-mode failures, retain the original
        exception and expose the attempted write as ``exc.creation_result``.
        """
        self._ensure_connected()
        if verify is True:
            with creation_scope(self._model):
                return self._create_item(obj, 0, verify=True, bind_connectivity=bind_connectivity)
        return self._create_item(obj, 0, verify=verify, bind_connectivity=bind_connectivity)

    def _create_item(self, obj: Creatable, index: int, *, verify=False, bind_connectivity=False) -> BatchItemResult:
        from .database_tables import DatabaseTables
        requested = self._object_name(obj)
        object_type = type(obj).__name__
        actual = None
        verification = "not_requested"
        with creation_trace() as trace:
            try:
                if not hasattr(obj, "_create"):
                    raise ObjectError(f"{object_type} does not support create")
                if type(verify) is not bool or type(bind_connectivity) is not bool or (bind_connectivity and not verify):
                    raise ValueError("Use boolean options and verify=True when binding connectivity")
                if verify:
                    verification = "preflight_failed"
                    invalidate_creation_names(self._model)
                    before = geometry_preflight(self._model, obj)
                    if requested in before:
                        return BatchItemResult(index, object_type, requested, "skipped", -1,
                                               requested_name=requested, message="Already exists",
                                               verification_status="occupied")
                    verification = "not_verified"
                DatabaseTables.clear_table_cache(self._model)
                raw = obj._create(self._model)
                if raw is CreateSkip.ALREADY_EXISTS:
                    return BatchItemResult(index, object_type, requested or "", "skipped", -1,
                                           requested_name=requested, message="Already exists")
                # Native hooks already checked their status. Validate third-party hooks too.
                code = int(raw) if trace.operation else com_ret(raw, context=f"{object_type}._create")
                actual = self._object_name(obj) if not code and trace.operation else None
                if verify and not code:
                    verification = "readback_failed"
                    mismatch = verify_geometry(self._model, obj, before, trace, bind_connectivity)
                    if mismatch:
                        invalidate_creation_names(self._model)
                        return BatchItemResult(
                            index, object_type, actual or requested or "", "failed", -1,
                            requested_name=requested, actual_name=actual, operation=trace.operation,
                            native_return_code=trace.native_return_code, completed_steps=tuple(trace.completed_steps),
                            message=mismatch, verification_status="mismatch", actual_points=trace.actual_points,
                            connectivity_attempted=trace.connectivity_attempted,
                        )
                    verification = "verified"
                if code:
                    invalidate_creation_names(self._model)
                    _logger.warning("Failed to create %s, ret=%s", self._obj_desc(obj), code)
                else:
                    created(self._model, obj)
                    _logger.info("Created %s", self._obj_desc(obj))
                return BatchItemResult(
                    index, object_type, actual or requested or "", "failed" if code else "created", code,
                    requested_name=requested, actual_name=actual, operation=trace.operation,
                    native_return_code=trace.native_return_code, completed_steps=tuple(trace.completed_steps),
                    message=f"{trace.operation or object_type} failed (status {code})" if code else "",
                    verification_status=verification, actual_points=trace.actual_points,
                    connectivity_attempted=trace.connectivity_attempted,
                )
            except BaseException as exc:
                invalidate_creation_names(self._model)
                details = getattr(exc, "details", {})
                operation = details.get("operation") or trace.operation
                native = details.get("native_return_code", trace.native_return_code)
                exc.creation_result = BatchItemResult(
                    index, object_type, requested or "", "failed", details.get("return_code") or -1,
                    requested_name=requested, actual_name=actual, operation=operation, native_return_code=native,
                    verification_status=verification, actual_points=trace.actual_points,
                    connectivity_attempted=trace.connectivity_attempted,
                    message=str(exc), completed_steps=tuple(trace.completed_steps),
                )
                if hasattr(exc, "details"):
                    if verify and trace.completed_steps:
                        details.update(retryable=False, side_effects_possible=True, verification_status=verification)
                    details.setdefault("object", requested)
                    if operation:
                        details.setdefault("operation", operation)
                    details["creation_result"] = exc.creation_result.to_dict()
                raise

    @model_operation(read_only=False)
    def create_objects(
        self, objs: Iterable[Creatable], *, stop_on_error: bool = True,
        on_progress: Union[Callable[[BatchItemResult], None], None] = None,
        verify: bool = False, bind_connectivity: bool = False,
    ) -> BatchResult:
        """Create objects and return each outcome, consuming the iterable once.

        ``CreateSkip.ALREADY_EXISTS`` marks verified skips. All other nonzero codes are
        failures. Exceptions propagate after cleanup. Completed changes are
        retained; this operation does not provide rollback. ``stop_on_error``
        controls whether to continue after a returned failure code. Verification
        and connectivity binding follow the same rules as create_object_result.
        """
        self._ensure_connected()
        items = []
        started = perf_counter()
        try:
            iterator = iter(objs)
            sentinel = object()
            first = next(iterator, sentinel)
            if first is sentinel:
                return BatchResult()
            with self.modification(), creation_scope(self._model):
                for index, obj in enumerate(chain((first,), iterator)):
                    try:
                        item = self._create_item(obj, index, verify=verify, bind_connectivity=bind_connectivity)
                    except Exception as exc:
                        if hasattr(exc, "creation_result"):
                            items.append(exc.creation_result)
                        raise
                    items.append(item)
                    if on_progress is not None:
                        on_progress(item)
                    if not item.success and stop_on_error:
                        break
        except Exception as exc:
            exc.batch_result = BatchResult(tuple(items), interrupted=True)
            if hasattr(exc, "details"):
                exc.details["batch_result"] = exc.batch_result.to_dict()
            raise
        result = BatchResult(tuple(items))
        _logger.info("Batch created %s, skipped %s, failed %s", result.created, result.skipped, result.failed,
                     extra={"event": "batch_create_completed", "operation": "create_objects",
                            "created_count": result.created, "skipped_count": result.skipped, "failed_count": result.failed,
                            "attempted": result.attempted, "elapsed_seconds": perf_counter() - started})
        return result

    @model_operation(read_only=False)
    def create_object_list(self, objs: Iterable[Creatable]) -> int:
        """Create all objects; return the first failure code, or zero on success.

        For per-object outcomes use :meth:`create_objects`. Existing objects
        verified by the library are counted as skips. Exceptions still propagate.
        """
        return self.create_objects(objs, stop_on_error=False).return_code

    def get_object(self, obj: 'Gettable') -> T:
        """
        Retrieve a single object.
        
        Args:
            obj: Object with a `no` attribute identifying the target item
            
        Returns:
            The same object populated with data
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
            ObjectError: The object does not support get operations
            
        Example:
            point = app.get_object(Point(no=1))
            print(point.x, point.y, point.z)
        """
        self._ensure_connected()
        if hasattr(obj, '_get'):
            result = obj._get(self._model)
            desc = self._obj_desc(result)
            _logger.info(f"Retrieved {desc}")
            return result
        raise ObjectError(f"{type(obj).__name__} does not support get")
    
    def get_object_list(self, obj_type: Type[T], nos: List[Union[int, str]] = None) -> List[T]:
        """
        Retrieve multiple objects.
        
        Args:
            obj_type: Object class
            nos: Optional list of object identifiers; `None` means fetch all
            
        Returns:
            A list of objects
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
            ObjectError: The object type does not support bulk retrieval
        """
        self._ensure_connected()

        bulk_getters = [
            candidate
            for attr_name in ("get_all", "_get_all")
            if callable(candidate := getattr(obj_type, attr_name, None))
        ]

        if nos is not None:
            from ._names import normalize_names
            nos = normalize_names(nos)
            if not nos:
                return []
            for bulk_getter in bulk_getters:
                arguments = self._filtered_bulk_arguments(bulk_getter, self._model, nos)
                if arguments is not None:
                    args, kwargs = arguments
                    return bulk_getter(*args, **kwargs)
            if bulk_getters:
                raise ObjectError(
                    f"{obj_type.__name__} does not support filtered bulk retrieval"
                )
        elif bulk_getters:
            return bulk_getters[0](self._model)

        raise ObjectError(f"{obj_type.__name__} does not support get_all")

    @staticmethod
    def _filtered_bulk_arguments(bulk_getter, model, names):
        """Bind a name filter before calling, without masking errors in the getter."""
        try:
            signature = inspect.signature(bulk_getter)
        except (TypeError, ValueError):
            return None

        parameters = signature.parameters
        candidates = []
        for key in ("names", "nos"):
            parameter = parameters.get(key)
            if parameter is not None:
                if parameter.kind == inspect.Parameter.POSITIONAL_ONLY:
                    candidates.append(((model, names), {}))
                else:
                    candidates.append(((model,), {key: names}))
        if any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in parameters.values()):
            candidates.append(((model, names), {}))
        if any(p.kind == inspect.Parameter.VAR_KEYWORD for p in parameters.values()):
            candidates.append(((model,), {"names": names}))
        for args, kwargs in candidates:
            try:
                signature.bind(*args, **kwargs)
            except TypeError:
                continue
            return args, kwargs
        return None

    @staticmethod
    def _supports_name_filtered_bulk_get(bulk_getter) -> bool:
        return ObjectOperations._filtered_bulk_arguments(bulk_getter, None, []) is not None

    @model_operation(read_only=False)
    def update_object(self, obj: Updatable, *, fields=None, verify=False) -> int:
        """Patch fields and return an integer. Material and link setters always verify."""
        self._ensure_connected()
        if not hasattr(obj, "_update"):
            raise ObjectError(f"{type(obj).__name__} does not support update")
        return self.update_object_result(obj, fields=fields, verify=verify).return_code

    @model_operation(read_only=False)
    def update_object_result(self, obj: Updatable, *, fields=None, verify=True):
        """Report the verified steps, or inspect exc.operation_result after an interruption."""
        from ._operations import update_result
        self._ensure_connected()
        return update_result(self._model, obj, fields=fields, verify=verify)

    @model_operation(read_only=False)
    def rename_object_result(self, obj, new_name: str, *, verify=True):
        """Rename and compare the typed inventory before and after the write."""
        from ._operations import identity_result
        self._ensure_connected()
        return identity_result(self._model, obj, "rename", new_name, verify=verify)

    @model_operation(read_only=False)
    def delete_object_result(self, obj: Deletable, *, verify=True):
        """Delete and verify absence. A confirmed missing object is skipped."""
        from ._operations import identity_result
        self._ensure_connected()
        return identity_result(self._model, obj, "delete", verify=verify)

    @model_operation(read_only=False)
    def rename_object(self, obj, new_name: str) -> int:
        """
        Rename an object.
        
        Args:
            obj: Object to rename; it must provide a `change_name` method
            new_name: New object name
            
        Returns:
            `0` on success
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
            ObjectError: The object does not support rename operations
            
        Example:
            app.rename_object(Frame(no="1"), "F1")
        """
        self._ensure_connected()
        if hasattr(obj, 'change_name'):
            from .database_tables import DatabaseTables
            DatabaseTables.clear_table_cache(self._model)
            invalidate_creation_names(self._model)
            old_name = getattr(obj, 'no', '?')
            ret = obj.change_name(self._model, new_name)
            type_name = type(obj).__name__
            if ret == 0:
                _logger.info(f"Renamed {type_name}({old_name}) -> {new_name}")
            else:
                _logger.warning(f"Failed to rename {type_name}({old_name}) -> {new_name}, ret={ret}")
            return ret
        raise ObjectError(f"{type(obj).__name__} does not support rename")
    
    @model_operation(read_only=False)
    def delete_object(self, obj: 'Deletable') -> int:
        """
        Delete a single object.

        Args:
            obj: Object to delete; it must provide a `no` attribute

        Returns:
            `0` on success

        Raises:
            SAPConnectionError: The COM connection is no longer valid
            ObjectError: The object does not support delete operations
        """
        self._ensure_connected()
        if hasattr(obj, '_delete'):
            from .database_tables import DatabaseTables
            DatabaseTables.clear_table_cache(self._model)
            invalidate_creation_names(self._model)
            ret = obj._delete(self._model)
            desc = self._obj_desc(obj)
            if ret == 0:
                _logger.info(f"Deleted {desc}")
            else:
                _logger.warning(f"Failed to delete {desc}, ret={ret}")
            return ret
        raise ObjectError(f"{type(obj).__name__} does not support delete")
