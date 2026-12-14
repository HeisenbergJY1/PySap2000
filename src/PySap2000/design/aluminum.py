# -*- coding: utf-8 -*-
"""
design/aluminum.py - Aluminum design helpers

Python wrapper for the SAP2000 `DesignAluminum` API.
API path: `SapModel.DesignAluminum`
"""

from PySap2000._mutation import invalidate_table_metadata

from PySap2000.com_helper import (
    boolean,
    com_data,
    com_ret,
    native_read,
    required_names,
    required_scalar,
    required_values,
    text,
)

from typing import List, Union

from .enums import (
    AluminumDesignCode, ALUMINUM_CODE_NAMES, ALUMINUM_CODE_FROM_NAME,
    ItemType, RatioType,
)
from .data_classes import SteelSummaryResult, VerifyPassedResult
from ._validation import design_result_count

# Reuse `SteelSummaryResult` for aluminum (same API layout)
AluminumSummaryResult = SteelSummaryResult


# ============================================================================
# Code selection
# ============================================================================

def get_aluminum_code(model) -> str:
    """Get the active aluminum design code

    Args:
        model: SAP2000 SapModel object

    Returns:
        Code name string
    """
    return required_values("DesignAluminum.GetCode", "design",
                           lambda: model.DesignAluminum.GetCode(''), text)[0]


def set_aluminum_code(model, code: Union[AluminumDesignCode, str]) -> int:
    """Set the aluminum design code

    Args:
        model: SAP2000 SapModel object
        code: Code enum or code name string

    Returns:
        `0` on success, non-zero on failure
    """
    if isinstance(code, AluminumDesignCode):
        code_name = ALUMINUM_CODE_NAMES.get(code, "AA-ASD 2000")
    else:
        code_name = code
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignAluminum.SetCode(code_name), context="DesignAluminum.SetCode")
    return com_ret(ret)


# ============================================================================
# Run design
# ============================================================================

def start_aluminum_design(model) -> int:
    """Run aluminum design

    Requires analysis to be run and aluminum frame objects in the model.

    Args:
        model: SAP2000 SapModel object

    Returns:
        `0` on success, non-zero on failure
    """
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignAluminum.StartDesign(), context="DesignAluminum.StartDesign")
    return com_ret(ret)


def delete_aluminum_results(model) -> int:
    """Delete all aluminum design results

    Args:
        model: SAP2000 SapModel object

    Returns:
        `0` on success, non-zero on failure
    """
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignAluminum.DeleteResults(), context="DesignAluminum.DeleteResults")
    return com_ret(ret)


def get_aluminum_results_available(model) -> bool:
    """Whether aluminum design results are available

    Args:
        model: SAP2000 SapModel object

    Returns:
        `True` if results are available
    """
    return required_scalar(
        "DesignAluminum.GetResultsAvailable", "DesignAluminum",
        lambda: model.DesignAluminum.GetResultsAvailable(), validate=lambda value: type(value) is bool,
    )


# ============================================================================
# Load combinations
# ============================================================================

def get_aluminum_combo_strength(model) -> List[str]:
    """Load combinations used for strength design"""
    return required_names("DesignAluminum.GetComboStrength", "design", lambda: model.DesignAluminum.GetComboStrength(0, []))


def set_aluminum_combo_strength(model, name: str, selected: bool = True) -> int:
    """Select a load combination for strength design"""
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignAluminum.SetComboStrength(name, selected), context="DesignAluminum.SetComboStrength")
    return com_ret(ret)


def get_aluminum_combo_deflection(model) -> List[str]:
    """Load combinations used for deflection design"""
    return required_names("DesignAluminum.GetComboDeflection", "design", lambda: model.DesignAluminum.GetComboDeflection(0, []))


def set_aluminum_combo_deflection(model, name: str, selected: bool = True) -> int:
    """Select a load combination for deflection design"""
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignAluminum.SetComboDeflection(name, selected), context="DesignAluminum.SetComboDeflection")
    return com_ret(ret)


def get_aluminum_combo_auto_generate(model) -> bool:
    """Whether design combinations are auto-generated"""
    return required_values("DesignAluminum.GetComboAutoGenerate", "design",
                           lambda: model.DesignAluminum.GetComboAutoGenerate(False), boolean)[0]


def set_aluminum_combo_auto_generate(model, auto_generate: bool = True) -> int:
    """Enable or disable auto-generation of design combinations"""
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignAluminum.SetComboAutoGenerate(auto_generate), context="DesignAluminum.SetComboAutoGenerate")
    return com_ret(ret)


# ============================================================================
# DesignGroup
# ============================================================================

def get_aluminum_design_group(model) -> List[str]:
    """Groups selected for aluminum design"""
    return required_names("DesignAluminum.GetGroup", "design", lambda: model.DesignAluminum.GetGroup(0, []))


def set_aluminum_design_group(model, name: str, selected: bool = True) -> int:
    """Select or deselect a group for aluminum design"""
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignAluminum.SetGroup(name, selected), context="DesignAluminum.SetGroup")
    return com_ret(ret)


# ============================================================================
# Design section
# ============================================================================

def get_aluminum_design_section(model, name: str) -> str:
    """Get the design section assigned to a frame"""
    return required_values("DesignAluminum.GetDesignSection", name,
                           lambda: model.DesignAluminum.GetDesignSection(name, ''), text)[0]


def set_aluminum_design_section(
    model,
    name: str,
    prop_name: str = "",
    last_analysis: bool = False,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """Set the design section for frame objects"""
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignAluminum.SetDesignSection(name, prop_name, last_analysis, int(item_type)), context="DesignAluminum.SetDesignSection")
    return com_ret(ret)


def set_aluminum_auto_select_null(model, name: str, item_type: ItemType = ItemType.OBJECT) -> int:
    """Clear auto-select section (set to None)

    Args:
        model: SAP2000 SapModel object
        name: Object name
        item_type: Object selection mode

    Returns:
        `0` on success, non-zero on failure
    """
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignAluminum.SetAutoSelectNull(name, int(item_type)), context="DesignAluminum.SetAutoSelectNull")
    return com_ret(ret)


# ============================================================================
# Overwrites and verification
# ============================================================================

def reset_aluminum_overwrites(model) -> int:
    """Reset all aluminum design overwrites to defaults"""
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignAluminum.ResetOverwrites(), context="DesignAluminum.ResetOverwrites")
    return com_ret(ret)


def verify_aluminum_passed(model) -> VerifyPassedResult:
    """Verify aluminum design acceptance"""
    from ._validation import verify_passed
    return verify_passed("DesignAluminum.VerifyPassed", lambda: model.DesignAluminum.VerifyPassed(0, 0, 0, []))


def verify_aluminum_sections(model) -> List[str]:
    """Verify analysis vs. design section assignments"""
    return required_names("DesignAluminum.VerifySections", "design", lambda: model.DesignAluminum.VerifySections(0, []))


# ============================================================================
# Summary results
# ============================================================================

def get_aluminum_summary_results(
    model,
    name: str,
    item_type: ItemType = ItemType.OBJECT
) -> List[AluminumSummaryResult]:
    """Get aluminum design summary results

    Note: only `RatioType` values 1 (PMM), 3 (major shear), and 4 (minor shear) apply.

    Args:
        model: SAP2000 SapModel object
        name: Object name, group name, or ignored depending on `item_type`
        item_type: Object selection mode

    Returns:
        List of design results
    """
    result = native_read("DesignAluminum.GetSummaryResults", name, lambda: model.DesignAluminum.GetSummaryResults(
        name, 0, [], [], [], [], [], [], [], int(item_type)
    ))

    results = []
    num_items = design_result_count(result, context="DesignAluminum.GetSummaryResults", columns=7, numeric_columns=(2, 3, 4))
    if not num_items or num_items <= 0:
        return results

    frame_names = com_data(result, 1)
    ratios = com_data(result, 2)
    ratio_types = com_data(result, 3)
    locations = com_data(result, 4)
    combo_names = com_data(result, 5)
    error_summaries = com_data(result, 6)
    warning_summaries = com_data(result, 7)

    for i in range(num_items):
        ratio_type = RatioType(ratio_types[i])

        results.append(AluminumSummaryResult(
            frame_name=frame_names[i],
            ratio=ratios[i],
            ratio_type=ratio_type,
            location=locations[i],
            combo_name=combo_names[i],
            error_summary=error_summaries[i],
            warning_summary=warning_summaries[i],
        ))

    return results
