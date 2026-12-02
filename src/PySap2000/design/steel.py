# -*- coding: utf-8 -*-
"""
design/steel.py - Steel design helpers

Python wrapper for the SAP2000 `DesignSteel` API.
"""

from PySap2000._mutation import invalidate_table_metadata

from PySap2000.com_helper import com_data, com_ret

from typing import Callable, List, Optional, Union

from .enums import SteelDesignCode, RatioType, ItemType, STEEL_CODE_NAMES, STEEL_CODE_FROM_NAME
from .data_classes import SteelSummaryResult, VerifyPassedResult
from ._validation import design_result_count


def get_steel_code(model) -> str:
    """Get the active steel design code
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        Code name string
    """
    result = model.DesignSteel.GetCode("")
    return com_data(result, 0, "")


def set_steel_code(model, code: Union[SteelDesignCode, str]) -> int:
    """Set the steel design code
    
    Args:
        model: SAP2000 SapModel object
        code: Code enum or code name string
        
    Returns:
        `0` on success, non-zero on failure
    """
    if isinstance(code, SteelDesignCode):
        code_name = STEEL_CODE_NAMES.get(code, "AISC 360-10")
    else:
        code_name = code
    
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignSteel.SetCode(code_name), context="DesignSteel.SetCode")
    return com_ret(ret)


def start_steel_design(model) -> int:
    """Run steel design
    
    Requires analysis to be run and steel frame objects in the model.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        `0` on success, non-zero on failure
    """
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignSteel.StartDesign(), context="DesignSteel.StartDesign")
    return com_ret(ret)


def start_steel_design_with_heartbeat(
    model,
    *,
    interval_seconds: float = 5.0,
    heartbeat: Union[Callable[[float], None], None] = None,
) -> int:
    """Run steel design while reporting elapsed time from a non-COM thread.

    The heartbeat callback receives only elapsed seconds. It must not call
    SAP2000 or touch COM objects.
    """
    from PySap2000.utils.long_task import run_with_heartbeat

    return run_with_heartbeat(
        lambda: start_steel_design(model),
        interval_seconds=interval_seconds,
        heartbeat=heartbeat,
    )


def delete_steel_results(model) -> int:
    """Delete all steel design results
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        `0` on success, non-zero on failure
    """
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignSteel.DeleteResults(), context="DesignSteel.DeleteResults")
    return com_ret(ret)


def get_steel_results_available(model) -> bool:
    """Whether steel design results are available
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        `True` if results are available
    """
    result = model.DesignSteel.GetResultsAvailable()
    return bool(com_data(result, 0, result))


def get_steel_summary_results(
    model,
    name: str,
    item_type: ItemType = ItemType.OBJECT
) -> List[SteelSummaryResult]:
    """Get steel design summary results
    
    Args:
        model: SAP2000 SapModel object
        name: Object name, group name, or ignored depending on `item_type`
        item_type: Object selection mode
        
    Returns:
        List of design results
    """
    result = model.DesignSteel.GetSummaryResults(
        name, 0, [], [], [], [], [], [], [], int(item_type)
    )
    
    results = []
    num_items = design_result_count(result, context="DesignSteel.GetSummaryResults", columns=7, numeric_columns=(2, 3, 4))
    if num_items and num_items > 0:
        frame_names = com_data(result, 1) or []
        ratios = com_data(result, 2) or []
        ratio_types = com_data(result, 3) or []
        locations = com_data(result, 4) or []
        combo_names = com_data(result, 5) or []
        error_summaries = com_data(result, 6) or []
        warning_summaries = com_data(result, 7) or []
        
        for i in range(num_items):
            # Coerce `ratio_type`; default to NONE if unknown
            try:
                ratio_type_val = ratio_types[i]
                ratio_type = RatioType(ratio_type_val)
            except ValueError:
                ratio_type = RatioType.NONE
            
            results.append(SteelSummaryResult(
                frame_name=frame_names[i],
                ratio=ratios[i],
                ratio_type=ratio_type,
                location=locations[i],
                combo_name=combo_names[i],
                error_summary=error_summaries[i],
                warning_summary=warning_summaries[i],
            ))
    
    return results


def get_steel_design_group(model) -> List[str]:
    """Groups selected for steel design
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        List of group names
    """
    result = model.DesignSteel.GetGroup(0, [])
    names = com_data(result, 1)
    if names:
        return list(names)
    return []


def set_steel_design_group(model, name: str, selected: bool = True) -> int:
    """Select or deselect a group for steel design
    
    Args:
        model: SAP2000 SapModel object
        name: Group name
        selected: `True` to select, `False` to deselect
        
    Returns:
        `0` on success, non-zero on failure
    """
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignSteel.SetGroup(name, selected), context="DesignSteel.SetGroup")
    return com_ret(ret)


def get_steel_design_section(model, name: str) -> str:
    """Get the design section assigned to a frame
    
    Args:
        model: SAP2000 SapModel object
        name: Frame object name
        
    Returns:
        Design section name
    """
    result = model.DesignSteel.GetDesignSection(name, "")
    return com_data(result, 0, "")


def set_steel_design_section(
    model,
    name: str,
    prop_name: str = "",
    last_analysis: bool = False,
    item_type: ItemType = ItemType.OBJECT
) -> int:
    """Set the design section for frame objects
    
    Args:
        model: SAP2000 SapModel object
        name: Object name, group name, or ignored depending on `item_type`
        prop_name: Section name when `last_analysis=False`
        last_analysis: Use last analysis section if `True`, else use `prop_name`
        item_type: Object selection mode
        
    Returns:
        `0` on success, non-zero on failure
    """
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignSteel.SetDesignSection(name, prop_name, last_analysis, int(item_type)), context="DesignSteel.SetDesignSection")
    return com_ret(ret)


def get_steel_combo_strength(model) -> List[str]:
    """Load combinations used for strength design
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        List of load combination names
    """
    result = model.DesignSteel.GetComboStrength(0, [])
    names = com_data(result, 1)
    if names:
        return list(names)
    return []


def set_steel_combo_strength(model, name: str, selected: bool = True) -> int:
    """Select a load combination for strength design
    
    Args:
        model: SAP2000 SapModel object
        name: Load combination name
        selected: `True` to select, `False` to deselect
        
    Returns:
        `0` on success, non-zero on failure
    """
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignSteel.SetComboStrength(name, selected), context="DesignSteel.SetComboStrength")
    return com_ret(ret)


def get_steel_combo_deflection(model) -> List[str]:
    """Load combinations used for deflection design
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        List of load combination names
    """
    result = model.DesignSteel.GetComboDeflection(0, [])
    names = com_data(result, 1)
    if names:
        return list(names)
    return []


def set_steel_combo_deflection(model, name: str, selected: bool = True) -> int:
    """Select a load combination for deflection design
    
    Args:
        model: SAP2000 SapModel object
        name: Load combination name
        selected: `True` to select, `False` to deselect
        
    Returns:
        `0` on success, non-zero on failure
    """
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignSteel.SetComboDeflection(name, selected), context="DesignSteel.SetComboDeflection")
    return com_ret(ret)


def get_steel_combo_auto_generate(model) -> bool:
    """Whether design combinations are auto-generated

    Args:
        model: SAP2000 SapModel object

    Returns:
        `True` if auto-generated
    """
    result = model.DesignSteel.GetComboAutoGenerate(False)
    return bool(com_data(result, 0, False))


def set_steel_combo_auto_generate(model, auto_generate: bool = True) -> int:
    """Enable or disable auto-generation of design combinations

    Args:
        model: SAP2000 SapModel object
        auto_generate: `True` to auto-generate

    Returns:
        `0` on success, non-zero on failure
    """
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignSteel.SetComboAutoGenerate(auto_generate), context="DesignSteel.SetComboAutoGenerate")
    return com_ret(ret)


def set_steel_auto_select_null(model, name: str, item_type: ItemType = ItemType.OBJECT) -> int:
    """Clear auto-select section (set to None)

    Args:
        model: SAP2000 SapModel object
        name: Object name
        item_type: Object selection mode

    Returns:
        `0` on success, non-zero on failure
    """
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignSteel.SetAutoSelectNull(name, int(item_type)), context="DesignSteel.SetAutoSelectNull")
    return com_ret(ret)


def reset_steel_overwrites(model) -> int:
    """Reset all steel design overwrites to defaults
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        `0` on success, non-zero on failure
    """
    invalidate_table_metadata(model)
    ret = com_ret(model.DesignSteel.ResetOverwrites(), context="DesignSteel.ResetOverwrites")
    return com_ret(ret)


def verify_steel_passed(model) -> VerifyPassedResult:
    """Verify steel design acceptance
    
    Frames that failed design checks or are not yet checked.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        Verification result
    """
    result = model.DesignSteel.VerifyPassed(0, 0, 0, [])
    
    total_count = com_data(result, 0, 0)
    failed_count = com_data(result, 1, 0)
    unchecked_count = com_data(result, 2, 0)
    names = com_data(result, 3) or []
    
    if total_count is not None:
        return VerifyPassedResult(
            total_count=total_count,
            failed_count=failed_count,
            unchecked_count=unchecked_count,
            frame_names=list(names) if names else [],
        )
    
    return VerifyPassedResult(0, 0, 0, [])


def verify_steel_sections(model) -> List[str]:
    """Verify analysis vs. design section assignments
    
    Frames whose analysis section differs from the design section.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        Frame names with mismatched sections
    """
    result = model.DesignSteel.VerifySections(0, [])
    
    names = com_data(result, 1)
    if names:
        return list(names)
    return []
