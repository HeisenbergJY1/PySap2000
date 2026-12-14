# -*- coding: utf-8 -*-
"""
func_common.py - Common function management helpers.

Wraps common management operations in the SAP2000 `Func` API.

SAP2000 API:
- `Func.ChangeName` - rename a function
- `Func.ConvertToUser` - convert to a user-defined function
- `Func.Count` - count functions
- `Func.Delete` - delete a function
- `Func.GetNameList` - get the function name list
- `Func.GetTypeOAPI` - get the function type
- `Func.GetValues` - get function values
"""

from PySap2000._mutation import invalidate_table_metadata, invalidate_creation_names

from PySap2000.com_helper import (
    com_ret,
    integer,
    required_fields,
    required_names,
    required_scalar,
    required_values,
    valid_columns,
    valid_numbers,
)

from typing import List, Tuple
from enum import IntEnum



class FuncType(IntEnum):
    """
    Function type.

    SAP2000 API: `eFuncType`
    """
    RESPONSE_SPECTRUM = 0       # Response spectrum
    TIME_HISTORY = 1            # Time history
    POWER_SPECTRAL_DENSITY = 2  # Power spectral density
    STEADY_STATE = 3            # Steady state


# =============================================================================
# Function management
# =============================================================================

def change_func_name(model, old_name: str, new_name: str) -> int:
    """
    Rename a function.
    
    Args:
        model: SAP2000 SapModel object
        old_name: Existing name
        new_name: New name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.Func.ChangeName(old_name, new_name), context="Func.ChangeName")


def convert_func_to_user(model, name: str) -> int:
    """
    Convert a function to a user-defined type.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    return com_ret(model.Func.ConvertToUser(name), context="Func.ConvertToUser")


def get_func_count(model, func_type: FuncType = None) -> int:
    """
    Get the number of functions.
    
    Args:
        model: SAP2000 SapModel object
        func_type: Function type, or `None` for all types
        
    Returns:
        Function count.
    """
    call = (lambda: model.Func.Count()) if func_type is None else (lambda: model.Func.Count(int(func_type)))
    return required_scalar("Func.Count", "functions", call, lambda value: type(value) is int and value >= 0)


def delete_func(model, name: str) -> int:
    """
    Delete a function.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.Func.Delete(name), context="Func.Delete")


def get_func_name_list(model, func_type: FuncType = None) -> List[str]:
    """
    Get the list of function names.
    
    Args:
        model: SAP2000 SapModel object
        func_type: Function type, or `None` for all types
        
    Returns:
        List of function names.
    """
    call = (lambda: model.Func.GetNameList(0, [])) if func_type is None else (lambda: model.Func.GetNameList(0, [], int(func_type)))
    return required_names("Func.GetNameList", "functions", call)


def get_func_type(model, name: str) -> FuncType:
    """
    Get the type of a function.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        
    Returns:
        `FuncType`.
    """
    value, _add_type = required_values("Func.GetTypeOAPI", name,
        lambda: model.Func.GetTypeOAPI(name, 0, 0),
        lambda v: type(v) is int and v in set(FuncType), integer)
    return FuncType(value)


def get_func_values(model, name: str) -> Tuple[List[float], List[float]]:
    """
    Get function values.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        
    Returns:
        Tuple `(x_values, y_values)`.
    """
    count, x, y = required_fields("Func.GetValues", name,
        lambda: model.Func.GetValues(name, 0, [], []), 3,
        validate=lambda n, xs, ys: valid_columns(n, xs, ys) and valid_numbers(*(xs or ())) and valid_numbers(*(ys or ())))
    return list(x or ()), list(y or ())
