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

from PySap2000._mutation import invalidate_table_metadata, invalidate_creation_names

from PySap2000.com_helper import com_data, com_ret

from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from threading import RLock
from typing import List, Optional, Tuple, Dict, Any, Union, Sequence, Iterator
from weakref import WeakSet
from .data_classes import TableImportType, TableExportFormat, TableInfo, TableField, TableData, ApplyResult


def _clean_selected_names(values: Any) -> List[str]:
    """Normalize SAP display-selection name lists."""
    result: List[str] = []
    for value in values or []:
        text = str(value or "").strip()
        if not text or text == "None":
            continue
        result.append(text)
    return result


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
    data = [str(value or "") for value in list(payload[data_index]) or []]
    return table_version, field_keys, num_records, data


def _normalize_table_key_text(value: str) -> str:
    return " ".join(str(value or "").strip().lower().split())


@dataclass(eq=False)
class _TableReadScope:
    # Shared lifetime/generation only; metadata stays in the caller's ContextVar.
    model: Any
    generation: int = 0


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
        Failed resolutions are never cached.
        """
        if _get_table_read_cache(model) is not None:
            yield
            return

        scope = _TableReadScope(model)
        with _table_read_scope_lock:
            _active_table_read_scopes.add(scope)
        _table_read_caches.set((*_table_read_caches.get(), _TableReadCache(scope)))
        try:
            yield
        finally:
            # Expire inherited copies too, without retaining the model there.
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

        result = model.DatabaseTables.GetAvailableTables(0, [], [], [])
        
        ret = com_ret(result)
        if ret != 0:
            return []
        
        num_tables = com_data(result, index=0, default=0)
        table_keys = list(com_data(result, index=1, default=[]) or [])
        table_names = list(com_data(result, index=2, default=[]) or [])
        import_types = list(com_data(result, index=3, default=[]) or [])
        
        tables = []
        for i in range(num_tables):
            tables.append(TableInfo(
                table_key=table_keys[i] if i < len(table_keys) else "",
                table_name=table_names[i] if i < len(table_names) else "",
                import_type=import_types[i] if i < len(import_types) else 0,
                is_empty=False
            ))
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
    def resolve_table_key(model, table_key: str) -> str:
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
        except Exception as exc:
            from PySap2000.com_helper import propagate_com_error
            propagate_com_error(exc, context="DatabaseTables.resolve_table_key")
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
    def get_all_tables(model) -> List[TableInfo]:
        """
        Get all tables (including empty tables)
        
        Args:
            model: SapModel object
        
        Returns:
            list of `TableInfo` objects
        """
        # API: GetAllTables(NumberTables, TableKey[], TableName[], ImportType[])
        result = model.DatabaseTables.GetAllTables(0, [], [], [])
        
        ret = com_ret(result)
        if ret != 0:
            return []
        
        num_tables = com_data(result, index=0, default=0)
        table_keys = list(com_data(result, index=1, default=[]) or [])
        table_names = list(com_data(result, index=2, default=[]) or [])
        import_types = list(com_data(result, index=3, default=[]) or [])
        
        tables = []
        for i in range(num_tables):
            tables.append(TableInfo(
                table_key=table_keys[i] if i < len(table_keys) else "",
                table_name=table_names[i] if i < len(table_names) else "",
                import_type=import_types[i] if i < len(import_types) else 0,
                is_empty=True  # `GetAllTables` does not return `IsEmpty`
            ))
        return tables
    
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
        result = model.DatabaseTables.GetAllFieldsInTable(
            table_key, table_version, 0, [], [], [], [], []
        )
        
        ret = com_ret(result)
        if ret != 0:
            return []
        
        num_fields = com_data(result, index=1, default=0)
        field_keys = list(com_data(result, index=2, default=[]) or [])
        field_names = list(com_data(result, index=3, default=[]) or [])
        descriptions = list(com_data(result, index=4, default=[]) or [])
        units = list(com_data(result, index=5, default=[]) or [])
        is_importable = list(com_data(result, index=6, default=[]) or [])
        
        fields = []
        for i in range(num_fields):
            fields.append(TableField(
                field_key=field_keys[i] if i < len(field_keys) else "",
                field_name=field_names[i] if i < len(field_names) else "",
                description=descriptions[i] if i < len(descriptions) else "",
                units=units[i] if i < len(units) else "",
                is_importable=is_importable[i] if i < len(is_importable) else True
            ))
        return fields
    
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
    def get_table_for_display(
        model,
        table_key: str,
        field_keys: List[str] = None,
        group_name: str = ""
    ) -> Optional[TableData]:
        """
        Get display table data (array format).
        
        Args:
            model: SapModel object
            table_key: table key
            field_keys: Field keys to retrieve. `None` or `[""]` means all fields.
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
        resolved_table_key = DatabaseTables.resolve_table_key(model, table_key)
        if not resolved_table_key:
            return None
        normalized_field_keys = _normalize_field_key_request(field_keys)

        call_variants = (
            normalized_field_keys,
            [""] if normalized_field_keys != [""] else [],
        )

        final_result = None
        for requested_fields in call_variants:
            result = model.DatabaseTables.GetTableForDisplayArray(
                resolved_table_key,
                requested_fields,
                group_name,
                0,      # TableVersion (output)
                [],     # FieldKeysIncluded (output)
                0,      # NumberRecords (output)
                []      # TableData (output)
            )
            final_result = result
            if _raw_com_ret(result) == 0:
                break

        ret = com_ret(final_result, context="tables.py:get_table_for_display()")
        if ret != 0 or final_result is None:
            return None

        table_version, included_field_keys, num_records, data = _extract_table_array_payload(final_result)
        return TableData(
            table_key=resolved_table_key,
            table_version=table_version,
            field_keys=included_field_keys,
            num_records=num_records,
            data=data,
        )
    
    @staticmethod
    def get_table_for_editing(
        model,
        table_key: str,
        group_name: str = ""
    ) -> Optional[TableData]:
        """
        Get editable table data (array format).
        
        Similar to `get_table_for_display`, but returns editable data.
        
        Args:
            model: SapModel object
            table_key: table key
            group_name: group name (this parameter is currently inactive)
        
        Returns:
            `TableData` object, or `None` on failure
        
        Example:
            data = DatabaseTables.get_table_for_editing(model, "Joint Coordinates")
            data.set_value(0, "XorR", "100")
            DatabaseTables.set_table_for_editing(model, data)
            DatabaseTables.apply_edited_tables(model)
        """
        # API: GetTableForEditingArray(TableKey, GroupName,
        #      TableVersion, FieldKeysIncluded[], NumberRecords, TableData[])
        # Returns: [TableVersion, FieldKeysIncluded[], NumberRecords, TableData[], ret]
        result = model.DatabaseTables.GetTableForEditingArray(
            table_key,
            group_name,
            0,      # TableVersion (output)
            [],     # FieldKeysIncluded (output)
            0,      # NumberRecords (output)
            []      # TableData (output)
        )
        
        ret = com_ret(result)
        if ret != 0:
            return None
        
        return TableData(
            table_key=table_key,
            table_version=com_data(result, index=0, default=0),
            field_keys=list(com_data(result, index=1, default=[]) or []),
            num_records=com_data(result, index=2, default=0),
            data=list(com_data(result, index=3, default=[]) or [])
        )

    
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
        result = model.DatabaseTables.SetLoadPatternsSelectedForDisplay(load_patterns or [])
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
        result = model.DatabaseTables.SetLoadCasesSelectedForDisplay(load_cases or [])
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
        result = model.DatabaseTables.SetLoadCombinationsSelectedForDisplay(load_combos or [])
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
        if field_keys is None:
            field_keys = []
        
        result = model.DatabaseTables.GetTableForDisplayCSVString(
            table_key,
            field_keys,
            group_name,
            0,    # TableVersion (output)
            ""  # CSVString (output)
        )
        
        return com_data(result, index=-2, default=""), com_ret(result)
    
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
        field_keys: List[str] = None
    ) -> Tuple[str, int]:
        """
        Get editable table data as a CSV string
        
        Args:
            model: SapModel object
            table_key: table key
            field_keys: Field keys to retrieve. `None` means all fields.
        
        Returns:
            (csv_string, ret) tuple
        """
        if field_keys is None:
            field_keys = []
        
        result = model.DatabaseTables.GetTableForEditingCSVString(
            table_key,
            field_keys,
            ""  # CSVString (output)
        )
        
        return com_data(result, index=-2, default=""), com_ret(result)
    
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
        result = model.DatabaseTables.GetLoadPatternsSelectedForDisplay(0, [])

        ret = com_ret(result)
        if ret == 0:
            return _clean_selected_names(com_data(result, index=1, default=[])), ret
        return [], -1
    
    @staticmethod
    def get_load_cases_selected(model) -> Tuple[List[str], int]:
        """
        Get currently selected load cases.
        
        Args:
            model: SapModel object
        
        Returns:
            (load_cases, ret) tuple
        """
        result = model.DatabaseTables.GetLoadCasesSelectedForDisplay(0, [])

        ret = com_ret(result)
        if ret == 0:
            return _clean_selected_names(com_data(result, index=1, default=[])), ret
        return [], -1
    
    @staticmethod
    def get_load_combinations_selected(model) -> Tuple[List[str], int]:
        """
        Get currently selected load combinations.
        
        Args:
            model: SapModel object
        
        Returns:
            (load_combos, ret) tuple
        """
        result = model.DatabaseTables.GetLoadCombinationsSelectedForDisplay(0, [])

        ret = com_ret(result)
        if ret == 0:
            return _clean_selected_names(com_data(result, index=1, default=[])), ret
        return [], -1
    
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
        result = model.DatabaseTables.GetSectionCutsSelectedForDisplay(0, [])
        
        ret = com_ret(result)
        if ret == 0:
            return list(com_data(result, index=1, default=[]) or []), ret
        return [], -1
    
    @staticmethod
    def _update_named_selection(model, getter_name, setter_name, names, selected):
        api = model.DatabaseTables
        current = getattr(api, getter_name)(0, [])
        code = com_ret(current, context=getter_name)
        if code:
            return code
        existing = list(com_data(current, 1, []) or [])[:com_data(current, 0, 0)]
        requested = list(dict.fromkeys(str(name) for name in names))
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
        result = model.DatabaseTables.GetGeneralizedDisplacementsSelectedForDisplay(0, [])
        
        ret = com_ret(result)
        if ret == 0:
            return list(com_data(result, index=1, default=[]) or []), ret
        return [], -1
    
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
        result = model.DatabaseTables.GetPushoverNamedSetsSelectedForDisplay(0, [])
        
        ret = com_ret(result)
        if ret == 0:
            return list(com_data(result, index=1, default=[]) or []), ret
        return [], -1
    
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
        result = model.DatabaseTables.GetJointResponseSpectraNamedSetsSelectedForDisplay(0, [])
        
        ret = com_ret(result)
        if ret == 0:
            return list(com_data(result, index=1, default=[]) or []), ret
        return [], -1
    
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
        result = model.DatabaseTables.GetPlotFunctionTracesNamedSetsSelectedForDisplay(0, [])
        
        ret = com_ret(result)
        if ret == 0:
            return list(com_data(result, index=1, default=[]) or []), ret
        return [], -1
    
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
        result = model.DatabaseTables.GetElementVirtualWorkNamedSetsSelectedForDisplay(0, [])
        
        ret = com_ret(result)
        if ret == 0:
            return list(com_data(result, index=1, default=[]) or []), ret
        return [], -1
    
    @staticmethod
    def set_element_virtual_work_named_sets_selected(model, named_sets: List[str], selected: bool = True) -> int:
        """Add or remove names while preserving the other display selections."""
        return DatabaseTables._update_named_selection(model, "GetElementVirtualWorkNamedSetsSelectedForDisplay", "SetElementVirtualWorkNamedSetsSelectedForDisplay", named_sets, selected)
    
    # ==================== Output options ====================
    
    @staticmethod
    def get_table_output_options(model) -> Tuple[Dict[str, Any], int]:
        """Read all 18 native result display options in their native order."""
        keys = ('base_reaction_gx', 'base_reaction_gy', 'base_reaction_gz', 'all_modes', 'start_mode', 'end_mode', 'all_buckling_modes', 'start_buckling_mode', 'end_buckling_mode', 'modal_history', 'direct_history', 'nonlinear_static', 'multistep_static', 'steady_state', 'steady_state_option', 'power_spectral_density', 'combo', 'bridge_design')
        result = model.DatabaseTables.GetTableOutputOptionsForDisplay()
        code = com_ret(result, context="GetTableOutputOptionsForDisplay")
        if code:
            return {}, code
        if len(result) != len(keys) + 1:
            raise ValueError("Incomplete table output options response")
        return dict(zip(keys, result[:-1])), 0
    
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
        
        Returns a mapping from obsolete keys to replacement keys.
        
        Args:
            model: SapModel object
        
        Returns:
            (mapping_dict, ret) tuple
            mapping_dict: `{old_key: new_key}`
        """
        # API: GetObsoleteTableKeyList(NumberItems, OldKey[], NewKey[])
        result = model.DatabaseTables.GetObsoleteTableKeyList(0, [], [])
        
        ret = com_ret(result)
        if ret != 0:
            return {}, -1
        
        num_items = com_data(result, index=0, default=0)
        old_keys = list(com_data(result, index=1, default=[]) or [])
        new_keys = list(com_data(result, index=2, default=[]) or [])
        
        mapping = {}
        for i in range(num_items):
            if i < len(old_keys) and i < len(new_keys):
                mapping[old_keys[i]] = new_keys[i]
        return mapping, ret
    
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
