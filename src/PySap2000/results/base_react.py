# -*- coding: utf-8 -*-
"""
base_react.py - Base reaction result helpers.

Wraps base reaction functions from the SAP2000 Results API.

SAP2000 API:
- `Results.BaseReact` - base reactions
"""

from ._validation import result_count
from typing import List
from .data_classes import BaseReactResult
from PySap2000.com_helper import com_data, native_read


def get_base_react(model) -> List[BaseReactResult]:
    """
    Get base reactions for the structure.

    Returns the total base reactions for all selected cases and combinations.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        List of `BaseReactResult`.
        
    Example:
        from results import deselect_all_cases_and_combos, set_case_selected_for_output
        
        deselect_all_cases_and_combos(model)
        set_case_selected_for_output(model, "DEAD")
        
        results = get_base_react(model)
        for r in results:
            print(f"{r.load_case}: Fx={r.fx}, Fy={r.fy}, Fz={r.fz}")
    """
    result = native_read("Results.BaseReact", "results", lambda: model.Results.BaseReact(
        0, [], [], [],
        [], [], [], [], [], [],
        0.0, 0.0, 0.0
    ))
    
    num = result_count(
        result, context="Results.BaseReact", array_indices=(1, 2, 3, 4, 5, 6, 7, 8, 9),
        string_indices=(1, 2), scalar_indices=(10, 11, 12), step_type_index=2,
    )
    
    if num > 0:
        load_case = com_data(result, 1)
        step_type = com_data(result, 2)
        step_num = com_data(result, 3)
        fx = com_data(result, 4)
        fy = com_data(result, 5)
        fz = com_data(result, 6)
        mx = com_data(result, 7)
        my = com_data(result, 8)
        mz = com_data(result, 9)
        gx = com_data(result, 10)
        gy = com_data(result, 11)
        gz = com_data(result, 12)
        
        return [
            BaseReactResult(
                load_case=load_case[i],
                step_type=step_type[i] or "",
                step_num=step_num[i],
                fx=fx[i],
                fy=fy[i],
                fz=fz[i],
                mx=mx[i],
                my=my[i],
                mz=mz[i],
                gx=gx,
                gy=gy,
                gz=gz,
            )
            for i in range(num)
        ]
    return []
