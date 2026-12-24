# -*- coding: utf-8 -*-
"""
modal_results.py - Modal analysis result helpers.

Wraps modal-analysis result functions from the SAP2000 Results API.

SAP2000 API:
- `Results.ModalPeriod` - modal periods
- `Results.ModeShape` - mode shapes
- `Results.ModalParticipatingMassRatios` - modal participating mass ratios
- `Results.ModalLoadParticipationRatios` - modal load participation ratios
- `Results.ModalParticipationFactors` - modal participation factors
"""

from typing import List
from .enums import ItemTypeElm
from .data_classes import (
    ModalPeriodResult, ModeShapeResult, ModalMassRatioResult,
    ModalLoadParticipationRatioResult, ModalParticipationFactorResult,
)
from PySap2000.com_helper import com_data, native_read, native_return_code, valid_columns, valid_name, valid_numbers


def get_modal_period(model) -> List[ModalPeriodResult]:
    """
    Get modal period results.

    Returns period, frequency, and eigenvalue data for all selected modal cases.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        List of `ModalPeriodResult`.
        
    Example:
        from results import deselect_all_cases_and_combos, set_case_selected_for_output
        
        deselect_all_cases_and_combos(model)
        set_case_selected_for_output(model, "MODAL")
        
        results = get_modal_period(model)
        for r in results:
            print(f"Mode {int(r.step_num)}: T={r.period:.3f}s, f={r.frequency:.3f}Hz")
    """
    result = native_read("Results.ModalPeriod", "results", lambda: model.Results.ModalPeriod(
        0, [], [], [],
        [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.ModalPeriod", array_indices=range(1, 8),
        string_indices=(1, 2), step_type_index=2,
    )
    
    if num > 0:
        load_case = com_data(result, 1)
        step_type = com_data(result, 2)
        step_num = com_data(result, 3)
        period = com_data(result, 4)
        frequency = com_data(result, 5)
        circ_freq = com_data(result, 6)
        eigenvalue = com_data(result, 7)
        
        return [
            ModalPeriodResult(
                load_case=load_case[i],
                step_type=step_type[i] or "",
                step_num=step_num[i],
                period=period[i],
                frequency=frequency[i],
                circ_freq=circ_freq[i],
                eigenvalue=eigenvalue[i],
            )
            for i in range(num)
        ]
    return []


def _without_mode_padding(model, raw):
    """SAP 26.3 allocates all modes for restricted ModeShape queries.

    Accept only the observed null/zero suffix after a complete selected range for
    each reported case and element. Otherwise leave strict validation in charge.
    """
    if (not isinstance(raw, (tuple, list)) or len(raw) != 13 or native_return_code(raw) != 0
            or not valid_columns(raw[0], *raw[1:-1]) or not raw[0] or raw[2][-1] is not None):
        return raw
    size = raw[0]
    while size and raw[2][size - 1] is None:
        if (any(col[size - 1] is not None for col in raw[1:5])
                or any(not valid_numbers(col[size - 1]) or col[size - 1] != 0 for col in raw[5:12])):
            return raw
        size -= 1
    if not size:
        return raw

    from .setup import get_mode_shape_range
    start, end, all_modes = get_mode_shape_range(model)
    if all_modes:
        return raw
    expected = end - start + 1
    observed = {}
    for i in range(size):
        elm, case, tag, step = (col[i] for col in raw[2:6])
        if (not valid_name(elm) or not valid_name(case) or tag != "Mode"
                or not valid_numbers(step) or not start <= step <= end or step != int(step)):
            return raw
        observed.setdefault((case, elm), set()).add(step)
    if size != len(observed) * expected or any(len(v) != expected for v in observed.values()):
        return raw
    return (size, *(column[:size] for column in raw[1:-1]), raw[-1])


def get_mode_shape(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.GROUP_ELM
) -> List[ModeShapeResult]:
    """
    Get mode shape results.
    
    Args:
        model: SAP2000 SapModel object
        name: Point object name, point element name, or group name
        item_type: Element scope
            
    Returns:
        List of `ModeShapeResult`.
        
    Example:
        from results import deselect_all_cases_and_combos, set_case_selected_for_output
        
        deselect_all_cases_and_combos(model)
        set_case_selected_for_output(model, "MODAL")
        
        # Get mode shapes for all points
        results = get_mode_shape(model, "ALL", ItemTypeElm.GROUP_ELM)
    """
    result = native_read("Results.ModeShape", name, lambda: model.Results.ModeShape(
        name, int(item_type),
        0, [], [], [], [], [],
        [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    result = _without_mode_padding(model, result)
    num = result_count(
        result, context="Results.ModeShape", array_indices=range(1, 12),
        string_indices=(1, 2, 3, 4), step_type_index=4, joint_identity=True,
    )
    
    if num > 0:
        obj = com_data(result, 1)
        elm = com_data(result, 2)
        load_case = com_data(result, 3)
        step_type = com_data(result, 4)
        step_num = com_data(result, 5)
        u1 = com_data(result, 6)
        u2 = com_data(result, 7)
        u3 = com_data(result, 8)
        r1 = com_data(result, 9)
        r2 = com_data(result, 10)
        r3 = com_data(result, 11)
        
        return [
            ModeShapeResult(
                obj=obj[i] or "",
                elm=elm[i],
                load_case=load_case[i],
                step_type=step_type[i] or "",
                step_num=step_num[i],
                u1=u1[i],
                u2=u2[i],
                u3=u3[i],
                r1=r1[i],
                r2=r2[i],
                r3=r3[i],
            )
            for i in range(num)
        ]
    return []


def get_modal_participating_mass_ratios(model) -> List[ModalMassRatioResult]:
    """
    Get modal participating mass ratios.

    Returns participating mass ratios and cumulative ratios for each mode.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        List of `ModalMassRatioResult`.
        
    Example:
        results = get_modal_participating_mass_ratios(model)
        for r in results:
            print(f"Mode {int(r.step_num)}: "
                  f"Ux={r.ux:.2%}, Uy={r.uy:.2%}, Uz={r.uz:.2%}, "
                  f"SumUx={r.sum_ux:.2%}")
    """
    result = native_read("Results.ModalParticipatingMassRatios", "results", lambda: model.Results.ModalParticipatingMassRatios(
        0, [], [], [],
        [],
        [], [], [], [], [], [],
        [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.ModalParticipatingMassRatios", array_indices=range(1, 17),
        string_indices=(1, 2), step_type_index=2,
    )
    
    if num > 0:
        load_case = com_data(result, 1)
        step_type = com_data(result, 2)
        step_num = com_data(result, 3)
        period = com_data(result, 4)
        ux = com_data(result, 5)
        uy = com_data(result, 6)
        uz = com_data(result, 7)
        sum_ux = com_data(result, 8)
        sum_uy = com_data(result, 9)
        sum_uz = com_data(result, 10)
        rx = com_data(result, 11)
        ry = com_data(result, 12)
        rz = com_data(result, 13)
        sum_rx = com_data(result, 14)
        sum_ry = com_data(result, 15)
        sum_rz = com_data(result, 16)
        
        return [
            ModalMassRatioResult(
                load_case=load_case[i],
                step_type=step_type[i] or "",
                step_num=step_num[i],
                period=period[i],
                ux=ux[i],
                uy=uy[i],
                uz=uz[i],
                sum_ux=sum_ux[i],
                sum_uy=sum_uy[i],
                sum_uz=sum_uz[i],
                rx=rx[i],
                ry=ry[i],
                rz=rz[i],
                sum_rx=sum_rx[i],
                sum_ry=sum_ry[i],
                sum_rz=sum_rz[i],
            )
            for i in range(num)
        ]
    return []


def get_modal_load_participation_ratios(model) -> List[ModalLoadParticipationRatioResult]:
    """
    Get modal load participation ratios.

    Returns static and dynamic participation ratios for each load pattern.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        List of `ModalLoadParticipationRatioResult`.
    """
    result = native_read("Results.ModalLoadParticipationRatios", "results", lambda: model.Results.ModalLoadParticipationRatios(
        0, [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.ModalLoadParticipationRatios", array_indices=range(1, 6),
        string_indices=(1, 2, 3),
    )
    
    if num > 0:
        load_case = com_data(result, 1)
        item_type = com_data(result, 2)
        item = com_data(result, 3)
        stat = com_data(result, 4)
        dyn = com_data(result, 5)
        
        return [
            ModalLoadParticipationRatioResult(
                load_case=load_case[i],
                item_type=item_type[i],
                item=item[i],
                stat=stat[i],
                dyn=dyn[i],
            )
            for i in range(num)
        ]
    return []


def get_modal_participation_factors(model) -> List[ModalParticipationFactorResult]:
    """
    Get modal participation factors.

    Returns participation factors, modal mass, and modal stiffness for each mode.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        List of `ModalParticipationFactorResult`.
    """
    result = native_read("Results.ModalParticipationFactors", "results", lambda: model.Results.ModalParticipationFactors(
        0, [], [], [],
        [],
        [], [], [], [], [], [],
        [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.ModalParticipationFactors", array_indices=range(1, 13),
        string_indices=(1, 2), step_type_index=2,
    )
    
    if num > 0:
        load_case = com_data(result, 1)
        step_type = com_data(result, 2)
        step_num = com_data(result, 3)
        period = com_data(result, 4)
        ux = com_data(result, 5)
        uy = com_data(result, 6)
        uz = com_data(result, 7)
        rx = com_data(result, 8)
        ry = com_data(result, 9)
        rz = com_data(result, 10)
        modal_mass = com_data(result, 11)
        modal_stiff = com_data(result, 12)
        
        return [
            ModalParticipationFactorResult(
                load_case=load_case[i],
                step_type=step_type[i] or "",
                step_num=step_num[i],
                period=period[i],
                ux=ux[i],
                uy=uy[i],
                uz=uz[i],
                rx=rx[i],
                ry=ry[i],
                rz=rz[i],
                modal_mass=modal_mass[i],
                modal_stiff=modal_stiff[i],
            )
            for i in range(num)
        ]
    return []
