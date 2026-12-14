# -*- coding: utf-8 -*-
"""
solid_results.py - Solid element result helpers.

Wraps solid-element result functions from the SAP2000 Results API.

SAP2000 API:
- `Results.SolidJointForce` - solid element joint forces
- `Results.SolidStrain` - solid element strains
- `Results.SolidStress` - solid element stresses
"""

from typing import List
from .enums import ItemTypeElm
from .data_classes import SolidJointForceResult, SolidStrainResult, SolidStressResult
from PySap2000.com_helper import com_data, native_read


def get_solid_joint_force(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[SolidJointForceResult]:
    """
    Get joint force results for solid elements.
    
    Args:
        model: SAP2000 SapModel object
        name: Solid object name, solid element name, or group name
        item_type: Element scope
            
    Returns:
        List of `SolidJointForceResult`.
    """
    result = native_read("Results.SolidJointForce", name, lambda: model.Results.SolidJointForce(
        name, int(item_type),
        0, [], [], [], [], [], [],
        [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.SolidJointForce", array_indices=range(1, 13),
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
            SolidJointForceResult(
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


def get_solid_strain(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[SolidStrainResult]:
    """
    Get strain results for solid elements.
    
    Args:
        model: SAP2000 SapModel object
        name: Solid object name, solid element name, or group name
        item_type: Element scope
            
    Returns:
        List of `SolidStrainResult`.
    """
    result = native_read("Results.SolidStrain", name, lambda: model.Results.SolidStrain(
        name, int(item_type),
        0, [], [], [], [], [], [],
        [], [], [], [], [], [],
        [], [], [], [],
        [], [], [], [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.SolidStrain", array_indices=range(1, 26),
        string_indices=(1, 2, 3, 4, 5), step_type_index=5,
    )
    
    if num > 0:
        obj = com_data(result, 1)
        elm = com_data(result, 2)
        point_elm = com_data(result, 3)
        load_case = com_data(result, 4)
        step_type = com_data(result, 5)
        step_num = com_data(result, 6)
        e11 = com_data(result, 7)
        e22 = com_data(result, 8)
        e33 = com_data(result, 9)
        g12 = com_data(result, 10)
        g13 = com_data(result, 11)
        g23 = com_data(result, 12)
        e_max = com_data(result, 13)
        e_mid = com_data(result, 14)
        e_min = com_data(result, 15)
        e_vm = com_data(result, 16)
        dir_cos_max1 = com_data(result, 17)
        dir_cos_max2 = com_data(result, 18)
        dir_cos_max3 = com_data(result, 19)
        dir_cos_mid1 = com_data(result, 20)
        dir_cos_mid2 = com_data(result, 21)
        dir_cos_mid3 = com_data(result, 22)
        dir_cos_min1 = com_data(result, 23)
        dir_cos_min2 = com_data(result, 24)
        dir_cos_min3 = com_data(result, 25)
        
        return [
            SolidStrainResult(
                obj=obj[i],
                elm=elm[i],
                point_elm=point_elm[i],
                load_case=load_case[i],
                step_type=step_type[i] or "",
                step_num=step_num[i],
                e11=e11[i],
                e22=e22[i],
                e33=e33[i],
                g12=g12[i],
                g13=g13[i],
                g23=g23[i],
                e_max=e_max[i],
                e_mid=e_mid[i],
                e_min=e_min[i],
                e_vm=e_vm[i],
                dir_cos_max1=dir_cos_max1[i],
                dir_cos_max2=dir_cos_max2[i],
                dir_cos_max3=dir_cos_max3[i],
                dir_cos_mid1=dir_cos_mid1[i],
                dir_cos_mid2=dir_cos_mid2[i],
                dir_cos_mid3=dir_cos_mid3[i],
                dir_cos_min1=dir_cos_min1[i],
                dir_cos_min2=dir_cos_min2[i],
                dir_cos_min3=dir_cos_min3[i],
            )
            for i in range(num)
        ]
    return []


def get_solid_stress(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[SolidStressResult]:
    """
    Get stress results for solid elements.
    
    Args:
        model: SAP2000 SapModel object
        name: Solid object name, solid element name, or group name
        item_type: Element scope
            
    Returns:
        List of `SolidStressResult`.
    """
    result = native_read("Results.SolidStress", name, lambda: model.Results.SolidStress(
        name, int(item_type),
        0, [], [], [], [], [], [],
        [], [], [], [], [], [],
        [], [], [], [],
        [], [], [], [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.SolidStress", array_indices=range(1, 26),
        string_indices=(1, 2, 3, 4, 5), step_type_index=5,
    )
    
    if num > 0:
        obj = com_data(result, 1)
        elm = com_data(result, 2)
        point_elm = com_data(result, 3)
        load_case = com_data(result, 4)
        step_type = com_data(result, 5)
        step_num = com_data(result, 6)
        s11 = com_data(result, 7)
        s22 = com_data(result, 8)
        s33 = com_data(result, 9)
        s12 = com_data(result, 10)
        s13 = com_data(result, 11)
        s23 = com_data(result, 12)
        s_max = com_data(result, 13)
        s_mid = com_data(result, 14)
        s_min = com_data(result, 15)
        s_vm = com_data(result, 16)
        dir_cos_max1 = com_data(result, 17)
        dir_cos_max2 = com_data(result, 18)
        dir_cos_max3 = com_data(result, 19)
        dir_cos_mid1 = com_data(result, 20)
        dir_cos_mid2 = com_data(result, 21)
        dir_cos_mid3 = com_data(result, 22)
        dir_cos_min1 = com_data(result, 23)
        dir_cos_min2 = com_data(result, 24)
        dir_cos_min3 = com_data(result, 25)
        
        return [
            SolidStressResult(
                obj=obj[i],
                elm=elm[i],
                point_elm=point_elm[i],
                load_case=load_case[i],
                step_type=step_type[i] or "",
                step_num=step_num[i],
                s11=s11[i],
                s22=s22[i],
                s33=s33[i],
                s12=s12[i],
                s13=s13[i],
                s23=s23[i],
                s_max=s_max[i],
                s_mid=s_mid[i],
                s_min=s_min[i],
                s_vm=s_vm[i],
                dir_cos_max1=dir_cos_max1[i],
                dir_cos_max2=dir_cos_max2[i],
                dir_cos_max3=dir_cos_max3[i],
                dir_cos_mid1=dir_cos_mid1[i],
                dir_cos_mid2=dir_cos_mid2[i],
                dir_cos_mid3=dir_cos_mid3[i],
                dir_cos_min1=dir_cos_min1[i],
                dir_cos_min2=dir_cos_min2[i],
                dir_cos_min3=dir_cos_min3[i],
            )
            for i in range(num)
        ]
    return []
