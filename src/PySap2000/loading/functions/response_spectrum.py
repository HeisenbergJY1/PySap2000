# -*- coding: utf-8 -*-
"""
response_spectrum.py - Response-spectrum function helpers.

Wraps the SAP2000 `Func.FuncRS` API, including GB 50011-2010 helpers.

SAP2000 API:
- `Func.FuncRS.GetChinese2010` / `SetChinese2010` - GB 50011-2010
- `Func.FuncRS.GetUser` / `SetUser` - user-defined response spectrum
- `Func.FuncRS.GetFromFile` / `SetFromFile` - file-based definition
"""

from PySap2000._mutation import invalidate_table_metadata, invalidate_creation_names

from PySap2000.com_helper import (
    checked_result,
    com_ret,
    integer,
    required_fields,
    required_values,
    valid_columns,
    valid_numbers,
)

from typing import List, Sequence, Tuple, Union
from dataclasses import dataclass
from enum import IntEnum



class Chinese2010SiteClass(IntEnum):
    """
    Site class in the Chinese code.

    GB 50011-2010.
    """
    I_0 = 0     # Class I0
    I_1 = 1     # Class I1
    II = 2      # Class II
    III = 3     # Class III
    IV = 4      # Class IV


class Chinese2010DesignGroup(IntEnum):
    """
    Design earthquake group in the Chinese code.

    GB 50011-2010.
    """
    GROUP_1 = 0     # Group 1
    GROUP_2 = 1     # Group 2
    GROUP_3 = 2     # Group 3


@dataclass
class Chinese2010Params:
    """
    Parameters for a GB 50011-2010 response spectrum.
    
    Attributes:
        alpha_max: Maximum seismic influence coefficient
        site_class: Site class
        characteristic_period: Native Tg in seconds
        period_time_discount: Period reduction factor
        damping_ratio: Damping ratio
    """
    alpha_max: float = 0.0
    site_class: int = Chinese2010SiteClass.II
    characteristic_period: float = 0.0
    period_time_discount: float = 1.0
    damping_ratio: float = 0.05


# =============================================================================
# Chinese code GB 50011-2010
# =============================================================================

def get_func_rs_chinese_2010(model, name: str) -> Chinese2010Params:
    """
    Get parameters for a GB 50011-2010 response-spectrum function.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        
    Returns:
        `Chinese2010Params` instance.
    """
    alpha, site, tg, factor, damping = required_values(
        "Func.FuncRS.GetChinese2010", name,
        lambda: model.Func.FuncRS.GetChinese2010(name, 0.0, 0, 0.0, 0.0, 0.0),
        valid_numbers, integer, valid_numbers, valid_numbers, valid_numbers,
    )
    return Chinese2010Params(alpha, site, tg, factor, damping)


def set_func_rs_chinese_2010(
    model,
    name: str,
    alpha_max: float,
    site_class: Chinese2010SiteClass,
    characteristic_period: float,
    period_time_discount: float = 1.0,
    damping_ratio: float = 0.05
) -> int:
    """
    Set a GB 50011-2010 response-spectrum function.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        alpha_max: Maximum seismic influence coefficient
        site_class: Site class
        characteristic_period: Native Tg in seconds
        period_time_discount: Period reduction factor
        damping_ratio: Damping ratio
        
    Returns:
        `0` if successful.
        
    Example:
        set_func_rs_chinese_2010(
            model, "RS-X",
            alpha_max=0.08,
            site_class=Chinese2010SiteClass.II,
            characteristic_period=0.35,
            damping_ratio=0.05
        )
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.Func.FuncRS.SetChinese2010(
        name,
        alpha_max,
        int(site_class),
        characteristic_period,
        period_time_discount,
        damping_ratio
    ), context="Func.FuncRS.SetChinese2010")


# =============================================================================
# User-defined response spectrum
# =============================================================================

def get_func_rs_user(model, name: str) -> Tuple[List[float], List[float], float]:
    """
    Get user-defined response-spectrum data.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        
    Returns:
        Tuple `(periods, values, damping_ratio)`.
        - `periods`: list of periods [s]
        - `values`: list of spectrum values
        - `damping_ratio`: damping ratio
    """
    _, times, values, damping = required_fields(
        "Func.FuncRS.GetUser", name, lambda: model.Func.FuncRS.GetUser(name, 0, [], [], 0.0), 4,
        validate=lambda n, x, y, d: (valid_columns(n, x, y) and valid_numbers(d)
            and valid_numbers(*(x or ())) and valid_numbers(*(y or ()))),
    )
    return list(times or ()), list(values or ()), damping


def set_func_rs_user(
    model,
    name: str,
    periods: List[float],
    values: List[float],
    damping_ratio: float = 0.05
) -> Union[int, Sequence[object]]:
    """
    Set a user-defined response-spectrum function.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        periods: List of periods [s]
        values: List of spectrum values
        damping_ratio: Damping ratio
        
    Returns:
        Raw native reply including any output arrays. Use com_ret(reply) for the status code.
    """
    num = len(periods)
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return checked_result(model.Func.FuncRS.SetUser(name, num, periods, values, damping_ratio), context="Func.FuncRS.SetUser")


# =============================================================================
# File-based definitions
# =============================================================================

def get_func_rs_from_file(model, name: str) -> Tuple[str, int, int, float]:
    """Read file settings; the legacy prefix position is always zero."""
    result = model.Func.FuncRS.GetFromFile(name, "", 0, 0.0, 0)
    if com_ret(result, context="FuncRS.GetFromFile"):
        return "", 0, 0, 0.05
    return result[0], result[1], 0, result[2]


def set_func_rs_from_file(model, name: str, file_name: str, header_lines: int = 0, prefix_chars: int = 0, damping_ratio: float = 0.05, *, value_type: int = 2) -> int:
    """Define a spectrum from a file; SAP2000 does not support prefix characters."""
    if prefix_chars:
        raise ValueError("Response-spectrum file import does not support prefix_chars")
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.Func.FuncRS.SetFromFile(name, file_name, header_lines, damping_ratio, value_type), context="FuncRS.SetFromFile")
