# -*- coding: utf-8 -*-
"""
tables.py - Core classes for interactive table editing

Wraps SAP2000 `DatabaseTables` interface.

API Reference:
    - DatabaseTables.GetAvailableTables
    - DatabaseTables.GetAllTables
    - DatabaseTables.GetAllFieldsInTable
    - DatabaseTables.GetTableForDisplayArray
    - DatabaseTables.GetTableForEditingArray
    - DatabaseTables.SetTableForEditingArray
    - DatabaseTables.ApplyEditedTables
    - DatabaseTables.CancelTableEditing
    - DatabaseTables.ShowTablesInExcel
"""

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from threading import RLock
from typing import Any, Dict, Iterator, List, Optional, Sequence, Tuple, Union
from weakref import WeakSet

from PySap2000._names import normalize_names
from PySap2000._mutation import invalidate_creation_names, invalidate_table_metadata
from PySap2000.com_helper import (
    boolean,
    com_ret,
    integer,
    native_return_code,
    optional_text,
    required_fields,
    required_values,
    text,
    valid_columns,
    valid_name,
    valid_names,
    valid_numbers,
)
from PySap2000.contracts import model_operation
from PySap2000.exceptions import COMError

from .data_classes import ApplyResult, TableData, TableExportFormat, TableField, TableImportType, TableInfo


def _display_names(model, method):
    # SAP2000 26.3 returns a single null BSTR for zero display selections.
    # Keep that exception local to this API and require a successful status.
    def valid(count, names):
        return valid_names(count, names) or (
            type(count) is int and count == 0 and names in (None, (None,), [None])
        )

    count, names = required_fields("DatabaseTables." + method, "display selection",
                                   lambda: getattr(model.DatabaseTables, method)(0, []), 2, validate=valid)
    return list(names) if count else []


def _catalog(model, *, include_empty):
    """Do not cache truncated metadata or invent missing names/import types."""
    method = "GetAllTables" if include_empty else "GetAvailableTables"

    def valid_catalog(count, keys, names, types, *flags):
        return (valid_names(count, keys)
                and all(isinstance(a, (list, tuple)) and len(a) == count for a in (names, types, *flags))
                and all(isinstance(name, str) for name in names)
                and all(type(value) is int for value in types)
                and (not flags or all(isinstance(flag, bool) for flag in flags[0])))

    _, keys, names, types, *flags = required_fields(
        "DatabaseTables." + method, "catalog",
        lambda: getattr(model.DatabaseTables, method)(0, [], [], []),
        (4, 5) if include_empty else 4, validate=valid_catalog,
    )
    return [TableInfo(key, names[i], types[i], flags[0][i] if flags else include_empty)
            for i, key in enumerate(keys)]


def _raw_com_ret(result: Any) -> int:
    if isinstance(result, (list, tuple)):
        return result[-1] if result else -1
    return int(result or 0)


def _normalize_field_key_request(field_keys: Optional[Sequence[str]]) -> List[str]:
    if not field_keys:
        return []
    normalized: List[str] = []
    for value in field_keys:
        text = str(value or "").strip()
        if text:
            normalized.append(text)
    return normalized


def _extract_table_array_payload(result: Any) -> Tuple[int, List[str], int, List[str]]:
    if not isinstance(result, (list, tuple)):
        return 0, [], 0, []

    payload = list(result[:-1])
    data_index: Optional[int] = None
    for index in range(len(payload) - 1, -1, -1):
        if isinstance(payload[index], (list, tuple)):
            data_index = index
            break
    if data_index is None:
        return 0, [], 0, []

    num_records_index: Optional[int] = None
    for index in range(data_index - 1, -1, -1):
        if isinstance(payload[index], int):
            num_records_index = index
            break
    if num_records_index is None:
        return 0, [], 0, []

    field_keys_index: Optional[int] = None
    for index in range(num_records_index - 1, -1, -1):
        if isinstance(payload[index], (list, tuple)):
            field_keys_index = index
            break
    if field_keys_index is None:
        return 0, [], 0, []

    table_version = 0
    for index in range(field_keys_index - 1, -1, -1):
        if isinstance(payload[index], int):
            table_version = int(payload[index])
            break

    field_keys = [str(value or "") for value in list(payload[field_keys_index]) or []]
    num_records = int(payload[num_records_index] or 0)
    data = ["" if value is None else str(value) for value in payload[data_index]]
    return table_version, field_keys, num_records, data


def _normalize_table_key_text(value: str) -> str:
    return " ".join(str(value or "").strip().lower().split())


@dataclass(eq=False)
class _TableReadScope:
    # Shared lifetime/generation only; metadata stays in the caller's ContextVar.
    model: Any
    generation: int = 0
    selection: Optional[Tuple[Tuple[int, str], ...]] = None
    selection_captured: bool = False


@dataclass(frozen=True)
class _TableReadCache:
    scope: _TableReadScope
    generation: int = 0
    tables: Optional[Tuple[TableInfo, ...]] = None
    resolved: Dict[str, str] = field(default_factory=dict)


_table_read_caches: ContextVar[Tuple[_TableReadCache, ...]] = ContextVar(
    "pysap2000_table_read_caches", default=()
)
_active_table_read_scopes: WeakSet[_TableReadScope] = WeakSet()
_table_read_scope_lock = RLock()


def _get_table_read_cache(model) -> Optional[_TableReadCache]:
    for cache in reversed(_table_read_caches.get()):
        if cache.scope.model is model:
            if cache.generation != cache.scope.generation:
                return _TableReadCache(cache.scope, cache.scope.generation)
            return cache
    return None


def _capture_table_read_selection(model) -> None:
    """Capture selection immediately before the first display-table call in a scope."""
    cache = _get_table_read_cache(model)
    if cache is None or cache.scope.selection_captured:
        return
    select_obj = getattr(model, "SelectObj", None)
    if select_obj is not None:
        from PySap2000.selection.select import get_selected_raw, _validate_selection_restorable
        selection = tuple(get_selected_raw(model))
        _validate_selection_restorable(model, selection)
        cache.scope.selection = selection
    cache.scope.selection_captured = True


def _store_table_read_cache(cache: _TableReadCache) -> None:
    # Do not repopulate a scope invalidated while the native call was running.
    if cache.generation != cache.scope.generation:
        return
    # Replace snapshots instead of mutating values inherited by copied contexts.
    _table_read_caches.set(tuple(
        cache if entry.scope is cache.scope else entry
        for entry in _table_read_caches.get()
        if entry.scope.model is not None
    ))


class DatabaseTables:
    """
    Database table manager
    
    Provides static methods for interactive table editing.
    
    Typical workflow:
        1. get_available_tables() - Get available tables
        2. get_table_for_editing() - Get table data
        3. Modify the `TableData` object
        4. set_table_for_editing() - Set modified data
        5. apply_edited_tables() - Apply changes to the model
    
    Example:
        # Read and modify joint coordinates
        data = DatabaseTables.get_table_for_editing(model, "Joint Coordinates")
        data.set_value(0, "XorR", "100")  # Modify X coordinate of the first joint
        DatabaseTables.set_table_for_editing(model, data)
        result = DatabaseTables.apply_edited_tables(model)
        if not result.success:
            print(result.import_log)
    """
    @staticmethod
    @contextmanager
    def read_scope(model) -> Iterator[None]:
        """Reuse available-table metadata and successful key resolutions temporarily.

        Use ``with DatabaseTables.read_scope(model):`` around one read operation.
        Nested scopes for the same model share metadata; different model objects
        remain independent. Metadata is local to the current context, and table
        rows are always read afresh. After mutating ``app.model`` directly
        during a scope, call ``clear_table_cache(app.model)`` before reading
        again. Existing library invalidation calls also clear active scopes.
        Failed resolutions are never cached. SAP2000 display-table reads clear the
        current selection, so the owning scope snapshots and restores it once.
        Standalone display-table calls get a short scope automatically. If a
        selected object type cannot be restored safely, the query fails before
        invoking the table API.
        """
        if _get_table_read_cache(model) is not None:
            yield
            return

        scope = _TableReadScope(model)
        with _table_read_scope_lock:
            _active_table_read_scopes.add(scope)
        _table_read_caches.set((*_table_read_caches.get(), _TableReadCache(scope)))
        operation_error = None
        try:
            yield
        except BaseException as exc:
            operation_error = exc
            try:
                if scope.selection_captured and scope.selection is not None:
                    from PySap2000.selection.select import _restore_selection
                    _restore_selection(model, scope.selection)
            except Exception as restore_error:
                raise COMError("Table read failed and selection restoration also failed", details={
                    "operation": "DatabaseTables.GetTableForDisplayArray",
                    "read_error": str(operation_error),
                    "selection_restore_error": str(restore_error),
                    "selection_restore_supported": False,
                }) from restore_error
            raise
        else:
            if scope.selection_captured and scope.selection is not None:
                from PySap2000.selection.select import _restore_selection
                _restore_selection(model, scope.selection)
        finally:
            # Expire inherited copies too, without retaining the model.
            scope.model = None
            with _table_read_scope_lock:
                _active_table_read_scopes.discard(scope)
            # Preserve updates to outer scopes made while this one was active.
            _table_read_caches.set(tuple(
                cache for cache in _table_read_caches.get()
                if cache.scope.model is not None
            ))

    # ==================== Table query ====================
    
    @staticmethod
    @model_operation(read_only=True)
    def get_available_tables(model) -> List[TableInfo]:
        """
        Get available table list (tables with data)
        
        Args:
            model: SapModel object
        
        Returns:
            list of `TableInfo` objects
        
        Example:
            tables = DatabaseTables.get_available_tables(model)
            for t in tables:
                print(f"{t.table_key}: empty={t.is_empty}, importable={t.is_importable}")
        """
        # API: GetAvailableTables(NumberTables, TableKey[], TableName[], ImportType[])
        cache = _get_table_read_cache(model)
        if cache is not None and cache.tables is not None:
            return [TableInfo(**table.__dict__) for table in cache.tables]

        tables = _catalog(model, include_empty=False)
        if cache is not None:
            _store_table_read_cache(replace(
                cache, tables=tuple(TableInfo(**table.__dict__) for table in tables)
            ))
        return tables

    @staticmethod
    def clear_table_cache(model=None) -> None:
        """Invalidate matching active scopes, including inherited context copies."""
        with _table_read_scope_lock:
            if not _active_table_read_scopes:
                return
            for scope in _active_table_read_scopes:
                if model is None or scope.model is model:
                    scope.generation += 1
        _table_read_caches.set(tuple(
            _TableReadCache(cache.scope, cache.scope.generation)
            if cache.generation != cache.scope.generation else cache
            for cache in _table_read_caches.get()
            if cache.scope.model is not None
        ))

    @staticmethod
    def resolve_table_key(model, table_key: str, *, required: bool = False) -> str:
        requested_key = str(table_key or "").strip()
        if not requested_key:
            return ""

        cache = _get_table_read_cache(model)
        if cache is not None and requested_key in cache.resolved:
            return cache.resolved[requested_key]
        generation = cache.generation if cache is not None else None

        normalized_requested = _normalize_table_key_text(requested_key)
        resolved_key = requested_key

        try:
            available_tables = DatabaseTables.get_available_tables(model)
        except COMError as exc:
            from PySap2000.config import config
            if required or config.strict_mode:
                exc.details["table_key"] = table_key
                raise
            # Compatibility lookup only: try the literal key, never cache the failure.
            available_tables = []
        if available_tables:
            exact_match = next(
                (item.table_key for item in available_tables if item.table_key == requested_key),
                "",
            )
            if exact_match:
                resolved_key = exact_match
            else:
                normalized_matches = [
                    item.table_key
                    for item in available_tables
                    if _normalize_table_key_text(item.table_key) == normalized_requested
                ]
                if len(normalized_matches) == 1:
                    resolved_key = normalized_matches[0]
                else:
                    suffix_matches = [
                        item.table_key
                        for item in available_tables
                        if _normalize_table_key_text(item.table_key).endswith(normalized_requested)
                    ]
                    if len(suffix_matches) == 1:
                        resolved_key = suffix_matches[0]
                    else:
                        contains_matches = [
                            item.table_key
                            for item in available_tables
                            if normalized_requested in _normalize_table_key_text(item.table_key)
                        ]
                        if len(contains_matches) == 1:
                            resolved_key = contains_matches[0]
                        else:
                            resolved_key = ""

        cache = _get_table_read_cache(model)
        if cache is not None and cache.generation == generation:
            if available_tables and resolved_key:
                _store_table_read_cache(replace(
                    cache, resolved={**cache.resolved, requested_key: resolved_key}
                ))
            else:
                # A miss must retry the catalogue too: dropping only a negative
                # key would keep resolving against the same stale table list.
                _store_table_read_cache(_TableReadCache(cache.scope, cache.scope.generation))
        return resolved_key
    
    @staticmethod
    def get_available_table_keys(model) -> List[str]:
        """
        Get available table-key list (compact helper)
        
        Args:
            model: SapModel object
        
        Returns:
            List of table keys
        """
        tables = DatabaseTables.get_available_tables(model)
        return [t.table_key for t in tables]
    
    @staticmethod
    @model_operation(read_only=True)
    def get_all_tables(model) -> List[TableInfo]:
        """
        Get all tables (including empty tables)
        
        Args:
            model: SapModel object
        
        Returns:
            list of `TableInfo` objects
        """
        return _catalog(model, include_empty=True)

    @staticmethod
    def get_all_table_keys(model) -> List[str]:
        """
        Get all table keys (compact helper)
        
        Args:
            model: SapModel object
        
        Returns:
            List of table keys
        """
        tables = DatabaseTables.get_all_tables(model)
        return [t.table_key for t in tables]
    
    @staticmethod
    def get_fields_in_table(model, table_key: str, table_version: int = 0) -> List[TableField]:
        """
        Get all fields in a table
        
        Args:
            model: SapModel object
            table_key: table key
            table_version: Table version (default `0`)
        
        Returns:
            list of `TableField` objects
        
        Example:
            fields = DatabaseTables.get_fields_in_table(model, "Joint Coordinates")
            for f in fields:
                print(f"{f.field_key}: {f.description} ({f.units})")
        """
        # API: GetAllFieldsInTable(TableKey, TableVersion, NumberFields, 
        #      FieldKey[], FieldName[], Description[], UnitsString[], IsImportable[])
        # Returns: [TableVersion, NumberFields, FieldKey[], FieldName[], Description[], UnitsString[], IsImportable[], ret]
        def valid(version, n, keys, labels, descriptions, units, flags):
            return (integer(version) and valid_columns(n, keys, labels, descriptions, units, flags)
                    and len(set(keys or ())) == n and all(map(valid_name, keys or ()))
                    and all(map(text, labels or ())) and all(map(boolean, flags or ()))
                    and all(map(optional_text, descriptions or ())) and all(map(optional_text, units or ())))

        _, count, keys, labels, descriptions, units, flags = required_fields(
            "DatabaseTables.GetAllFieldsInTable", table_key,
            lambda: model.DatabaseTables.GetAllFieldsInTable(table_key, table_version, 0, [], [], [], [], []),
            7, validate=valid,
        )
        return [TableField(keys[i], labels[i], descriptions[i], units[i], flags[i]) for i in range(count)]
    
    @staticmethod
    def get_all_fields_in_table(
        model,
        table_key: str,
        table_version: int = 0
    ) -> Tuple[List[str], List[str], List[str], List[str], List[bool]]:
        """
        Get all fields in a table (raw format)
        
        Args:
            model: SapModel object
            table_key: table key
            table_version: table version
        
        Returns:
            (field_keys, field_names, descriptions, units, is_importable) tuple
        """
        fields = DatabaseTables.get_fields_in_table(model, table_key, table_version)
        return (
            [f.field_key for f in fields],
            [f.field_name for f in fields],
            [f.description for f in fields],
            [f.units for f in fields],
            [f.is_importable for f in fields]
        )

    
    # ==================== Read tables ====================
    
    @staticmethod
    @model_operation(read_only=True)
    def get_table_for_display(
        model,
        table_key: str,
        field_keys: List[str] = None,
        group_name: str = "",
        *, required: bool = False,
    ) -> Optional[TableData]:
        """
        Get display table data (array format).
        
        Args:
            model: SapModel object
            table_key: table key
            field_keys: Field keys to retrieve. `None` or `[""]` means all fields.
            required: Reject missing, failed, or malformed native reads with COMError.
            group_name: Group name. Empty string or `"All"` means all objects.
        
        Returns:
            `TableData` object, or `None` on failure
        
        Example:
            data = DatabaseTables.get_table_for_display(
                model, 
                "Frame Section Assignments"
            )
            if data:
                for row in data.iter_dicts():
                    print(row)
        """
        if _get_table_read_cache(model) is None:
            with DatabaseTables.read_scope(model):
                return DatabaseTables.get_table_for_display(
                    model, table_key, field_keys, group_name, required=required
                )

        operation = "DatabaseTables.GetTableForDisplayArray"
        details = {"operation": operation, "table_key": table_key, "object": table_key}
        resolved_table_key = DatabaseTables.resolve_table_key(model, table_key, required=required)
        if not resolved_table_key:
            if required:
                raise COMError("Required table unavailable", details=details)
            return None
        normalized_field_keys = _normalize_field_key_request(field_keys)

        from PySap2000.config import config
        # Only optional, non-strict callers may retry with all fields. A second
        # request must not hide the native failure of a required projection.
        _capture_table_read_selection(model)
        call_variants = [normalized_field_keys]
        if not required and not config.strict_mode:
            call_variants.append([""])

        try:
            for requested_fields in call_variants:
                final_result = model.DatabaseTables.GetTableForDisplayArray(
                    resolved_table_key, requested_fields, group_name, 0, [], 0, []
                )
                if native_return_code(final_result) == 0:
                    break
            ret = com_ret(final_result, context=operation)
        except COMError as exc:
            exc.details.update(details)
            raise
        except Exception as exc:
            if not required:
                raise
            raise COMError("Display table read failed", details={**details, "error": str(exc)}) from exc
        if ret != 0:
            if required:
                raise COMError("Display table read failed", details={**details, "return_code": ret,
                               "native_return_code": native_return_code(final_result)})
            return None
        if required:
            details.update(return_code=0, native_return_code=0)
            # Some versions echo the requested key array before the four output fields.
            if (not isinstance(final_result, (tuple, list)) or len(final_result) not in (5, 6)
                    or type(final_result[-5]) is not int or type(final_result[-3]) is not int
                    or not isinstance(final_result[-4], (tuple, list))
                    or not isinstance(final_result[-2], (tuple, list))):
                raise COMError("Malformed display table response", details=details)

        table_version, included_field_keys, num_records, data = _extract_table_array_payload(final_result)
        table = TableData(
            table_key=resolved_table_key,
            table_version=table_version,
            field_keys=included_field_keys,
            num_records=num_records,
            data=data,
        )
        if required:
            try:
                table.validate()
            except (TypeError, ValueError) as exc:
                raise COMError("Invalid display table", details={**details, "error": str(exc)}) from exc
        return table

    @staticmethod
    def get_table_for_editing(
        model,
        table_key: str,
        group_name: str = ""
    ) -> TableData:
        """
        Get editable table data (array format).
        
        Similar to `get_table_for_display`, but returns editable data.
        
        Args:
            model: SapModel object
            table_key: table key
            group_name: group name (this parameter is currently inactive)
        
        Returns:
            `TableData` object
        
        Example:
            data = DatabaseTables.get_table_for_editing(model, "Joint Coordinates")
            data.set_value(0, "XorR", "100")
            DatabaseTables.set_table_for_editing(model, data)
            DatabaseTables.apply_edited_tables(model)
        """
        # API: GetTableForEditingArray(TableKey, GroupName,
        #      TableVersion, FieldKeysIncluded[], NumberRecords, TableData[])
        # Returns: [TableVersion, FieldKeysIncluded[], NumberRecords, TableData[], ret]
        def valid(version, keys, count, cells):
            return (integer(version) and isinstance(keys, (list, tuple)) and bool(keys)
                    and valid_names(len(keys), keys) and integer(count) and count >= 0
                    and valid_columns(count * len(keys), cells) and all(map(optional_text, cells or ())))

        version, keys, count, data = required_fields(
            "DatabaseTables.GetTableForEditingArray", table_key,
            lambda: model.DatabaseTables.GetTableForEditingArray(table_key, group_name, 0, [], 0, []),
            4, validate=valid,
        )
        return TableData(table_key, version, list(keys), count, list(data or ()))

    
    # ==================== Edit tables ====================
    
    @staticmethod
    def set_table_for_editing(
        model,
        table_data: TableData
    ) -> int:
        """
        Set editable table data (recommended).
        
        Args:
            model: SapModel object
            table_data: `TableData` object
        
        Returns:
            `0` on success, nonzero on failure
        
        Example:
            data = DatabaseTables.get_table_for_editing(model, "Joint Coordinates")
            data.set_value(0, "XorR", "100")
            ret = DatabaseTables.set_table_for_editing(model, data)
            if ret == 0:
                DatabaseTables.apply_edited_tables(model)
        """
        # API: SetTableForEditingArray(TableKey, TableVersion, 
        #      FieldKeysIncluded[], NumberRecords, TableData[])
        table_data.validate()
        invalidate_table_metadata(model)
        result = model.DatabaseTables.SetTableForEditingArray(
            table_data.table_key,
            table_data.table_version,
            table_data.field_keys,
            table_data.num_records,
            table_data.data
        )
        
        return com_ret(result)
    
    @staticmethod
    def set_table_for_editing_array(
        model,
        table_key: str,
        table_version: int,
        field_keys: List[str],
        num_records: int,
        data: List[str]
    ) -> int:
        """
        Set editable table data (raw-argument form).
        
        Args:
            model: SapModel object
            table_key: table key
            table_version: table version
            field_keys: field key list
            num_records: record count
            data: data list
        
        Returns:
            `0` on success
        """
        TableData(table_key, table_version, field_keys, num_records, data).validate()
        invalidate_table_metadata(model)
        result = model.DatabaseTables.SetTableForEditingArray(
            table_key,
            table_version,
            field_keys,
            num_records,
            data
        )
        
        return com_ret(result)
    
    @staticmethod
    def apply_edited_tables(
        model,
        fill_import_log: bool = True
    ) -> ApplyResult:
        """
        Apply edited tables
        
        Apply all pending changes set by `set_table_for_editing` to the model.
        
        Args:
            model: SapModel object
            fill_import_log: Whether to populate the import log
        
        Returns:
            `ApplyResult` object
        
        Example:
            DatabaseTables.set_table_for_editing(model, data)
            result = DatabaseTables.apply_edited_tables(model)
            if not result.success:
                print(f"Error: {result.num_fatal_errors} fatal errors")
                print(result.import_log)
        """
        # API: ApplyEditedTables(FillImportLog, NumFatalErrors, NumErrorMsgs, 
        #      NumWarnMsgs, NumInfoMsgs, ImportLog)
        invalidate_table_metadata(model)
        invalidate_creation_names(model)
        result = model.DatabaseTables.ApplyEditedTables(
            fill_import_log, 0, 0, 0, 0, ""
        )
        
        from numbers import Integral
        from PySap2000.exceptions import ResultError

        context = "DatabaseTables.ApplyEditedTables"
        if not isinstance(result, (tuple, list)) or len(result) != 6:
            raise ResultError("Malformed table import response", details={"context": context})
        counts = result[:4]
        if any(isinstance(value, bool) or not isinstance(value, Integral) or value < 0 for value in counts):
            raise ResultError("Invalid table import counts", details={"context": context})
        if not isinstance(result[4], str):
            raise ResultError("Invalid table import log", details={"context": context})
        code = com_ret(result, context=context)
        return ApplyResult(
            success=code == 0 and counts[0] == 0 and counts[1] == 0,
            num_fatal_errors=int(counts[0]),
            num_error_msgs=int(counts[1]),
            num_warn_msgs=int(counts[2]),
            num_info_msgs=int(counts[3]),
            import_log=result[4],
            return_code=code,
        )
    
    @staticmethod
    def cancel_table_editing(model) -> int:
        """
        Cancel table editing
        
        Cancel all unapplied table edits.
        
        Args:
            model: SapModel object
        
        Returns:
            `0` on success
        """
        invalidate_table_metadata(model)
        result = com_ret(model.DatabaseTables.CancelTableEditing(), context="DatabaseTables.CancelTableEditing")
        return com_ret(result)
    
    # ==================== Display options ====================
    
    @staticmethod
    def set_load_patterns_selected(
        model,
        load_patterns: List[str],
        selected: bool = True
    ) -> int:
        """
        Set displayed load patterns
        
        Args:
            model: SapModel object
            load_patterns: load-pattern name list
            selected: `True` selects, `False` deselects
        
        Returns:
            `0` on success
        """
        if not selected:
            return -1
        invalidate_table_metadata(model)
        result = model.DatabaseTables.SetLoadPatternsSelectedForDisplay(normalize_names(load_patterns))
        return com_ret(result)
    
    @staticmethod
    def set_load_cases_selected(
        model,
        load_cases: List[str],
        selected: bool = True
    ) -> int:
        """
        Set displayed load cases
        
        Args:
            model: SapModel object
            load_cases: load-case name list
            selected: `True` selects, `False` deselects
        
        Returns:
            `0` on success
        """
        if not selected:
            return -1
        invalidate_table_metadata(model)
        result = model.DatabaseTables.SetLoadCasesSelectedForDisplay(normalize_names(load_cases))
        return com_ret(result)
    
    @staticmethod
    def set_load_combinations_selected(
        model,
        load_combos: List[str],
        selected: bool = True
    ) -> int:
        """
        Set displayed load combinations
        
        Args:
            model: SapModel object
            load_combos: load-combination name list
            selected: `True` selects, `False` deselects
        
        Returns:
            `0` on success
        """
        if not selected:
            return -1
        invalidate_table_metadata(model)
        result = model.DatabaseTables.SetLoadCombinationsSelectedForDisplay(normalize_names(load_combos))
        return com_ret(result)
    
    # ==================== Export ====================
    
    @staticmethod
    def show_tables_in_excel(model, table_keys: List[str], field_keys_list: List[List[str]] = None, group_name: str = "", *, window_handle: int = 0) -> int:
        """Show complete tables using SAP2000's native Excel export."""
        if field_keys_list and any(field_keys_list) or group_name:
            raise ValueError("Native Excel export does not support field or group filters; use get_table_for_display")
        return com_ret(model.DatabaseTables.ShowTablesInExcel(list(table_keys), window_handle), context="ShowTablesInExcel")
    
    # ==================== Convenience helpers ====================
    
    @staticmethod
    def read_table(
        model,
        table_key: str,
        as_dataframe: bool = False
    ):
        """
        Read table data (convenience helper)
        
        Args:
            model: SapModel object
            table_key: table key
            as_dataframe: Whether to return a pandas DataFrame
        
        Returns:
            `TableData` object or pandas DataFrame
        
        Example:
            # Returns TableData
            data = DatabaseTables.read_table(model, "Joint Coordinates")
            
            # Returns DataFrame
            df = DatabaseTables.read_table(model, "Joint Coordinates", as_dataframe=True)
        """
        data = DatabaseTables.get_table_for_display(model, table_key)
        if data and as_dataframe:
            return data.to_dataframe()
        return data
    
    @staticmethod
    def edit_table(
        model,
        table_key: str,
        modifications: Dict[int, Dict[str, str]]
    ) -> ApplyResult:
        """
        Edit table data (convenience helper)
        
        Args:
            model: SapModel object
            table_key: table key
            modifications: Modification mapping `{row_index: {field_name: new_value}}`
        
        Returns:
            `ApplyResult` object
        
        Example:
            # Modify the X coordinate in row 0 and Y coordinate in row 1
            result = DatabaseTables.edit_table(model, "Joint Coordinates", {
                0: {"XorR": "100"},
                1: {"Y": "200"}
            })
        """
        data = DatabaseTables.get_table_for_editing(model, table_key)
        if not data:
            return ApplyResult(success=False, import_log="Failed to retrieve table data")
        
        for row_idx, field_values in modifications.items():
            for field_name, value in field_values.items():
                data.set_value(row_idx, field_name, value)
        
        ret = DatabaseTables.set_table_for_editing(model, data)
        if ret != 0:
            return ApplyResult(success=False, import_log="Failed to set table data")
        
        return DatabaseTables.apply_edited_tables(model)
    
    @staticmethod
    def import_from_dataframe(
        model,
        table_key: str,
        df
    ) -> ApplyResult:
        """
        Import from pandas DataFrame
        
        Args:
            model: SapModel object
            table_key: table key
            df: pandas DataFrame
        
        Returns:
            `ApplyResult` object
        
        Example:
            import pandas as pd
            df = pd.DataFrame({
                'Joint': ['1', '2'],
                'XorR': ['0', '100'],
                'Y': ['0', '0'],
                'Z': ['0', '0']
            })
            result = DatabaseTables.import_from_dataframe(model, "Joint Coordinates", df)
        """
        data = DatabaseTables.get_table_for_editing(model, table_key)
        if not data:
            return ApplyResult(success=False, import_log="Failed to retrieve table data")
        
        data.from_dataframe(df)
        
        ret = DatabaseTables.set_table_for_editing(model, data)
        if ret != 0:
            return ApplyResult(success=False, import_log="Failed to set table data")
        
        return DatabaseTables.apply_edited_tables(model)

    # ==================== CSV helpers ====================
    
    @staticmethod
    def get_table_for_display_csv_file(
        model,
        table_key: str,
        file_path: str,
        field_keys: List[str] = None,
        group_name: str = ""
    ) -> int:
        """
        Get display table data and save it as a CSV file
        
        Args:
            model: SapModel object
            table_key: table key
            file_path: CSV file path
            field_keys: Field keys to retrieve. `None` means all fields.
            group_name: Group name. Empty string means all objects.
        
        Returns:
            `0` on success
        """
        if field_keys is None:
            field_keys = []
        
        result = model.DatabaseTables.GetTableForDisplayCSVFile(
            table_key,
            field_keys,
            group_name,
            file_path
        )
        
        return com_ret(result)
    
    @staticmethod
    def get_table_for_display_csv_string(
        model,
        table_key: str,
        field_keys: List[str] = None,
        group_name: str = ""
    ) -> Tuple[str, int]:
        """
        Get display table data as a CSV string
        
        Args:
            model: SapModel object
            table_key: table key
            field_keys: Field keys to retrieve. `None` means all fields.
            group_name: Group name. Empty string means all objects.
        
        Returns:
            (csv_string, ret) tuple
        """
        with DatabaseTables.read_scope(model):
            _capture_table_read_selection(model)
            _, _, csv = required_values(
                "DatabaseTables.GetTableForDisplayCSVString", table_key,
                lambda: model.DatabaseTables.GetTableForDisplayCSVString(table_key, field_keys or [], group_name, 0, ""),
                lambda keys: keys is None or isinstance(keys, (list, tuple)) and all(map(text, keys)), integer, text,
            )
            return csv, 0
    
    @staticmethod
    def get_table_for_editing_csv_file(
        model,
        table_key: str,
        file_path: str,
        field_keys: List[str] = None
    ) -> int:
        """
        Get editable table data and save it as a CSV file
        
        Args:
            model: SapModel object
            table_key: table key
            file_path: CSV file path
            field_keys: Field keys to retrieve. `None` means all fields.
        
        Returns:
            `0` on success
        """
        if field_keys is None:
            field_keys = []
        
        result = model.DatabaseTables.GetTableForEditingCSVFile(
            table_key,
            field_keys,
            file_path
        )
        
        return com_ret(result)
    
    @staticmethod
    def get_table_for_editing_csv_string(
        model,
        table_key: str,
        group_name: str = ""
    ) -> Tuple[str, int]:
        """
        Get editable table data as a CSV string
        
        Args:
            model: SapModel object
            table_key: table key
            group_name: Group filter; the native editing API has no field projection.
        
        Returns:
            (csv_string, ret) tuple
        """
        _, csv = required_values(
            "DatabaseTables.GetTableForEditingCSVString", table_key,
            lambda: model.DatabaseTables.GetTableForEditingCSVString(table_key, group_name, 0, ""), integer, text,
        )
        return csv, 0
    
    @staticmethod
    def set_table_for_editing_csv_file(
        model,
        table_key: str,
        file_path: str
    ) -> int:
        """
        Set editable table data from a CSV file
        
        Args:
            model: SapModel object
            table_key: table key
            file_path: CSV file path
        
        Returns:
            `0` on success
        """
        invalidate_table_metadata(model)
        result = model.DatabaseTables.SetTableForEditingCSVFile(
            table_key,
            file_path
        )
        
        return com_ret(result)
    
    @staticmethod
    def set_table_for_editing_csv_string(
        model,
        table_key: str,
        csv_string: str
    ) -> int:
        """
        Set editable table data from a CSV string
        
        Args:
            model: SapModel object
            table_key: table key
            csv_string: CSV formatted string
        
        Returns:
            `0` on success
        """
        invalidate_table_metadata(model)
        result = model.DatabaseTables.SetTableForEditingCSVString(
            table_key,
            csv_string
        )
        
        return com_ret(result)
    
    # ==================== Get display options ====================
    
    @staticmethod
    def get_load_patterns_selected(model) -> Tuple[List[str], int]:
        """
        Get currently selected load patterns.
        
        Args:
            model: SapModel object
        
        Returns:
            (load_patterns, ret) tuple
        """
        return _display_names(model, "GetLoadPatternsSelectedForDisplay"), 0
    
    @staticmethod
    def get_load_cases_selected(model) -> Tuple[List[str], int]:
        """
        Get currently selected load cases.
        
        Args:
            model: SapModel object
        
        Returns:
            (load_cases, ret) tuple
        """
        return _display_names(model, "GetLoadCasesSelectedForDisplay"), 0
    
    @staticmethod
    def get_load_combinations_selected(model) -> Tuple[List[str], int]:
        """
        Get currently selected load combinations.
        
        Args:
            model: SapModel object
        
        Returns:
            (load_combos, ret) tuple
        """
        return _display_names(model, "GetLoadCombinationsSelectedForDisplay"), 0
    
    # ==================== Named sets ====================
    
    @staticmethod
    def get_section_cuts_selected(model) -> Tuple[List[str], int]:
        """
        Get currently selected section cuts.
        
        Args:
            model: SapModel object
        
        Returns:
            (section_cuts, ret) tuple
        """
        return _display_names(model, "GetSectionCutsSelectedForDisplay"), 0
    
    @staticmethod
    def _update_named_selection(model, getter_name, setter_name, names, selected):
        api = model.DatabaseTables
        existing = _display_names(model, getter_name)
        requested = normalize_names(names)
        updated = list(dict.fromkeys(existing + requested)) if selected else [name for name in existing if name not in requested]
        invalidate_table_metadata(model)
        return com_ret(getattr(api, setter_name)(updated), context=setter_name)

    @staticmethod
    def set_section_cuts_selected(model, section_cuts: List[str], selected: bool = True) -> int:
        """Add or remove names while preserving the other display selections."""
        return DatabaseTables._update_named_selection(model, "GetSectionCutsSelectedForDisplay", "SetSectionCutsSelectedForDisplay", section_cuts, selected)
    
    @staticmethod
    def get_generalized_displacements_selected(model) -> Tuple[List[str], int]:
        """
        Get currently selected generalized displacements.
        
        Args:
            model: SapModel object
        
        Returns:
            (generalized_displacements, ret) tuple
        """
        return _display_names(model, "GetGeneralizedDisplacementsSelectedForDisplay"), 0
    
    @staticmethod
    def set_generalized_displacements_selected(model, generalized_displacements: List[str], selected: bool = True) -> int:
        """Add or remove names while preserving the other display selections."""
        return DatabaseTables._update_named_selection(model, "GetGeneralizedDisplacementsSelectedForDisplay", "SetGeneralizedDisplacementsSelectedForDisplay", generalized_displacements, selected)

    
    @staticmethod
    def get_pushover_named_sets_selected(model) -> Tuple[List[str], int]:
        """
        Get currently selected pushover named sets.
        
        Args:
            model: SapModel object
        
        Returns:
            (named_sets, ret) tuple
        """
        return _display_names(model, "GetPushoverNamedSetsSelectedForDisplay"), 0
    
    @staticmethod
    def set_pushover_named_sets_selected(model, named_sets: List[str], selected: bool = True) -> int:
        """Add or remove names while preserving the other display selections."""
        return DatabaseTables._update_named_selection(model, "GetPushoverNamedSetsSelectedForDisplay", "SetPushoverNamedSetsSelectedForDisplay", named_sets, selected)
    
    @staticmethod
    def get_joint_response_spectra_named_sets_selected(model) -> Tuple[List[str], int]:
        """
        Get currently selected joint-response-spectrum named sets.
        
        Args:
            model: SapModel object
        
        Returns:
            (named_sets, ret) tuple
        """
        return _display_names(model, "GetJointResponseSpectraNamedSetsSelectedForDisplay"), 0
    
    @staticmethod
    def set_joint_response_spectra_named_sets_selected(model, named_sets: List[str], selected: bool = True) -> int:
        """Add or remove names while preserving the other display selections."""
        return DatabaseTables._update_named_selection(model, "GetJointResponseSpectraNamedSetsSelectedForDisplay", "SetJointResponseSpectraNamedSetsSelectedForDisplay", named_sets, selected)
    
    @staticmethod
    def get_plot_function_traces_named_sets_selected(model) -> Tuple[List[str], int]:
        """
        Get currently selected plot-function-trace named sets.
        
        Args:
            model: SapModel object
        
        Returns:
            (named_sets, ret) tuple
        """
        return _display_names(model, "GetPlotFunctionTracesNamedSetsSelectedForDisplay"), 0
    
    @staticmethod
    def set_plot_function_traces_named_sets_selected(model, named_sets: List[str], selected: bool = True) -> int:
        """Add or remove names while preserving the other display selections."""
        return DatabaseTables._update_named_selection(model, "GetPlotFunctionTracesNamedSetsSelectedForDisplay", "SetPlotFunctionTracesNamedSetsSelectedForDisplay", named_sets, selected)
    
    @staticmethod
    def get_element_virtual_work_named_sets_selected(model) -> Tuple[List[str], int]:
        """
        Get currently selected element-virtual-work named sets.
        
        Args:
            model: SapModel object
        
        Returns:
            (named_sets, ret) tuple
        """
        return _display_names(model, "GetElementVirtualWorkNamedSetsSelectedForDisplay"), 0
    
    @staticmethod
    def set_element_virtual_work_named_sets_selected(model, named_sets: List[str], selected: bool = True) -> int:
        """Add or remove names while preserving the other display selections."""
        return DatabaseTables._update_named_selection(model, "GetElementVirtualWorkNamedSetsSelectedForDisplay", "SetElementVirtualWorkNamedSetsSelectedForDisplay", named_sets, selected)
    
    # ==================== Output options ====================
    
    @staticmethod
    def get_table_output_options(model) -> Tuple[Dict[str, Any], int]:
        """Read all 18 native result display options in their native order."""
        keys = ('base_reaction_gx', 'base_reaction_gy', 'base_reaction_gz', 'all_modes', 'start_mode', 'end_mode', 'all_buckling_modes', 'start_buckling_mode', 'end_buckling_mode', 'modal_history', 'direct_history', 'nonlinear_static', 'multistep_static', 'steady_state', 'steady_state_option', 'power_spectral_density', 'combo', 'bridge_design')
        values = required_values(
            "DatabaseTables.GetTableOutputOptionsForDisplay", "display options",
            lambda: model.DatabaseTables.GetTableOutputOptionsForDisplay(),
            valid_numbers, valid_numbers, valid_numbers, boolean, integer, integer, boolean, *([integer] * 11),
        )
        return dict(zip(keys, values)), 0
    
    @staticmethod
    def set_table_output_options(model, *, base_reaction_gx=0.0, base_reaction_gy=0.0, base_reaction_gz=0.0, all_modes=True, start_mode=1, end_mode=1, all_buckling_modes=True, start_buckling_mode=1, end_buckling_mode=1, modal_history=1, direct_history=1, nonlinear_static=1, multistep_static=1, steady_state=1, steady_state_option=1, power_spectral_density=1, combo=1, bridge_design=1) -> int:
        """Set native output options; values use SAP2000's result option enums."""
        invalidate_table_metadata(model)
        return com_ret(model.DatabaseTables.SetTableOutputOptionsForDisplay(base_reaction_gx, base_reaction_gy, base_reaction_gz, all_modes, start_mode, end_mode, all_buckling_modes, start_buckling_mode, end_buckling_mode, modal_history, direct_history, nonlinear_static, multistep_static, steady_state, steady_state_option, power_spectral_density, combo, bridge_design), context="SetTableOutputOptionsForDisplay")
    
    # ==================== Utility helpers ====================
    
    @staticmethod
    def get_obsolete_table_keys(model) -> Tuple[Dict[str, str], int]:
        """
        Get obsolete table-key mapping.
        
        Returns a mapping from obsolete keys to native notes.
        
        Args:
            model: SapModel object
        
        Returns:
            (mapping_dict, ret) tuple
            mapping_dict: `{old_key: new_key}`
        """
        # API: GetObsoleteTableKeyList(NumberItems, OldKey[], NewKey[])
        _, keys, notes = required_fields(
            "DatabaseTables.GetObsoleteTableKeyList", "tables",
            lambda: model.DatabaseTables.GetObsoleteTableKeyList(0, [], []), 3,
            validate=lambda n, k, v: (valid_columns(n, k, v) and len(set(k or ())) == n
                                     and all(map(valid_name, k or ())) and all(map(text, v or ()))),
        )
        return dict(zip(keys or (), notes or ())), 0
    
    @staticmethod
    def find_tables(model, keyword: str, include_empty: bool = False) -> List[TableInfo]:
        """
        Find tables (Convenience helpers)
        
        Search table names by keyword.
        
        Args:
            model: SapModel object
            keyword: search keyword (case-insensitive)
            include_empty: whether to include empty tables
        
        Returns:
            List of matching `TableInfo` objects
        
        Example:
            # Search all tables containing "Frame"
            tables = DatabaseTables.find_tables(model, "Frame")
            for t in tables:
                print(t.table_key)
        """
        if include_empty:
            all_tables = DatabaseTables.get_all_tables(model)
        else:
            all_tables = DatabaseTables.get_available_tables(model)
        
        keyword_lower = keyword.lower()
        return [t for t in all_tables 
                if keyword_lower in t.table_key.lower() or keyword_lower in t.table_name.lower()]
    
    @staticmethod
    def export_to_csv(
        model,
        table_key: str,
        file_path: str,
        for_editing: bool = False
    ) -> int:
        """
        Export table to CSV file (convenience helper)
        
        Args:
            model: SapModel object
            table_key: table key
            file_path: CSV file path
            for_editing: `True` exports editing format, `False` exports display format
        
        Returns:
            `0` on success
        
        Example:
            DatabaseTables.export_to_csv(model, "Joint Coordinates", "joints.csv")
        """
        if for_editing:
            return DatabaseTables.get_table_for_editing_csv_file(model, table_key, file_path)
        else:
            return DatabaseTables.get_table_for_display_csv_file(model, table_key, file_path)
    
    @staticmethod
    def import_from_csv(
        model,
        table_key: str,
        file_path: str,
        apply_immediately: bool = True
    ) -> ApplyResult:
        """
        Import table data from a CSV file (convenience helper)
        
        Args:
            model: SapModel object
            table_key: table key
            file_path: CSV file path
            apply_immediately: whether to apply changes immediately
        
        Returns:
            `ApplyResult` object
        
        Example:
            result = DatabaseTables.import_from_csv(model, "Joint Coordinates", "joints.csv")
            if not result.success:
                print(result.import_log)
        """
        ret = DatabaseTables.set_table_for_editing_csv_file(model, table_key, file_path)
        if ret != 0:
            return ApplyResult(success=False, import_log="Failed to set CSV file")
        
        if apply_immediately:
            return DatabaseTables.apply_edited_tables(model)
        else:
            return ApplyResult(success=True, import_log="Data loaded. Call `apply_edited_tables` to apply changes.")
