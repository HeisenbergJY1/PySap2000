# -*- coding: utf-8 -*-
"""
frame_results.py - Frame result helpers.

Wraps frame-result functions from the SAP2000 Results API.

SAP2000 API:
- `Results.FrameForce` - frame internal forces
- `Results.FrameJointForce` - frame joint forces
"""

from ._validation import result_count
from typing import Dict, List, Optional, Sequence
from .enums import ItemTypeElm
from .metadata import capture_result_metadata
from .data_classes import (
    FrameEnvelopeDiagnosticResult,
    FrameForceExtremeResult,
    FrameForceResult,
    FrameJointForceResult,
)
from .setup import result_output_selection
from PySap2000.loading import (
    ComboCaseItem,
    ComboCaseType,
    ComboType,
    get_combo_case_items,
    get_combo_name_list,
    get_combo_type,
)
from PySap2000.com_helper import com_data


FRAME_FORCE_COMPONENTS = ("p", "v2", "v3", "t", "m2", "m3")
FRAME_FORCE_EXTREMES = ("max", "min", "abs_max")


def get_frame_force(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[FrameForceResult]:
    """
    Get internal force results for frame elements.
    
    Args:
        model: SAP2000 SapModel object
        name: Line object name, line element name, or group name
        item_type: Element scope
            - `OBJECT_ELM`: elements associated with the specified object
            - `ELEMENT`: the specified element
            - `GROUP_ELM`: all elements in the group
            - `SELECTION_ELM`: all selected elements, ignoring `name`
            
    Returns:
        List of `FrameForceResult`.
        
    Example:
        # Get internal forces for a single frame object
        results = get_frame_force(model, "1", ItemTypeElm.OBJECT_ELM)
        for r in results:
            print(f"Station: {r.obj_sta}, P={r.p}, V2={r.v2}, M3={r.m3}")
        
        # Get internal forces for all frame objects
        results = get_frame_force(model, "ALL", ItemTypeElm.GROUP_ELM)
    """
    metadata = capture_result_metadata(model, "Results.FrameForce")
    result = model.Results.FrameForce(
        name, int(item_type),
        0, [], [], [], [], [], [], [],
        [], [], [], [], [], []
    )
    
    num = result_count(result, context="Results.FrameForce", array_indices=range(1, 14), numeric_indices=(2, 4, *range(7, 14)))
    
    if num > 0:
        obj = com_data(result, 1)
        obj_sta = com_data(result, 2)
        elm = com_data(result, 3)
        elm_sta = com_data(result, 4)
        load_case = com_data(result, 5)
        step_type = com_data(result, 6)
        step_num = com_data(result, 7)
        p = com_data(result, 8)
        v2 = com_data(result, 9)
        v3 = com_data(result, 10)
        t = com_data(result, 11)
        m2 = com_data(result, 12)
        m3 = com_data(result, 13)
        
        return [
            FrameForceResult(
                metadata=metadata,
                obj=obj[i] if obj else "",
                obj_sta=obj_sta[i] if obj_sta else 0.0,
                elm=elm[i] if elm else "",
                elm_sta=elm_sta[i] if elm_sta else 0.0,
                load_case=load_case[i] if load_case else "",
                step_type=(step_type[i] or "") if step_type else "",
                step_num=step_num[i] if step_num else 0.0,
                p=p[i] if p else 0.0,
                v2=v2[i] if v2 else 0.0,
                v3=v3[i] if v3 else 0.0,
                t=t[i] if t else 0.0,
                m2=m2[i] if m2 else 0.0,
                m3=m3[i] if m3 else 0.0,
            )
            for i in range(num)
        ]
    return []


def get_frame_joint_force(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[FrameJointForceResult]:
    """
    Get joint force results for frame elements.
    
    Args:
        model: SAP2000 SapModel object
        name: Line object name, line element name, or group name
        item_type: Element scope
            
    Returns:
        List of `FrameJointForceResult`.
    """
    result = model.Results.FrameJointForce(
        name, int(item_type),
        0, [], [], [], [], [], [],
        [], [], [], [], [], []
    )
    
    from ._validation import result_count
    num = result_count(result, context="Results.FrameJointForce", array_indices=(1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12))
    
    if num > 0:
        obj = com_data(result, 1)
        elm = com_data(result, 2)
        point_elm = com_data(result, 3)
        load_case = com_data(result, 4)
        step_type = com_data(result, 5)
        step_num = com_data(result, 6)
        f1 = com_data(result, 7)
        f2 = com_data(result, 8)
        f3 = com_data(result, 9)
        m1 = com_data(result, 10)
        m2 = com_data(result, 11)
        m3 = com_data(result, 12)
        
        return [
            FrameJointForceResult(
                obj=obj[i] if obj else "",
                elm=elm[i] if elm else "",
                point_elm=point_elm[i] if point_elm else "",
                load_case=load_case[i] if load_case else "",
                step_type=(step_type[i] or "") if step_type else "",
                step_num=step_num[i] if step_num else 0.0,
                f1=f1[i] if f1 else 0.0,
                f2=f2[i] if f2 else 0.0,
                f3=f3[i] if f3 else 0.0,
                m1=m1[i] if m1 else 0.0,
                m2=m2[i] if m2 else 0.0,
                m3=m3[i] if m3 else 0.0,
            )
            for i in range(num)
        ]
    return []


def _validate_frame_force_components(components: Sequence[str]) -> List[str]:
    normalized = [component.lower() for component in components]
    invalid = [component for component in normalized if component not in FRAME_FORCE_COMPONENTS]
    if invalid:
        raise ValueError(
            "Unsupported frame force component(s): "
            + ", ".join(invalid)
            + f". Expected one of: {', '.join(FRAME_FORCE_COMPONENTS)}"
        )
    return normalized


def summarize_frame_force_extremes(
    rows: Sequence[FrameForceResult],
    components: Sequence[str] = FRAME_FORCE_COMPONENTS,
) -> Dict[str, Dict[str, FrameForceExtremeResult]]:
    """
    Summarize max/min/absolute-max values from frame-force result rows.

    The `abs_max` result preserves the signed value from the controlling row.
    """
    checked_components = _validate_frame_force_components(components)
    if not rows:
        return {}

    summary: Dict[str, Dict[str, FrameForceExtremeResult]] = {}
    for component in checked_components:
        max_row = max(rows, key=lambda row: getattr(row, component))
        min_row = min(rows, key=lambda row: getattr(row, component))
        abs_row = max(rows, key=lambda row: abs(getattr(row, component)))

        summary[component] = {
            "max": FrameForceExtremeResult(
                component=component,
                extreme="max",
                value=getattr(max_row, component),
                result=max_row,
            ),
            "min": FrameForceExtremeResult(
                component=component,
                extreme="min",
                value=getattr(min_row, component),
                result=min_row,
            ),
            "abs_max": FrameForceExtremeResult(
                component=component,
                extreme="abs_max",
                value=getattr(abs_row, component),
                result=abs_row,
            ),
        }
    return summary


def get_frame_force_extremes(
    model,
    name: str,
    load_cases: Optional[List[str]] = None,
    load_combos: Optional[List[str]] = None,
    components: Sequence[str] = FRAME_FORCE_COMPONENTS,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM,
    combo_option: Optional[int] = 1,
) -> Dict[str, Dict[str, FrameForceExtremeResult]]:
    """
    Get controlling frame-force extremes for selected cases/combinations.

    Args:
        model: SAP2000 SapModel object
        name: Frame object/element/group name
        load_cases: Load cases to select for output
        load_combos: Load combinations to select for output
        components: Components to summarize (`p`, `v2`, `v3`, `t`, `m2`, `m3`)
        item_type: Result query scope
        combo_option: Optional multi-valued combo option; `1` means envelopes
    """
    with result_output_selection(
        model,
        load_cases=load_cases,
        load_combos=load_combos,
        multi_valued_combo_option=combo_option,
    ):
        rows = get_frame_force(model, name, item_type)
    return summarize_frame_force_extremes(rows, components=components)


def get_frame_axial_extremes(
    model,
    name: str,
    load_cases: Optional[List[str]] = None,
    load_combos: Optional[List[str]] = None,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM,
    combo_option: Optional[int] = 1,
) -> Dict[str, Dict[str, FrameForceExtremeResult]]:
    """
    Get axial-force (`p`) max/min/absolute-max extremes for a frame.
    """
    return get_frame_force_extremes(
        model,
        name,
        load_cases=load_cases,
        load_combos=load_combos,
        components=("p",),
        item_type=item_type,
        combo_option=combo_option,
    )


def get_frame_force_envelope(
    model,
    name: str,
    envelope_combo: str,
    components: Sequence[str] = FRAME_FORCE_COMPONENTS,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM,
    combo_option: Optional[int] = 1,
) -> Dict[str, Dict[str, FrameForceExtremeResult]]:
    """
    Get frame-force extremes for one envelope response combination.
    """
    return get_frame_force_extremes(
        model,
        name,
        load_combos=[envelope_combo],
        components=components,
        item_type=item_type,
        combo_option=combo_option,
    )


def _combo_includes_member(items: Sequence[ComboCaseItem], member_combo: str) -> List[ComboCaseItem]:
    return [
        item for item in items
        if item.case_type == ComboCaseType.LOAD_COMBO and item.case_name == member_combo
    ]


def _extreme_is_covered(
    envelope: FrameForceExtremeResult,
    member: FrameForceExtremeResult,
    tolerance: float,
) -> bool:
    if member.extreme == "max":
        return envelope.value + tolerance >= member.value
    if member.extreme == "min":
        return envelope.value - tolerance <= member.value
    if member.extreme == "abs_max":
        return abs(envelope.value) + tolerance >= abs(member.value)
    return True


def diagnose_frame_envelope(
    model,
    name: str,
    envelope_combo: str,
    member_combo: str,
    components: Sequence[str] = ("p",),
    tolerance: float = 1e-6,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM,
    combo_option: Optional[int] = 1,
) -> FrameEnvelopeDiagnosticResult:
    """
    Diagnose whether an envelope combo covers a member combo for frame forces.
    """
    checked_components = _validate_frame_force_components(components)
    issues: List[str] = []
    combo_names = get_combo_name_list(model)

    envelope_exists = envelope_combo in combo_names
    member_exists = member_combo in combo_names

    if not envelope_exists:
        issues.append(f"Envelope combo {envelope_combo} does not exist.")
    if not member_exists:
        issues.append(f"Member combo {member_combo} does not exist.")

    envelope_items: List[ComboCaseItem] = []
    if envelope_exists:
        combo_type = get_combo_type(model, envelope_combo)
        if combo_type != ComboType.ENVELOPE:
            issues.append(f"Envelope combo {envelope_combo} is {combo_type.name}, not ENVELOPE.")
        envelope_items = get_combo_case_items(model, envelope_combo)

    matching_items = _combo_includes_member(envelope_items, member_combo)
    if envelope_exists and member_exists and not matching_items:
        issues.append(f"Envelope combo {envelope_combo} does not include member combo {member_combo}.")

    for item in matching_items:
        if abs(item.scale_factor - 1.0) > tolerance:
            issues.append(
                f"Envelope combo {envelope_combo} includes {member_combo} "
                f"with scale factor {item.scale_factor:g}, not 1.0."
            )

    envelope_extremes = (
        get_frame_force_extremes(
            model,
            name,
            load_combos=[envelope_combo],
            components=checked_components,
            item_type=item_type,
            combo_option=combo_option,
        )
        if envelope_exists else {}
    )
    member_extremes = (
        get_frame_force_extremes(
            model,
            name,
            load_combos=[member_combo],
            components=checked_components,
            item_type=item_type,
            combo_option=combo_option,
        )
        if member_exists else {}
    )

    if envelope_exists and not envelope_extremes:
        issues.append(f"No frame force results returned for envelope combo {envelope_combo}.")
    if member_exists and not member_extremes:
        issues.append(f"No frame force results returned for member combo {member_combo}.")

    for component in checked_components:
        envelope_component = envelope_extremes.get(component, {})
        member_component = member_extremes.get(component, {})
        for extreme in FRAME_FORCE_EXTREMES:
            envelope_extreme = envelope_component.get(extreme)
            member_extreme = member_component.get(extreme)
            if envelope_extreme is None or member_extreme is None:
                continue
            if not _extreme_is_covered(envelope_extreme, member_extreme, tolerance):
                issues.append(
                    f"Envelope combo {envelope_combo} does not cover {member_combo} "
                    f"{component} {extreme}: envelope={envelope_extreme.value:g}, "
                    f"member={member_extreme.value:g}."
                )

    return FrameEnvelopeDiagnosticResult(
        frame=name,
        envelope_combo=envelope_combo,
        member_combo=member_combo,
        issues=issues,
        envelope_extremes=envelope_extremes,
        member_extremes=member_extremes,
    )


class FrameResults:
    """
    Engineering-oriented frame result helper.

    This class is a thin convenience layer over the module-level functions in
    this file. It does not duplicate COM parsing logic.
    """

    def __init__(self, model):
        self._model = model

    def forces(
        self,
        name: str,
        item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM,
    ) -> List[FrameForceResult]:
        """Get raw frame internal force result rows."""
        return get_frame_force(self._model, name, item_type)

    def joint_forces(
        self,
        name: str,
        item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM,
    ) -> List[FrameJointForceResult]:
        """Get raw frame joint force result rows."""
        return get_frame_joint_force(self._model, name, item_type)

    def force_extremes(
        self,
        name: str,
        load_cases: Optional[List[str]] = None,
        load_combos: Optional[List[str]] = None,
        components: Sequence[str] = FRAME_FORCE_COMPONENTS,
        item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM,
        combo_option: Optional[int] = 1,
    ) -> Dict[str, Dict[str, FrameForceExtremeResult]]:
        """Get controlling frame-force extremes for selected output."""
        return get_frame_force_extremes(
            self._model,
            name,
            load_cases=load_cases,
            load_combos=load_combos,
            components=components,
            item_type=item_type,
            combo_option=combo_option,
        )

    def axial_extremes(
        self,
        name: str,
        load_cases: Optional[List[str]] = None,
        load_combos: Optional[List[str]] = None,
        item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM,
        combo_option: Optional[int] = 1,
    ) -> Dict[str, Dict[str, FrameForceExtremeResult]]:
        """Get axial-force (`p`) extremes for selected output."""
        return get_frame_axial_extremes(
            self._model,
            name,
            load_cases=load_cases,
            load_combos=load_combos,
            item_type=item_type,
            combo_option=combo_option,
        )

    def force_envelope(
        self,
        name: str,
        envelope_combo: str,
        components: Sequence[str] = FRAME_FORCE_COMPONENTS,
        item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM,
        combo_option: Optional[int] = 1,
    ) -> Dict[str, Dict[str, FrameForceExtremeResult]]:
        """Get frame-force extremes for one envelope combo."""
        return get_frame_force_envelope(
            self._model,
            name,
            envelope_combo,
            components=components,
            item_type=item_type,
            combo_option=combo_option,
        )

    def diagnose_envelope(
        self,
        name: str,
        envelope_combo: str,
        member_combo: str,
        components: Sequence[str] = ("p",),
        tolerance: float = 1e-6,
        item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM,
        combo_option: Optional[int] = 1,
    ) -> FrameEnvelopeDiagnosticResult:
        """Diagnose whether an envelope combo covers a member combo."""
        return diagnose_frame_envelope(
            self._model,
            name,
            envelope_combo,
            member_combo,
            components=components,
            tolerance=tolerance,
            item_type=item_type,
            combo_option=combo_option,
        )
