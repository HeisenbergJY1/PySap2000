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

from PySap2000.com_helper import checked_result, com_data, com_ret

from typing import List, Tuple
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
        design_group: Design earthquake group
        period_time_discount: Period reduction factor
        damping_ratio: Damping ratio
    """
    alpha_max: float = 0.0
    site_class: Chinese2010SiteClass = Chinese2010SiteClass.II
    design_group: Chinese2010DesignGroup = Chinese2010DesignGroup.GROUP_1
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
    result = model.Func.FuncRS.GetChinese2010(name, 0.0, 0, 0, 0.0, 0.0)
    alpha_max = com_data(result, 0)
    if alpha_max is not None:
        return Chinese2010Params(
            alpha_max=alpha_max,
            site_class=Chinese2010SiteClass(com_data(result, 1, 2)),
            design_group=Chinese2010DesignGroup(com_data(result, 2, 0)),
            period_time_discount=com_data(result, 3, 1.0),
            damping_ratio=com_data(result, 4, 0.05),
        )
    return Chinese2010Params()


def set_func_rs_chinese_2010(
    model,
    name: str,
    alpha_max: float,
    site_class: Chinese2010SiteClass,
    design_group: Chinese2010DesignGroup,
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
        design_group: Design earthquake group
        period_time_discount: Period reduction factor
        damping_ratio: Damping ratio
        
    Returns:
        `0` if successful.
        
    Example:
        set_func_rs_chinese_2010(
            model, "RS-X",
            alpha_max=0.08,
            site_class=Chinese2010SiteClass.II,
            design_group=Chinese2010DesignGroup.GROUP_1,
            damping_ratio=0.05
        )
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.Func.FuncRS.SetChinese2010(
        name,
        alpha_max,
        int(site_class),
        int(design_group),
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
    result = model.Func.FuncRS.GetUser(name, 0, [], [], 0.0)
    num = com_data(result, 0, 0)
    periods = com_data(result, 1)
    values = com_data(result, 2)
    damping = com_data(result, 3, 0.05)
    ret = com_ret(result)
    
    if ret == 0 and num > 0:
        return (
            list(periods) if periods else [],
            list(values) if values else [],
            damping
        )
    return ([], [], 0.05)


def set_func_rs_user(
    model,
    name: str,
    periods: List[float],
    values: List[float],
    damping_ratio: float = 0.05
) -> int:
    """
    Set a user-defined response-spectrum function.
    
    Args:
        model: SAP2000 SapModel object
        name: Function name
        periods: List of periods [s]
        values: List of spectrum values
        damping_ratio: Damping ratio
        
    Returns:
        `0` if successful.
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
