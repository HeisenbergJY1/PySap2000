# -*- coding: utf-8 -*-
"""
link_results.py - Link result helpers.

Wraps link-result functions from the SAP2000 Results API.

SAP2000 API:
- `Results.LinkDeformation` - link deformations
- `Results.LinkForce` - link internal forces
- `Results.LinkJointForce` - link joint forces
"""

from typing import List
from .enums import ItemTypeElm
from .data_classes import LinkDeformationResult, LinkForceResult, LinkJointForceResult
from PySap2000.com_helper import com_data, native_read


def get_link_deformation(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[LinkDeformationResult]:
    """
    Get deformation results for link elements.
    
    Args:
        model: SAP2000 SapModel object
        name: Link object name, link element name, or group name
        item_type: Element scope
            
    Returns:
        List of `LinkDeformationResult`.
    """
    result = native_read("Results.LinkDeformation", name, lambda: model.Results.LinkDeformation(
        name, int(item_type),
        0, [], [], [], [], [],
        [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.LinkDeformation", array_indices=range(1, 12),
        string_indices=(1, 2, 3, 4), step_type_index=4,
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
            LinkDeformationResult(
                obj=obj[i],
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


def get_link_force(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[LinkForceResult]:
    """
    Get internal force results for link elements.
    
    Args:
        model: SAP2000 SapModel object
        name: Link object name, link element name, or group name
        item_type: Element scope
            
    Returns:
        List of `LinkForceResult`.
    """
    result = native_read("Results.LinkForce", name, lambda: model.Results.LinkForce(
        name, int(item_type),
        0, [], [], [], [], [], [],
        [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.LinkForce", array_indices=range(1, 13),
        string_indices=(1, 2, 3, 4, 5), step_type_index=5,
    )
    
    if num > 0:
        obj = com_data(result, 1)
        elm = com_data(result, 2)
        point_elm = com_data(result, 3)
        load_case = com_data(result, 4)
        step_type = com_data(result, 5)
        step_num = com_data(result, 6)
        p = com_data(result, 7)
        v2 = com_data(result, 8)
        v3 = com_data(result, 9)
        t = com_data(result, 10)
        m2 = com_data(result, 11)
        m3 = com_data(result, 12)
        
        return [
            LinkForceResult(
                obj=obj[i],
                elm=elm[i],
                point_elm=point_elm[i],
                load_case=load_case[i],
                step_type=step_type[i] or "",
                step_num=step_num[i],
                p=p[i],
                v2=v2[i],
                v3=v3[i],
                t=t[i],
                m2=m2[i],
                m3=m3[i],
            )
            for i in range(num)
        ]
    return []


def get_link_joint_force(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[LinkJointForceResult]:
    """
    Get joint force results for link elements.
    
    Args:
        model: SAP2000 SapModel object
        name: Link object name, link element name, or group name
        item_type: Element scope
            
    Returns:
        List of `LinkJointForceResult`.
    """
    result = native_read("Results.LinkJointForce", name, lambda: model.Results.LinkJointForce(
        name, int(item_type),
        0, [], [], [], [], [], [],
        [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.LinkJointForce", array_indices=range(1, 13),
        string_indices=(1, 2, 3, 4, 5), step_type_index=5,
    )
    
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
            LinkJointForceResult(
                obj=obj[i],
                elm=elm[i],
                point_elm=point_elm[i],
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
