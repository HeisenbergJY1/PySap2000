# -*- coding: utf-8 -*-
"""
design/cold_formed.py - Cold-formed steel design helpers

Python wrapper for the SAP2000 `DesignColdFormed` API.
API path: `SapModel.DesignColdFormed`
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
    ColdFormedDesignCode, COLD_FORMED_CODE_NAMES, COLD_FORMED_CODE_FROM_NAME,
    ItemType, RatioType,
)
from .data_classes import SteelSummaryResult, VerifyPassedResult
from ._validation import design_result_count

# Reuse `SteelSummaryResult` for cold-formed steel (same API layout)
ColdFormedSummaryResult = SteelSummaryResult


# ============================================================================
# Code selection
# ============================================================================

def get_cold_formed_code(model) -> str:
    """Get the active cold-formed steel design code

    Args:
        model: SAP2000 SapModel object

    Returns:
        Code name string
    """
    return required_values("DesignColdFormed.GetCode", "design",
                           lambda: model.DesignColdFormed.GetCode(''), text)[0]


def set_cold_formed_code(model, code: Union[ColdFormedDesignCode, str]) -> int:
    """Set the cold-formed steel design code

    Args:
        model: SAP2000 SapModel object
        code: Code enum or code name string

    Returns:
        `0` on success, non-zero on failure
    """
    if isinstance(code, ColdFormedDesignCode):
        code_name = COLD_FORMED_CODE_NAMES.get(code, "AISI-ASD96")
    else:
        code_name = code
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignColdFormed.SetCode(code_name), context="DesignColdFormed.SetCode")
    return com_ret(ret)


# ============================================================================
# Run design
# ============================================================================

def start_cold_formed_design(model) -> int:
    """Run cold-formed steel design

    Requires analysis to be run and cold-formed frame objects in the model.

    Args:
        model: SAP2000 SapModel object

    Returns:
        `0` on success, non-zero on failure
    """
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignColdFormed.StartDesign(), context="DesignColdFormed.StartDesign")
    return com_ret(ret)


def delete_cold_formed_results(model) -> int:
    """Delete all cold-formed design results"""
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignColdFormed.DeleteResults(), context="DesignColdFormed.DeleteResults")
    return com_ret(ret)


def get_cold_formed_results_available(model) -> bool:
    """Whether cold-formed design results are available"""
    return required_scalar(
        "DesignColdFormed.GetResultsAvailable", "DesignColdFormed",
        lambda: model.DesignColdFormed.GetResultsAvailable(), validate=lambda value: type(value) is bool,
    )


# ============================================================================
# Load combinations
# ============================================================================

def get_cold_formed_combo_strength(model) -> List[str]:
    """Load combinations used for strength design"""
    return required_names("DesignColdFormed.GetComboStrength", "design", lambda: model.DesignColdFormed.GetComboStrength(0, []))


def set_cold_formed_combo_strength(model, name: str, selected: bool = True) -> int:
    """Select a load combination for strength design"""
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignColdFormed.SetComboStrength(name, selected), context="DesignColdFormed.SetComboStrength")
    return com_ret(ret)


def get_cold_formed_combo_deflection(model) -> List[str]:
    """Load combinations used for deflection design"""
    return required_names("DesignColdFormed.GetComboDeflection", "design", lambda: model.DesignColdFormed.GetComboDeflection(0, []))


def set_cold_formed_combo_deflection(model, name: str, selected: bool = True) -> int:
    """Select a load combination for deflection design"""
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignColdFormed.SetComboDeflection(name, selected), context="DesignColdFormed.SetComboDeflection")
    return com_ret(ret)


def get_cold_formed_combo_auto_generate(model) -> bool:
    """Whether design combinations are auto-generated"""
    return required_values("DesignColdFormed.GetComboAutoGenerate", "design",
                           lambda: model.DesignColdFormed.GetComboAutoGenerate(False), boolean)[0]


def set_cold_formed_combo_auto_generate(model, auto_generate: bool = True) -> int:
    """Enable or disable auto-generation of design combinations"""
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignColdFormed.SetComboAutoGenerate(auto_generate), context="DesignColdFormed.SetComboAutoGenerate")
    return com_ret(ret)


# ============================================================================
# DesignGroup
# ============================================================================

def get_cold_formed_design_group(model) -> List[str]:
    """Groups selected for cold-formed design"""
    return required_names("DesignColdFormed.GetGroup", "design", lambda: model.DesignColdFormed.GetGroup(0, []))


def set_cold_formed_design_group(model, name: str, selected: bool = True) -> int:
    """Select or deselect a group for cold-formed design"""
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignColdFormed.SetGroup(name, selected), context="DesignColdFormed.SetGroup")
    return com_ret(ret)


# ============================================================================
# Design section
# ============================================================================

def get_cold_formed_design_section(model, name: str) -> str:
    """Get the design section assigned to a frame"""
    return required_values("DesignColdFormed.GetDesignSection", name,
                           lambda: model.DesignColdFormed.GetDesignSection(name, ''), text)[0]


def set_cold_formed_design_section(
    model,
    name: str,
    prop_name: str = "",
    last_analysis: bool = False,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """Set the design section for frame objects"""
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignColdFormed.SetDesignSection(name, prop_name, last_analysis, int(item_type)), context="DesignColdFormed.SetDesignSection")
    return com_ret(ret)


def set_cold_formed_auto_select_null(model, name: str, item_type: ItemType = ItemType.OBJECT) -> int:
    """Clear auto-select section (set to None)"""
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignColdFormed.SetAutoSelectNull(name, int(item_type)), context="DesignColdFormed.SetAutoSelectNull")
    return com_ret(ret)


# ============================================================================
# Overwrites and verification
# ============================================================================

def reset_cold_formed_overwrites(model) -> int:
    """Reset all cold-formed design overwrites to defaults"""
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignColdFormed.ResetOverwrites(), context="DesignColdFormed.ResetOverwrites")
    return com_ret(ret)


def verify_cold_formed_passed(model) -> VerifyPassedResult:
    """Verify cold-formed design acceptance"""
    from ._validation import verify_passed
    return verify_passed("DesignColdFormed.VerifyPassed", lambda: model.DesignColdFormed.VerifyPassed(0, 0, 0, []))


def verify_cold_formed_sections(model) -> List[str]:
    """Verify analysis vs. design section assignments"""
    return required_names("DesignColdFormed.VerifySections", "design", lambda: model.DesignColdFormed.VerifySections(0, []))


# ============================================================================
# Summary results
# ============================================================================

def get_cold_formed_summary_results(
    model,
    name: str,
    item_type: ItemType = ItemType.OBJECT
) -> List[ColdFormedSummaryResult]:
    """Get cold-formed design summary results

    Note: only `RatioType` values 1 (PMM), 3 (major shear), and 4 (minor shear) apply.

    Args:
        model: SAP2000 SapModel object
        name: Object name, group name, or ignored depending on `item_type`
        item_type: Object selection mode

    Returns:
        List of design results
    """
    result = native_read("DesignColdFormed.GetSummaryResults", name, lambda: model.DesignColdFormed.GetSummaryResults(
        name, 0, [], [], [], [], [], [], [], int(item_type)
    ))

    results = []
    num_items = design_result_count(result, context="DesignColdFormed.GetSummaryResults", columns=7, numeric_columns=(2, 3, 4))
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

        results.append(ColdFormedSummaryResult(
            frame_name=frame_names[i],
            ratio=ratios[i],
            ratio_type=ratio_type,
            location=locations[i],
            combo_name=combo_names[i],
            error_summary=error_summaries[i],
            warning_summary=warning_summaries[i],
        ))

    return results
