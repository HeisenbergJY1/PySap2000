# -*- coding: utf-8 -*-
"""
load_combination.py - Load combinations.

Wraps the SAP2000 `RespCombo` API.

SAP2000 API:
- `RespCombo.Add` - add a combination
- `RespCombo.AddDesignDefaultCombos` - add default design combinations
- `RespCombo.ChangeName` - rename a combination
- `RespCombo.Count` - get the number of combinations
- `RespCombo.CountCase` - get the number of cases in a combination
- `RespCombo.Delete` - delete a combination
- `RespCombo.DeleteCase` - delete a case from a combination
- `RespCombo.GetCaseList_1` - get the case list
- `RespCombo.GetNameList` - get the name list
- `RespCombo.GetNote` - get the note
- `RespCombo.GetTypeOAPI` - get the combination type
- `RespCombo.SetCaseList_1` - set the case list
- `RespCombo.SetNote` - set the note
- `RespCombo.SetTypeOAPI` - set the combination type
"""

from PySap2000._mutation import invalidate_table_metadata, invalidate_creation_names

from PySap2000.com_helper import checked_result, com_data, com_ret

from dataclasses import dataclass
from typing import List, Tuple
from enum import IntEnum



class ComboCaseType(IntEnum):
    """
    Case type used within a combination.

    SAP2000 API: `eCNameType`
    """
    LOAD_CASE = 0       # Load case
    LOAD_COMBO = 1      # Load combination


class ComboType(IntEnum):
    """
    Combination type.

    SAP2000 API: `eComboType`
    """
    LINEAR_ADD = 0      # Linear add
    ENVELOPE = 1        # Envelope
    ABS_ADD = 2         # Absolute add
    SRSS = 3            # Square root of sum of squares
    RANGE = 4           # Range


@dataclass
class ComboCaseItem:
    """
    Single case/combo item inside a response combination.

    `mode_number` is used by the SAP2000 `GetCaseList_1` API for modal-style
    items. It is `0` for ordinary static cases and response combinations.
    """
    case_type: ComboCaseType = ComboCaseType.LOAD_CASE
    case_name: str = ""
    mode_number: int = 0
    scale_factor: float = 1.0


# =============================================================================
# Combination management
# =============================================================================

def add_combo(model, name: str, combo_type: ComboType = ComboType.LINEAR_ADD) -> int:
    """
    Add a load combination.
    
    Args:
        model: SAP2000 SapModel object
        name: Combination name
        combo_type: Combination type
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.RespCombo.Add(name, int(combo_type)), context="RespCombo.Add")


def add_design_default_combos(
    model,
    design_steel: bool = True,
    design_concrete: bool = True,
    design_aluminum: bool = True,
    design_cold_formed: bool = True
) -> int:
    """
    Add default design combinations.
    
    Args:
        model: SAP2000 SapModel object
        design_steel: Whether to add steel design combinations
        design_concrete: Whether to add concrete design combinations
        design_aluminum: Whether to add aluminum design combinations
        design_cold_formed: Whether to add cold-formed steel design combinations
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.RespCombo.AddDesignDefaultCombos(
        design_steel, design_concrete, design_aluminum, design_cold_formed
    ), context="RespCombo.AddDesignDefaultCombos")


def change_combo_name(model, old_name: str, new_name: str) -> int:
    """
    Rename a combination.
    
    Args:
        model: SAP2000 SapModel object
        old_name: Existing name
        new_name: New name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.RespCombo.ChangeName(old_name, new_name), context="RespCombo.ChangeName")


def get_combo_count(model) -> int:
    """
    Get the number of combinations.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        Combination count.
    """
    result = model.RespCombo.Count()
    count = com_data(result, 0)
    return count if count is not None else result


def get_combo_case_count(model, name: str) -> int:
    """
    Get the number of cases in a combination.
    
    Args:
        model: SAP2000 SapModel object
        name: Combination name
        
    Returns:
        Case count.
    """
    result = model.RespCombo.CountCase(name)
    count = com_data(result, 0)
    return count if count is not None else result


def delete_combo(model, name: str) -> int:
    """
    Delete a combination.
    
    Args:
        model: SAP2000 SapModel object
        name: Combination name
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    invalidate_creation_names(model)
    return com_ret(model.RespCombo.Delete(name), context="RespCombo.Delete")


def delete_combo_case(model, name: str, case_type: ComboCaseType, case_name: str) -> int:
    """
    Remove a case from a combination.
    
    Args:
        model: SAP2000 SapModel object
        name: Combination name
        case_type: Case type (`LOAD_CASE` or `LOAD_COMBO`)
        case_name: Case or combination name to remove
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    return com_ret(model.RespCombo.DeleteCase(name, int(case_type), case_name), context="RespCombo.DeleteCase")


def get_combo_name_list(model) -> List[str]:
    """
    Get the list of all combination names.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        List of combination names.
    """
    result = model.RespCombo.GetNameList(0, [])
    names = com_data(result, 1)
    if names:
        return list(names)
    return []


# =============================================================================
# Case-list helpers
# =============================================================================

def _parse_combo_case_items(result) -> List[ComboCaseItem]:
    """Parse RespCombo.GetCaseList/GetCaseList_1 COM return values."""
    num = com_data(result, 0, 0)
    ret = com_ret(result)

    if ret != 0 or num <= 0:
        return []

    case_types = list(com_data(result, 1, []) or [])
    case_names = list(com_data(result, 2, []) or [])

    # SAP2000 GetCaseList_1 returns:
    # [NumberItems, CNameType, CName, ModeNumber, SF, ret]
    # Older wrappers/GetCaseList shape may return:
    # [NumberItems, CNameType, CName, SF, ret]
    if isinstance(result, (list, tuple)) and len(result) >= 6:
        mode_numbers = list(com_data(result, 3, []) or [])
        scale_factors = list(com_data(result, 4, []) or [])
    else:
        mode_numbers = [0] * num
        scale_factors = list(com_data(result, 3, []) or [])

    items = []
    for i in range(num):
        try:
            case_type = ComboCaseType(case_types[i])
        except (IndexError, ValueError):
            case_type = ComboCaseType.LOAD_CASE

        items.append(
            ComboCaseItem(
                case_type=case_type,
                case_name=case_names[i] if i < len(case_names) else "",
                mode_number=mode_numbers[i] if i < len(mode_numbers) else 0,
                scale_factor=scale_factors[i] if i < len(scale_factors) else 0.0,
            )
        )
    return items


def get_combo_case_items(model, name: str) -> List[ComboCaseItem]:
    """
    Get the case/combo items in a combination, preserving mode numbers.

    Args:
        model: SAP2000 SapModel object
        name: Combination name

    Returns:
        List of `ComboCaseItem`.
    """
    result = model.RespCombo.GetCaseList_1(name, 0, [], [], [])
    return _parse_combo_case_items(result)


def get_combo_case_list(model, name: str) -> Tuple[List[ComboCaseType], List[str], List[float]]:
    """
    Get the case list in a combination.
    
    Args:
        model: SAP2000 SapModel object
        name: Combination name
        
    Returns:
        Tuple `(case_types, case_names, scale_factors)`.
        - `case_types`: list of case types
        - `case_names`: list of case names
        - `scale_factors`: list of scale factors
    """
    items = get_combo_case_items(model, name)
    return (
        [item.case_type for item in items],
        [item.case_name for item in items],
        [item.scale_factor for item in items],
    )


def set_combo_case_list(
    model,
    name: str,
    case_type: ComboCaseType,
    case_name: str,
    scale_factor: float,
    mode_number: int = 0,
) -> int:
    """
    Add a case to a combination.
    
    Args:
        model: SAP2000 SapModel object
        name: Combination name
        case_type: Case type (`LOAD_CASE` or `LOAD_COMBO`)
        case_name: Case or combination name
        scale_factor: Scale factor
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    return checked_result(model.RespCombo.SetCaseList_1(name, int(case_type), case_name, mode_number, scale_factor), context="RespCombo.SetCaseList_1")


# =============================================================================
# Note helpers
# =============================================================================

def get_combo_note(model, name: str) -> str:
    """
    Get the note attached to a combination.
    
    Args:
        model: SAP2000 SapModel object
        name: Combination name
        
    Returns:
        Note text.
    """
    result = model.RespCombo.GetNote(name, "")
    note = com_data(result, 0)
    return note if note else ""


def set_combo_note(model, name: str, note: str) -> int:
    """
    Set the note of a combination.
    
    Args:
        model: SAP2000 SapModel object
        name: Combination name
        note: Note text
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    return com_ret(model.RespCombo.SetNote(name, note), context="RespCombo.SetNote")


# =============================================================================
# Type helpers
# =============================================================================

def get_combo_type(model, name: str) -> ComboType:
    """
    Get the type of a combination.
    
    Args:
        model: SAP2000 SapModel object
        name: Combination name
        
    Returns:
        `ComboType`.
    """
    result = model.RespCombo.GetTypeOAPI(name, 0)
    type_val = com_data(result, 0)
    if type_val is not None:
        return ComboType(type_val)
    return ComboType.LINEAR_ADD


def set_combo_type(model, name: str, combo_type: ComboType) -> int:
    """
    Set the type of a combination.
    
    Args:
        model: SAP2000 SapModel object
        name: Combination name
        combo_type: Combination type
        
    Returns:
        `0` if successful.
    """
    invalidate_table_metadata(model)
    return com_ret(model.RespCombo.SetTypeOAPI(name, int(combo_type)), context="RespCombo.SetTypeOAPI")
