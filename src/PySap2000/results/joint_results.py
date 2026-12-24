# -*- coding: utf-8 -*-
"""
joint_results.py - Joint result helpers.

Wraps joint-result functions from the SAP2000 Results API.

SAP2000 API:
- `Results.JointDispl` - joint displacements
- `Results.JointDisplAbs` - absolute joint displacements
- `Results.JointReact` - joint reactions
- `Results.JointAcc` - joint accelerations
- `Results.JointAccAbs` - absolute joint accelerations
- `Results.JointVel` - joint velocities
- `Results.JointVelAbs` - absolute joint velocities
- `Results.JointRespSpec` - joint response spectrum results
"""

from ._validation import result_count
from typing import List
from .enums import ItemTypeElm
from .metadata import capture_result_metadata
from .data_classes import (
    JointDisplResult, JointReactResult,
    JointDisplAbsResult, JointAccResult, JointAccAbsResult,
    JointVelResult, JointVelAbsResult, JointRespSpecResult,
)
from PySap2000.com_helper import com_data, native_read


def get_joint_displ(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[JointDisplResult]:
    """
    Get joint displacement results.
    
    Args:
        model: SAP2000 SapModel object
        name: Point object name, point element name, or group name
        item_type: Element scope
            - `OBJECT_ELM`: elements associated with the specified object
            - `ELEMENT`: the specified element
            - `GROUP_ELM`: all elements in the group
            - `SELECTION_ELM`: all selected elements, ignoring `name`
            
    Returns:
        List of `JointDisplResult`.
        
    Example:
        # Get displacement for a single point
        results = get_joint_displ(model, "1", ItemTypeElm.OBJECT_ELM)
        
        # Get displacements for all points
        results = get_joint_displ(model, "ALL", ItemTypeElm.GROUP_ELM)
        
        # Get displacements for selected points
        results = get_joint_displ(model, "", ItemTypeElm.SELECTION_ELM)
    """
    metadata = capture_result_metadata(model, "Results.JointDispl")
    result = native_read("Results.JointDispl", name, lambda: model.Results.JointDispl(
        name, int(item_type),
        0, [], [], [], [], [],
        [], [], [], [], [], []
    ))
    
    num = result_count(
        result, context="Results.JointDispl", array_indices=range(1, 12),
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
            JointDisplResult(
                metadata=metadata,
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


def get_joint_react(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[JointReactResult]:
    """
    Get joint reaction results.

    Reactions come from restraints, springs, and grounded link elements.
    
    Args:
        model: SAP2000 SapModel object
        name: Point object name, point element name, or group name
        item_type: Element scope
            
    Returns:
        List of `JointReactResult`.
        
    Example:
        # Get reactions for a single support point
        results = get_joint_react(model, "1", ItemTypeElm.OBJECT_ELM)
        
        # Get reactions for all support points
        results = get_joint_react(model, "ALL", ItemTypeElm.GROUP_ELM)
    """
    metadata = capture_result_metadata(model, "Results.JointReact")
    result = native_read("Results.JointReact", name, lambda: model.Results.JointReact(
        name, int(item_type),
        0, [], [], [], [], [],
        [], [], [], [], [], []
    ))
    
    num = result_count(
        result, context="Results.JointReact", array_indices=range(1, 12),
        string_indices=(1, 2, 3, 4), step_type_index=4, joint_identity=True,
    )
    
    if num > 0:
        obj = com_data(result, 1)
        elm = com_data(result, 2)
        load_case = com_data(result, 3)
        step_type = com_data(result, 4)
        step_num = com_data(result, 5)
        f1 = com_data(result, 6)
        f2 = com_data(result, 7)
        f3 = com_data(result, 8)
        m1 = com_data(result, 9)
        m2 = com_data(result, 10)
        m3 = com_data(result, 11)
        
        return [
            JointReactResult(
                metadata=metadata,
                obj=obj[i] or "",
                elm=elm[i],
                load_case=load_case[i],
                step_type=step_type[i] or "",
                step_num=step_num[i],
                f1=f1[i],
                f2=f2[i],
                f3=f3[i],
                m1=m1[i],
                m2=m2[i],
                m3=m3[i],
            )
            for i in range(num)
        ]
    return []


def get_joint_displ_abs(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[JointDisplAbsResult]:
    """
    Get absolute joint displacement results, typically for multi-support excitation.
    
    Args:
        model: SAP2000 SapModel object
        name: Point object name, point element name, or group name
        item_type: Element scope
            
    Returns:
        List of `JointDisplAbsResult`.
    """
    result = native_read("Results.JointDisplAbs", name, lambda: model.Results.JointDisplAbs(
        name, int(item_type),
        0, [], [], [], [], [],
        [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.JointDisplAbs", array_indices=range(1, 12),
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
            JointDisplAbsResult(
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


def get_joint_acc(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[JointAccResult]:
    """
    Get joint acceleration results.
    
    Args:
        model: SAP2000 SapModel object
        name: Point object name, point element name, or group name
        item_type: Element scope
            
    Returns:
        List of `JointAccResult`.
    """
    result = native_read("Results.JointAcc", name, lambda: model.Results.JointAcc(
        name, int(item_type),
        0, [], [], [], [], [],
        [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.JointAcc", array_indices=range(1, 12),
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
            JointAccResult(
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


def get_joint_acc_abs(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[JointAccAbsResult]:
    """
    Get absolute joint acceleration results, typically for multi-support excitation.
    
    Args:
        model: SAP2000 SapModel object
        name: Point object name, point element name, or group name
        item_type: Element scope
            
    Returns:
        List of `JointAccAbsResult`.
    """
    result = native_read("Results.JointAccAbs", name, lambda: model.Results.JointAccAbs(
        name, int(item_type),
        0, [], [], [], [], [],
        [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.JointAccAbs", array_indices=range(1, 12),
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
            JointAccAbsResult(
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


def get_joint_vel(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[JointVelResult]:
    """
    Get joint velocity results.
    
    Args:
        model: SAP2000 SapModel object
        name: Point object name, point element name, or group name
        item_type: Element scope
            
    Returns:
        List of `JointVelResult`.
    """
    result = native_read("Results.JointVel", name, lambda: model.Results.JointVel(
        name, int(item_type),
        0, [], [], [], [], [],
        [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.JointVel", array_indices=range(1, 12),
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
            JointVelResult(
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


def get_joint_vel_abs(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[JointVelAbsResult]:
    """
    Get absolute joint velocity results, typically for multi-support excitation.
    
    Args:
        model: SAP2000 SapModel object
        name: Point object name, point element name, or group name
        item_type: Element scope
            
    Returns:
        List of `JointVelAbsResult`.
    """
    result = native_read("Results.JointVelAbs", name, lambda: model.Results.JointVelAbs(
        name, int(item_type),
        0, [], [], [], [], [],
        [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.JointVelAbs", array_indices=range(1, 12),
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
            JointVelAbsResult(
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


def get_joint_resp_spec(model, name: str, item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM, *, named_set: str = "") -> List[JointRespSpecResult]:
    """Read joint response spectra, including axes, damping and spectral ordinates."""
    from ._validation import result_count
    result = native_read("Results.JointRespSpec", name, lambda: model.Results.JointRespSpec(name, int(item_type), named_set, 0, [], [], [], [], [], [], [], [], []))
    count = result_count(
        result, context="Results.JointRespSpec", array_indices=range(1, 10),
        string_indices=(1, 2, 3, 4), integer_indices=(5,), joint_identity=True,
    )
    return [JointRespSpecResult(obj=result[1][i] or "", elm=result[2][i], load_case=result[3][i], coord_sys=result[4][i], direction=result[5][i], damping=result[6][i], spec_widening=result[7][i], abscissa_value=result[8][i], ordinate_value=result[9][i]) for i in range(count)]
