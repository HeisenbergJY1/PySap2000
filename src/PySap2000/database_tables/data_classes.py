"""Plain data and enums for SAP2000 interactive database tables.

The historical imports from database_tables.tables remain available.
"""
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any, Dict, List, Optional, Sequence, Tuple, Union

class TableImportType(IntEnum):
    """Table import type"""
    NOT_IMPORTABLE = 0          # Not importable
    IMPORTABLE = 1              # Importable
    IMPORTABLE_NOT_INTERACTIVE = 2  # Importable but not interactive


class TableExportFormat(IntEnum):
    """Table export format"""
    ARRAY = 1       # Array format
    CSV_FILE = 2    # CSV file
    CSV_STRING = 3  # CSV string
    XML_STRING = 4  # XML string


@dataclass
class TableInfo:
    """
    Table info
    
    Attributes:
        table_key: table key
        table_name: Table display name
        import_type: Import type (`0` not importable, `1` importable, `2` importable but not interactive)
        is_empty: whether the table is empty
    """
    table_key: str
    table_name: str = ""
    import_type: int = 0
    is_empty: bool = True
    
    @property
    def is_importable(self) -> bool:
        """Whether importable."""
        return self.import_type in (1, 2)


@dataclass
class TableField:
    """
    Table field info
    
    Attributes:
        field_key: field key
        field_name: field display name
        description: field description
        units: unit string
        is_importable: Whether importable
    """
    field_key: str
    field_name: str = ""
    description: str = ""
    units: str = ""
    is_importable: bool = True


@dataclass
class TableData:
    """
    Table data
    
    Attributes:
        table_key: table key
        table_version: table version
        field_keys: field key list
        num_records: record count
        data: Data list (row-flattened 1D list)
    """
    table_key: str = ""
    table_version: int = 0
    field_keys: List[str] = field(default_factory=list)
    num_records: int = 0
    data: List[str] = field(default_factory=list)
    
    def validate(self) -> None:
        """Validate writable table shape before any native call."""
        from PySap2000.utils.validation import validate_count, validate_object_name
        validate_object_name(self.table_key)
        validate_count(self.num_records, "num_records", allow_zero=True)
        if not self.field_keys or len(set(self.field_keys)) != len(self.field_keys):
            raise ValueError("Table fields must be nonempty and unique")
        for key in self.field_keys:
            validate_object_name(key)
        if len(self.data) != self.num_records * self.num_fields:
            raise ValueError("Table data length must equal num_records * num_fields")

    @property
    def num_fields(self) -> int:
        """Number of fields"""
        return len(self.field_keys)
    
    def get_row(self, row_index: int) -> List[str]:
        """
        Get data for a specific row
        
        Args:
            row_index: row index (0-based)
        
        Returns:
            Data list for that row
        """
        if row_index < 0 or row_index >= self.num_records:
            return []
        start = row_index * self.num_fields
        end = start + self.num_fields
        return self.data[start:end]
    
    def set_row(self, row_index: int, row_data: List[str]) -> bool:
        """
        Set data for a specific row
        
        Args:
            row_index: row index (0-based)
            row_data: Row data list
        
        Returns:
            whether setting succeeds
        """
        if row_index < 0 or row_index >= self.num_records:
            return False
        if len(row_data) != self.num_fields:
            return False
        start = row_index * self.num_fields
        for i, value in enumerate(row_data):
            self.data[start + i] = str(value)
        return True
    
    def add_row(self, row_data: List[str]) -> bool:
        """
        Add one row
        
        Args:
            row_data: Row data list
        
        Returns:
            whether adding succeeds
        """
        if len(row_data) != self.num_fields:
            return False
        self.data.extend([str(v) for v in row_data])
        self.num_records += 1
        return True
    
    def delete_row(self, row_index: int) -> bool:
        """
        Delete a specific row
        
        Args:
            row_index: row index (0-based)
        
        Returns:
            whether deletion succeeds
        """
        if row_index < 0 or row_index >= self.num_records:
            return False
        start = row_index * self.num_fields
        end = start + self.num_fields
        del self.data[start:end]
        self.num_records -= 1
        return True
    
    def get_value(self, row_index: int, field_name: str) -> Optional[str]:
        """
        Get a specific cell value
        
        Args:
            row_index: row index (0-based)
            field_name: field name
        
        Returns:
            Cell value, or `None` if not found
        """
        if field_name not in self.field_keys:
            return None
        col_index = self.field_keys.index(field_name)
        data_index = row_index * self.num_fields + col_index
        if 0 <= data_index < len(self.data):
            return self.data[data_index]
        return None
    
    def set_value(self, row_index: int, field_name: str, value: str) -> bool:
        """
        Set a specific cell value
        
        Args:
            row_index: row index (0-based)
            field_name: field name
            value: new value
        
        Returns:
            whether setting succeeds
        """
        if field_name not in self.field_keys:
            return False
        col_index = self.field_keys.index(field_name)
        data_index = row_index * self.num_fields + col_index
        if 0 <= data_index < len(self.data):
            self.data[data_index] = str(value)
            return True
        return False
    
    def get_column(self, field_name: str) -> List[str]:
        """
        Get all values in a specific column
        
        Args:
            field_name: field name
        
        Returns:
            value list for that column
        """
        if field_name not in self.field_keys:
            return []
        col_index = self.field_keys.index(field_name)
        return [self.data[i * self.num_fields + col_index] 
                for i in range(self.num_records)]
    
    def find_rows(self, field_name: str, value: str) -> List[int]:
        """
        Find row indices by field value match
        
        Args:
            field_name: field name
            value: value to match
        
        Returns:
            List of matching row indices
        """
        result = []
        for i in range(self.num_records):
            if self.get_value(i, field_name) == value:
                result.append(i)
        return result
    
    def iter_rows(self, columns: Optional[Sequence[str]] = None):
        """Yield row tuples, optionally projecting named columns in order.

        Only the current row is allocated. Do not mutate table shape while
        consuming an iterator. Unknown and duplicate columns are rejected.
        """
        keys = tuple(self.field_keys if columns is None else columns)
        if len(set(keys)) != len(keys):
            raise ValueError("Requested columns must be unique")
        index = {key: i for i, key in enumerate(self.field_keys)}
        indices = tuple(index[key] for key in keys)
        width = self.num_fields
        for row in range(self.num_records):
            start = row * width
            yield tuple(self.data[start + column] for column in indices)

    def iter_dicts(self, columns: Optional[Sequence[str]] = None):
        """Yield one independent row dictionary at a time, with optional columns."""
        keys = tuple(self.field_keys if columns is None else columns)
        for values in self.iter_rows(keys):
            yield dict(zip(keys, values))

    def to_dict_list(self) -> List[Dict[str, str]]:
        """Materialize all rows; use ``iter_dicts`` for streaming consumers."""
        return list(self.iter_dicts())

    def from_dict_list(self, dict_list: List[Dict[str, str]]) -> None:
        """
        Import data from list of dicts
        
        Args:
            dict_list: list of dictionaries
        """
        self.data = []
        self.num_records = 0
        for row_dict in dict_list:
            row_data = [row_dict.get(key, "") for key in self.field_keys]
            self.add_row(row_data)
    
    def to_dataframe(self):
        """
        Convert to pandas DataFrame
        
        Returns:
            pandas.DataFrame object
        
        Raises:
            ImportError: if pandas is not installed
        """
        try:
            import pandas as pd
            return pd.DataFrame.from_records(self.iter_rows(), columns=self.field_keys)
        except ImportError:
            raise ImportError("pandas is required: pip install pandas")
    
    def from_dataframe(self, df) -> None:
        """
        Import from pandas DataFrame
        
        Args:
            df: pandas.DataFrame object
        """
        self.from_dict_list(df.to_dict('records'))
    
    def copy(self) -> 'TableData':
        """Create a copy"""
        return TableData(
            table_key=self.table_key,
            table_version=self.table_version,
            field_keys=self.field_keys.copy(),
            num_records=self.num_records,
            data=self.data.copy()
        )


@dataclass
class ApplyResult:
    """
    Apply result
    
    Attributes:
        success: whether successful
        num_fatal_errors: fatal error count
        num_error_msgs: error message count
        num_warn_msgs: warning message count
        num_info_msgs: info message count
        import_log: import log
    """
    success: bool = False
    num_fatal_errors: int = 0
    num_error_msgs: int = 0
    num_warn_msgs: int = 0
    num_info_msgs: int = 0
    import_log: str = ""
    return_code: int = 0

