# -*- coding: utf-8 -*-
"""
design/concrete.py - Concrete frame design helpers

Python wrapper for the SAP2000 `DesignConcrete` API.
API path: `SapModel.DesignConcrete`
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
    ConcreteDesignCode, CONCRETE_CODE_NAMES, CONCRETE_CODE_FROM_NAME,
    ItemType, ColumnDesignOption,
)
from .data_classes import (
    ConcreteBeamResult, ConcreteColumnResult, ConcreteJointResult,
    VerifyPassedResult,
)
from ._validation import design_result_count


# ============================================================================
# Code selection
# ============================================================================

def get_concrete_code(model) -> str:
    """Get the active concrete frame design code

    Args:
        model: SAP2000 SapModel object

    Returns:
        Code name string
    """
    return required_values("DesignConcrete.GetCode", "design",
                           lambda: model.DesignConcrete.GetCode(''), text)[0]


def set_concrete_code(model, code: Union[ConcreteDesignCode, str]) -> int:
    """Set the concrete frame design code

    Args:
        model: SAP2000 SapModel object
        code: Code enum or code name string

    Returns:
        `0` on success, non-zero on failure
    """
    if isinstance(code, ConcreteDesignCode):
        code_name = CONCRETE_CODE_NAMES.get(code, "ACI 318-14")
    else:
        code_name = code
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignConcrete.SetCode(code_name), context="DesignConcrete.SetCode")
    return com_ret(ret)


# ============================================================================
# Run design
# ============================================================================

def start_concrete_design(model) -> int:
    """Run concrete frame design

    Requires analysis to be run and concrete frame objects in the model.

    Args:
        model: SAP2000 SapModel object

    Returns:
        `0` on success, non-zero on failure
    """
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignConcrete.StartDesign(), context="DesignConcrete.StartDesign")
    return com_ret(ret)


def delete_concrete_results(model) -> int:
    """Delete all concrete frame design results

    Args:
        model: SAP2000 SapModel object

    Returns:
        `0` on success, non-zero on failure
    """
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignConcrete.DeleteResults(), context="DesignConcrete.DeleteResults")
    return com_ret(ret)


def get_concrete_results_available(model) -> bool:
    """Whether concrete frame design results are available

    Args:
        model: SAP2000 SapModel object

    Returns:
        `True` if results are available
    """
    return required_scalar(
        "DesignConcrete.GetResultsAvailable", "DesignConcrete",
        lambda: model.DesignConcrete.GetResultsAvailable(), validate=lambda value: type(value) is bool,
    )


# ============================================================================
# Load combinations
# ============================================================================

def get_concrete_combo_strength(model) -> List[str]:
    """Load combinations used for strength design

    Args:
        model: SAP2000 SapModel object

    Returns:
        List of load combination names
    """
    return required_names("DesignConcrete.GetComboStrength", "design", lambda: model.DesignConcrete.GetComboStrength(0, []))


def set_concrete_combo_strength(model, name: str, selected: bool = True) -> int:
    """Select a load combination for strength design

    Args:
        model: SAP2000 SapModel object
        name: Load combination name
        selected: `True` to select, `False` to deselect

    Returns:
        `0` on success, non-zero on failure
    """
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignConcrete.SetComboStrength(name, selected), context="DesignConcrete.SetComboStrength")
    return com_ret(ret)


def get_concrete_combo_auto_generate(model) -> bool:
    """Whether design combinations are auto-generated

    Args:
        model: SAP2000 SapModel object

    Returns:
        `True` if auto-generated
    """
    return required_values("DesignConcrete.GetComboAutoGenerate", "design",
                           lambda: model.DesignConcrete.GetComboAutoGenerate(False), boolean)[0]


def set_concrete_combo_auto_generate(model, auto_generate: bool = True) -> int:
    """Enable or disable auto-generation of design combinations

    Args:
        model: SAP2000 SapModel object
        auto_generate: `True` to auto-generate

    Returns:
        `0` on success, non-zero on failure
    """
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignConcrete.SetComboAutoGenerate(auto_generate), context="DesignConcrete.SetComboAutoGenerate")
    return com_ret(ret)


# ============================================================================
# DesignGroup
# ============================================================================

def get_concrete_design_group(model) -> List[str]:
    """Groups selected for concrete design

    Args:
        model: SAP2000 SapModel object

    Returns:
        List of group names
    """
    raise NotImplementedError(
        "SAP2000 does not expose concrete design group selection; "
        "use explicit frame groups when querying or assigning design sections."
    )


def set_concrete_design_group(model, name: str, selected: bool = True) -> int:
    """Select or deselect a group for concrete design

    Args:
        model: SAP2000 SapModel object
        name: Group name
        selected: `True` to select, `False` to deselect

    Returns:
        `0` on success, non-zero on failure
    """
    raise NotImplementedError(
        "SAP2000 does not expose concrete design group selection; "
        "use explicit frame groups when querying or assigning design sections."
    )


# ============================================================================
# Design section
# ============================================================================

def get_concrete_design_section(model, name: str) -> str:
    """Get the design section assigned to a frame

    Args:
        model: SAP2000 SapModel object
        name: Frame object name

    Returns:
        Design section name
    """
    return required_values("DesignConcrete.GetDesignSection", name,
                           lambda: model.DesignConcrete.GetDesignSection(name, ''), text)[0]


def set_concrete_design_section(
    model,
    name: str,
    prop_name: str = "",
    last_analysis: bool = False,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """Set the design section for frame objects

    Args:
        model: SAP2000 SapModel object
        name: Object name
        prop_name: Section property name
        last_analysis: Use last analysis section if `True`
        item_type: Object selection mode

    Returns:
        `0` on success, non-zero on failure
    """
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignConcrete.SetDesignSection(name, prop_name, last_analysis, int(item_type)), context="DesignConcrete.SetDesignSection")
    return com_ret(ret)


# ============================================================================
# Overwrites
# ============================================================================

def reset_concrete_overwrites(model) -> int:
    """Reset all concrete design overwrites to defaults

    Args:
        model: SAP2000 SapModel object

    Returns:
        `0` on success, non-zero on failure
    """
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignConcrete.ResetOverwrites(), context="DesignConcrete.ResetOverwrites")
    return com_ret(ret)


# ============================================================================
# Verification
# ============================================================================

def verify_concrete_passed(model) -> VerifyPassedResult:
    """Verify concrete design acceptance

    Args:
        model: SAP2000 SapModel object

    Returns:
        Verification result
    """
    from ._validation import verify_passed
    return verify_passed("DesignConcrete.VerifyPassed", lambda: model.DesignConcrete.VerifyPassed(0, 0, 0, []))


def verify_concrete_sections(model) -> List[str]:
    """Verify analysis vs. design section assignments

    Args:
        model: SAP2000 SapModel object

    Returns:
        Frame names with mismatched sections
    """
    return required_names("DesignConcrete.VerifySections", "design", lambda: model.DesignConcrete.VerifySections(0, []))


# ============================================================================
# Summary results
# ============================================================================

def get_concrete_summary_results_beam(
    model,
    name: str,
    item_type: ItemType = ItemType.OBJECT
) -> List[ConcreteBeamResult]:
    """Get concrete beam summary results

    Args:
        model: SAP2000 SapModel object
        name: Object name, group name, or ignored depending on `item_type`
        item_type: Object selection mode

    Returns:
        List of beam design results
    """
    result = native_read("DesignConcrete.GetSummaryResultsBeam", name, lambda: model.DesignConcrete.GetSummaryResultsBeam(
        name, 0, [], [], [], [], [], [], [], [], [], [], [], [], [], int(item_type)
    ))

    results = []
    num_items = design_result_count(result, context="DesignConcrete.GetSummaryResultsBeam", columns=14, numeric_columns=(2, 4, 6, 8, 10, 12))
    if not num_items or num_items <= 0:
        return results

    frame_names = com_data(result, 1)
    locations = com_data(result, 2)
    top_combos = com_data(result, 3)
    top_areas = com_data(result, 4)
    bot_combos = com_data(result, 5)
    bot_areas = com_data(result, 6)
    vmajor_combos = com_data(result, 7)
    vmajor_areas = com_data(result, 8)
    tl_combos = com_data(result, 9)
    tl_areas = com_data(result, 10)
    tt_combos = com_data(result, 11)
    tt_areas = com_data(result, 12)
    error_summaries = com_data(result, 13)
    warning_summaries = com_data(result, 14)

    for i in range(num_items):
        results.append(ConcreteBeamResult(
            frame_name=frame_names[i],
            location=locations[i],
            top_combo=top_combos[i],
            top_area=top_areas[i],
            bot_combo=bot_combos[i],
            bot_area=bot_areas[i],
            vmajor_combo=vmajor_combos[i],
            vmajor_area=vmajor_areas[i],
            tl_combo=tl_combos[i],
            tl_area=tl_areas[i],
            tt_combo=tt_combos[i],
            tt_area=tt_areas[i],
            error_summary=error_summaries[i],
            warning_summary=warning_summaries[i],
        ))

    return results


def get_concrete_summary_results_column(
    model,
    name: str,
    item_type: ItemType = ItemType.OBJECT
) -> List[ConcreteColumnResult]:
    """Get concrete column summary results

    Args:
        model: SAP2000 SapModel object
        name: Object name, group name, or ignored depending on `item_type`
        item_type: Object selection mode

    Returns:
        List of column design results
    """
    result = native_read("DesignConcrete.GetSummaryResultsColumn", name, lambda: model.DesignConcrete.GetSummaryResultsColumn(
        name, 0, [], [], [], [], [], [], [], [], [], [], [], [], int(item_type)
    ))

    results = []
    num_items = design_result_count(result, context="DesignConcrete.GetSummaryResultsColumn", columns=12, numeric_columns=(2, 3, 5, 6, 8, 10))
    if not num_items or num_items <= 0:
        return results

    frame_names = com_data(result, 1)
    my_options = com_data(result, 2)
    locations = com_data(result, 3)
    pmm_combos = com_data(result, 4)
    pmm_areas = com_data(result, 5)
    pmm_ratios = com_data(result, 6)
    vmajor_combos = com_data(result, 7)
    av_majors = com_data(result, 8)
    vminor_combos = com_data(result, 9)
    av_minors = com_data(result, 10)
    error_summaries = com_data(result, 11)
    warning_summaries = com_data(result, 12)

    for i in range(num_items):
        design_opt = ColumnDesignOption(my_options[i])

        results.append(ConcreteColumnResult(
            frame_name=frame_names[i],
            design_option=design_opt,
            location=locations[i],
            pmm_combo=pmm_combos[i],
            pmm_area=pmm_areas[i],
            pmm_ratio=pmm_ratios[i],
            vmajor_combo=vmajor_combos[i],
            av_major=av_majors[i],
            vminor_combo=vminor_combos[i],
            av_minor=av_minors[i],
            error_summary=error_summaries[i],
            warning_summary=warning_summaries[i],
        ))

    return results


def get_concrete_summary_results_joint(
    model,
    name: str,
    item_type: ItemType = ItemType.OBJECT
) -> List[ConcreteJointResult]:
    """Get concrete joint summary results

    Joint design is supported only for some codes.

    Args:
        model: SAP2000 SapModel object
        name: Object name, group name, or ignored depending on `item_type`
        item_type: Object selection mode

    Returns:
        List of joint design results
    """
    result = native_read("DesignConcrete.GetSummaryResultsJoint", name, lambda: model.DesignConcrete.GetSummaryResultsJoint(
        name, 0, [], [], [], [], [], [], [], [], [], [], [], int(item_type)
    ))

    results = []
    num_items = design_result_count(result, context="DesignConcrete.GetSummaryResultsJoint", columns=11, numeric_columns=(3, 5, 7, 9))
    if not num_items or num_items <= 0:
        return results

    frame_names = com_data(result, 1)
    lc_js_major = com_data(result, 2)
    js_major = com_data(result, 3)
    lc_js_minor = com_data(result, 4)
    js_minor = com_data(result, 5)
    lc_bcc_major = com_data(result, 6)
    bcc_major = com_data(result, 7)
    lc_bcc_minor = com_data(result, 8)
    bcc_minor = com_data(result, 9)
    error_summaries = com_data(result, 10)
    warning_summaries = com_data(result, 11)

    for i in range(num_items):
        results.append(ConcreteJointResult(
            frame_name=frame_names[i],
            js_ratio_major_combo=lc_js_major[i],
            js_ratio_major=js_major[i],
            js_ratio_minor_combo=lc_js_minor[i],
            js_ratio_minor=js_minor[i],
            bcc_ratio_major_combo=lc_bcc_major[i],
            bcc_ratio_major=bcc_major[i],
            bcc_ratio_minor_combo=lc_bcc_minor[i],
            bcc_ratio_minor=bcc_minor[i],
            error_summary=error_summaries[i],
            warning_summary=warning_summaries[i],
        ))

    return results
