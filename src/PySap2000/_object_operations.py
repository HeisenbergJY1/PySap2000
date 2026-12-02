"""Internal implementation of Application's public object operations.

Connection ownership and model lifecycle remain in ``application``; this module
only dispatches object CRUD hooks. Users should continue to use ``Application``.
"""
from __future__ import annotations

import inspect
from time import perf_counter
from itertools import chain
from numbers import Integral
from typing import Callable, Iterable, List, Type, TypeVar, Union

from .batch import BatchItemResult, BatchResult
from ._creation import invalidate_creation_names
from .com_helper import com_ret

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

    def create_object(self, obj: 'Creatable') -> int:
        """
        Create a single object.

        Args:
            obj: Object to create, such as `Point`, `Frame`, or `Material`

        Returns:
            `0` on success

        Raises:
            SAPConnectionError: The COM connection is no longer valid
            ObjectError: The object does not support create operations

        Example:
            app.create_object(Point(no=1, x=0, y=0, z=0))
            app.create_object(Frame(no=1, start_point=1, end_point=2))
        """
        self._ensure_connected()
        if hasattr(obj, '_create'):
            from .database_tables import DatabaseTables
            DatabaseTables.clear_table_cache(self._model)
            from ._creation import invalidate_creation_names
            try:
                ret = obj._create(self._model)
            except BaseException:
                invalidate_creation_names(self._model)
                raise
            if ret not in (0, -1):
                invalidate_creation_names(self._model)
            desc = self._obj_desc(obj)
            if ret == 0:
                from ._creation import created
                created(self._model, obj)
                _logger.info(f"Created {desc}")
            elif ret == -1:
                pass  # already exists, skipped
            else:
                _logger.warning(f"Failed to create {desc}, ret={ret}")
            return ret
        raise ObjectError(f"{type(obj).__name__} does not support create")
    
    def create_objects(
        self, objs: Iterable[Creatable], *, stop_on_error: bool = True,
        on_progress: Union[Callable[[BatchItemResult], None], None] = None,
    ) -> BatchResult:
        """Create objects and return each outcome, consuming the iterable once.

        ``-1`` means an existing object was skipped. Other nonzero codes are
        failures. Exceptions propagate after cleanup. Completed changes are
        retained; this operation does not provide rollback. ``stop_on_error``
        controls whether to continue after a returned failure code.
        """
        self._ensure_connected()
        iterator = iter(objs)
        sentinel = object()
        first = next(iterator, sentinel)
        if first is sentinel:
            return BatchResult()
        items = []
        started = perf_counter()
        try:
            from ._creation import creation_scope
            with self.modification(), creation_scope(self._model):
                for index, obj in enumerate(chain((first,), iterator)):
                    try:
                        raw_code = self.create_object(obj)
                        skipped = isinstance(raw_code, Integral) and not isinstance(raw_code, bool) and raw_code == -1
                        code = -1 if skipped else com_ret(raw_code, context=f"create {self._obj_desc(obj)}")
                    except Exception as exc:
                        details = getattr(exc, "details", {})
                        items.append(BatchItemResult(
                            index, type(obj).__name__,
                            str(getattr(obj, "no", "") or getattr(obj, "name", "")),
                            "failed", details.get("return_code", -1),
                        ))
                        raise
                    status = "skipped" if skipped else ("created" if code == 0 else "failed")
                    item = BatchItemResult(index, type(obj).__name__, str(getattr(obj, "no", None) or getattr(obj, "name", "")), status, code)
                    items.append(item)
                    if on_progress is not None:
                        on_progress(item)
                    if status == "failed" and stop_on_error:
                        break
        except Exception as exc:
            exc.batch_result = BatchResult(tuple(items))
            if hasattr(exc, "details"):
                exc.details["batch_result"] = exc.batch_result.to_dict()
            raise
        result = BatchResult(tuple(items))
        _logger.info("Batch created %s, skipped %s, failed %s", result.created, result.skipped, result.failed,
                     extra={"event": "batch_create_completed", "operation": "create_objects",
                            "created_count": result.created, "skipped_count": result.skipped, "failed_count": result.failed,
                            "attempted": result.attempted, "elapsed_seconds": perf_counter() - started})
        return result

    def create_object_list(self, objs: Iterable[Creatable]) -> int:
        """Create all objects; return the first failure code, or zero on success.

        For per-object outcomes use :meth:`create_objects`. Existing objects
        (code -1) are counted as skips. Exceptions still propagate.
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

    def update_object(self, obj: 'Updatable') -> int:
        """
        Update a single object.
        
        Args:
            obj: Object to update
            
        Returns:
            `0` on success
            
        Raises:
            SAPConnectionError: The COM connection is no longer valid
            ObjectError: The object does not support update operations
        """
        self._ensure_connected()
        if hasattr(obj, '_update'):
            from .database_tables import DatabaseTables
            DatabaseTables.clear_table_cache(self._model)
            ret = obj._update(self._model)
            desc = self._obj_desc(obj)
            if ret == 0:
                _logger.info(f"Updated {desc}")
            else:
                _logger.warning(f"Failed to update {desc}, ret={ret}")
            return ret
        raise ObjectError(f"{type(obj).__name__} does not support update")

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
