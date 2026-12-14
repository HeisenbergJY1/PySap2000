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

from dataclasses import dataclass
from enum import IntEnum
from typing import List, Tuple

from PySap2000._mutation import invalidate_creation_names, invalidate_table_metadata
from PySap2000.com_helper import (
    checked_result,
    com_ret,
    read_name_list,
    required_fields,
    required_scalar,
    valid_name,
    valid_numbers,
)
from PySap2000.contracts import model_operation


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
    return required_scalar("RespCombo.Count", "combinations", lambda: model.RespCombo.Count(),
                           lambda value: type(value) is int and value >= 0)


@model_operation(read_only=True)
def get_combo_case_count(model, name: str) -> int:
    """
    Get the number of cases in a combination.
    
    Args:
        model: SAP2000 SapModel object
        name: Combination name
        
    Returns:
        Case count.
    """
    return required_fields("RespCombo.CountCase", name, lambda: model.RespCombo.CountCase(name, 0), 1,
                           validate=lambda n: type(n) is int and n >= 0)[0]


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


@model_operation(read_only=True)
def get_combo_name_list(model) -> List[str]:
    """
    Get the list of all combination names.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        List of combination names.
    """
    return read_name_list(model, "RespCombo")


# =============================================================================
# Case-list helpers
# =============================================================================

@model_operation(read_only=True)
def get_combo_case_items(model, name: str) -> List[ComboCaseItem]:
    """Read every GetCaseList_1 column; never infer missing mode numbers or an empty combination."""
    def valid(n, kinds, names, modes, factors):
        return (type(n) is int and n >= 0
                and all(isinstance(c, (tuple, list)) and len(c) == n for c in (kinds, names, modes, factors))
                and all(type(k) is int and k in (0, 1) for k in kinds)
                and all(map(valid_name, names)) and all(type(x) is int for x in modes)
                and valid_numbers(*factors))

    _, *columns = required_fields(
        "RespCombo.GetCaseList_1", name, lambda: model.RespCombo.GetCaseList_1(name, 0, [], [], [], []),
        5, validate=valid,
    )
    return [ComboCaseItem(ComboCaseType(k), ref, mode, factor) for k, ref, mode, factor in zip(*columns)]


@model_operation(read_only=True)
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

@model_operation(read_only=True)
def get_combo_note(model, name: str) -> str:
    """
    Get the note attached to a combination.
    
    Args:
        model: SAP2000 SapModel object
        name: Combination name
        
    Returns:
        Note text.
    """
    return required_fields("RespCombo.GetNote", name, lambda: model.RespCombo.GetNote(name, ""), 1,
                           validate=lambda value: isinstance(value, str))[0]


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

@model_operation(read_only=True)
def get_combo_type(model, name: str) -> ComboType:
    """
    Get the type of a combination.
    
    Args:
        model: SAP2000 SapModel object
        name: Combination name
        
    Returns:
        `ComboType`.
    """
    kind, = required_fields("RespCombo.GetTypeOAPI", name, lambda: model.RespCombo.GetTypeOAPI(name, 0), 1,
                            validate=lambda v: type(v) is int and v in set(ComboType))
    return ComboType(kind)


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
