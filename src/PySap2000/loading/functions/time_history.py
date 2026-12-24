# -*- coding: utf-8 -*-
"""
time_history.py - Time-history function helpers.

Wraps the SAP2000 `Func.FuncTH` API.

SAP2000 API:
- `Func.FuncTH.GetCosine` / `SetCosine` - cosine functions
- `Func.FuncTH.GetFromFile_1` / `SetFromFile_1` - file-based definition
- `Func.FuncTH.GetRamp` / `SetRamp` - ramp functions
- `Func.FuncTH.GetSawtooth` / `SetSawtooth` - sawtooth functions
- `Func.FuncTH.GetSine` / `SetSine` - sine functions
- `Func.FuncTH.GetTriangular` / `SetTriangular` - triangular functions
- `Func.FuncTH.GetUser` / `SetUser` - user-defined functions
- `Func.FuncTH.GetUserPeriodic` / `SetUserPeriodic` - user-defined periodic functions
"""

from PySap2000._mutation import invalidate_table_metadata, invalidate_creation_names

from PySap2000.com_helper import (
    boolean,
    checked_result,
    com_ret,
    integer,
    required_fields,
    required_values,
    text,
    valid_columns,
    valid_numbers,
)

from typing import List, Sequence, Tuple, Union
from dataclasses import dataclass



# =============================================================================
# Data classes
# =============================================================================

@dataclass
class CosineParams:
    """Cosine function parameters."""
    period: float = 0.0         # Period [s]
    steps: int = 0              # Steps per period
    cycles: int = 0             # Number of cycles
    amplitude: float = 0.0      # Amplitude


@dataclass
class RampParams:
    """Ramp function parameters."""
    time: float = 0.0           # Ramp time [s]
    amplitude: float = 0.0      # Amplitude
    max_time: float = 0.0       # Maximum time [s]


@dataclass
class SawtoothParams:
    """Sawtooth function parameters."""
    period: float = 0.0         # Period [s]
    time: float = 0.0           # Rise time [s]
    cycles: int = 0             # Number of cycles
    amplitude: float = 0.0      # Amplitude


@dataclass
class SineParams:
    """Sine function parameters."""
    period: float = 0.0         # Period [s]
    steps: int = 0              # Steps per period
    cycles: int = 0             # Number of cycles
    amplitude: float = 0.0      # Amplitude


@dataclass
class TriangularParams:
    """Triangular function parameters."""
    period: float = 0.0         # Period [s]
    cycles: int = 0             # Number of cycles
    amplitude: float = 0.0      # Amplitude


@dataclass
class FromFileParams:
    """File-based function parameters."""
    file_name: str = ""         # File name
    header_lines: int = 0       # Number of header lines
    prefix_chars: int = 0       # Number of prefix characters
    points_per_line: int = 1
    value_type: int = 2
    free_format: bool = True
    number_fixed: int = 10
    dt: float = 0.02


# =============================================================================
# Cosine functions
# =============================================================================

def get_func_th_cosine(model, name: str) -> CosineParams:
    """
    Get cosine time-history function parameters.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        
    Returns:
        `CosineParams` instance.
    """
    v = required_values("Func.FuncTH.GetCosine", name,
        lambda: model.Func.FuncTH.GetCosine(name, 0.0, 0, 0, 0.0), valid_numbers, integer, integer, valid_numbers)
    return CosineParams(*v)


def set_func_th_cosine(
    model,
    name: str,
    period: float,
    steps: int,
    cycles: int,
    amplitude: float
) -> int:
    """
    Set a cosine time-history function.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        period: Period [s]
        steps: Steps per period
        cycles: Number of cycles
        amplitude: Amplitude
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.Func.FuncTH.SetCosine(name, period, steps, cycles, amplitude), context="Func.FuncTH.SetCosine")


# =============================================================================
# File-based definitions
# =============================================================================

def get_func_th_from_file(model, name: str) -> FromFileParams:
    """
    Get parameters for a file-based time-history function.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        
    Returns:
        `FromFileParams` instance.
    """
    v = required_values("Func.FuncTH.GetFromFile_1", name,
        lambda: model.Func.FuncTH.GetFromFile_1(name, "", 0, 0, 0, 0, False, 0, 0.0),
        text, integer, integer, integer, integer, boolean, integer, valid_numbers)
    return FromFileParams(*v)


def set_func_th_from_file(
    model,
    name: str,
    file_name: str,
    header_lines: int = 0,
    prefix_chars: int = 0,
    *, points_per_line: int = 1, value_type: int = 2, free_format: bool = True,
    number_fixed: int = 10, dt: float = 0.02
) -> int:
    """
    Set a time-history function from file data.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        file_name: File path
        header_lines: Number of header lines to skip
        prefix_chars: Number of prefix characters to skip per line
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.Func.FuncTH.SetFromFile_1(name, file_name, header_lines, prefix_chars, points_per_line, value_type, free_format, number_fixed, dt), context="Func.FuncTH.SetFromFile_1")


# =============================================================================
# Ramp functions
# =============================================================================

def get_func_th_ramp(model, name: str) -> RampParams:
    """
    Get ramp time-history function parameters.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        
    Returns:
        `RampParams` instance.
    """
    v = required_values("Func.FuncTH.GetRamp", name,
        lambda: model.Func.FuncTH.GetRamp(name, 0.0, 0.0, 0.0), valid_numbers, valid_numbers, valid_numbers)
    return RampParams(*v)


def set_func_th_ramp(
    model,
    name: str,
    time: float,
    amplitude: float,
    max_time: float
) -> int:
    """
    Set a ramp time-history function.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        time: Ramp time [s]
        amplitude: Amplitude
        max_time: Maximum time [s]
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.Func.FuncTH.SetRamp(name, time, amplitude, max_time), context="Func.FuncTH.SetRamp")


# =============================================================================
# Sawtooth functions
# =============================================================================

def get_func_th_sawtooth(model, name: str) -> SawtoothParams:
    """
    Get sawtooth time-history function parameters.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        
    Returns:
        `SawtoothParams` instance.
    """
    v = required_values("Func.FuncTH.GetSawtooth", name,
        lambda: model.Func.FuncTH.GetSawtooth(name, 0.0, 0.0, 0, 0.0), valid_numbers, valid_numbers, integer, valid_numbers)
    return SawtoothParams(*v)


def set_func_th_sawtooth(
    model,
    name: str,
    period: float,
    time: float,
    cycles: int,
    amplitude: float
) -> int:
    """
    Set a sawtooth time-history function.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        period: Period [s]
        time: Rise time [s]
        cycles: Number of cycles
        amplitude: Amplitude
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.Func.FuncTH.SetSawtooth(name, period, time, cycles, amplitude), context="Func.FuncTH.SetSawtooth")


# =============================================================================
# Sine functions
# =============================================================================

def get_func_th_sine(model, name: str) -> SineParams:
    """
    Get sine time-history function parameters.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        
    Returns:
        `SineParams` instance.
    """
    v = required_values("Func.FuncTH.GetSine", name,
        lambda: model.Func.FuncTH.GetSine(name, 0.0, 0, 0, 0.0), valid_numbers, integer, integer, valid_numbers)
    return SineParams(*v)


def set_func_th_sine(
    model,
    name: str,
    period: float,
    steps: int,
    cycles: int,
    amplitude: float
) -> int:
    """
    Set a sine time-history function.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        period: Period [s]
        steps: Steps per period
        cycles: Number of cycles
        amplitude: Amplitude
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.Func.FuncTH.SetSine(name, period, steps, cycles, amplitude), context="Func.FuncTH.SetSine")


# =============================================================================
# Triangular functions
# =============================================================================

def get_func_th_triangular(model, name: str) -> TriangularParams:
    """
    Get triangular time-history function parameters.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        
    Returns:
        `TriangularParams` instance.
    """
    v = required_values("Func.FuncTH.GetTriangular", name,
        lambda: model.Func.FuncTH.GetTriangular(name, 0.0, 0, 0.0), valid_numbers, integer, valid_numbers)
    return TriangularParams(*v)


def set_func_th_triangular(
    model,
    name: str,
    period: float,
    cycles: int,
    amplitude: float
) -> int:
    """
    Set a triangular time-history function.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        period: Period [s]
        cycles: Number of cycles
        amplitude: Amplitude
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.Func.FuncTH.SetTriangular(name, period, cycles, amplitude), context="Func.FuncTH.SetTriangular")


# =============================================================================
# User-defined functions
# =============================================================================

def get_func_th_user(model, name: str) -> Tuple[List[float], List[float]]:
    """
    Get user-defined time-history function data.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        
    Returns:
        Tuple `(times, values)`.
        - `times`: list of times [s]
        - `values`: list of values
    """
    count, times, values = required_fields("Func.FuncTH.GetUser", name,
        lambda: model.Func.FuncTH.GetUser(name, 0, [], []), 3,
        validate=lambda n, x, y: valid_columns(n, x, y) and valid_numbers(*(x or ())) and valid_numbers(*(y or ())))
    return list(times or ()), list(values or ())


def set_func_th_user(
    model,
    name: str,
    times: List[float],
    values: List[float]
) -> Union[int, Sequence[object]]:
    """
    Set a user-defined time-history function.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        times: List of times [s]
        values: List of values
        
    Returns:
        Raw native reply including any output arrays. Use com_ret(reply) for the status code.
    """
    num = len(times)
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return checked_result(model.Func.FuncTH.SetUser(name, num, times, values), context="Func.FuncTH.SetUser")


# =============================================================================
# User-defined periodic functions
# =============================================================================

def get_func_th_user_periodic(model, name: str) -> Tuple[List[float], List[float], int]:
    """
    Get user-defined periodic time-history function data.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        
    Returns:
        Tuple `(times, values, cycles)`.
        - `times`: list of times [s]
        - `values`: list of values
        - `cycles`: number of cycles
    """
    cycles, count, times, values = required_fields("Func.FuncTH.GetUserPeriodic", name,
        lambda: model.Func.FuncTH.GetUserPeriodic(name, 0, 0, [], []), 4,
        validate=lambda c, n, x, y: type(c) is int and c >= 0 and valid_columns(n, x, y)
            and valid_numbers(*(x or ())) and valid_numbers(*(y or ())))
    return list(times or ()), list(values or ()), cycles


def set_func_th_user_periodic(
    model,
    name: str,
    times: List[float],
    values: List[float],
    cycles: int
) -> Union[int, Sequence[object]]:
    """
    Set a user-defined periodic time-history function.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        times: List of times [s]
        values: List of values
        cycles: Number of cycles
        
    Returns:
        Raw native reply including any output arrays. Use com_ret(reply) for the status code.
    """
    num = len(times)
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return checked_result(model.Func.FuncTH.SetUserPeriodic(name, cycles, num, times, values), context="Func.FuncTH.SetUserPeriodic")
