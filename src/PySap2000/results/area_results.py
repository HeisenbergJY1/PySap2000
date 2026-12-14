# -*- coding: utf-8 -*-
"""
area_results.py - Area result helpers.

Wraps area-result functions from the SAP2000 Results API.

SAP2000 API:
- `Results.AreaForceShell` - shell internal forces
- `Results.AreaJointForcePlane` - plane element joint forces
- `Results.AreaJointForceShell` - shell element joint forces
- `Results.AreaStrainShell` - shell strains
- `Results.AreaStrainShellLayered` - layered shell strains
- `Results.AreaStressPlane` - plane element stresses
- `Results.AreaStressShell` - shell stresses
- `Results.AreaStressShellLayered` - layered shell stresses
"""

from typing import List
from .enums import ItemTypeElm
from .data_classes import (
    AreaForceShellResult,
    AreaJointForcePlaneResult, AreaJointForceShellResult,
    AreaStrainShellResult, AreaStrainShellLayeredResult,
    AreaStressPlaneResult, AreaStressShellResult, AreaStressShellLayeredResult,
)
from PySap2000.com_helper import com_data, native_read


def get_area_force_shell(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[AreaForceShellResult]:
    """
    Get shell internal force results for area elements.

    This only applies to area objects assigned shell section properties, not
    plane or solid properties. Returned forces are per unit length.
    
    Args:
        model: SAP2000 SapModel object
        name: Area object name, area element name, or group name
        item_type: Element scope
            - `OBJECT_ELM`: elements associated with the specified object
            - `ELEMENT`: the specified element
            - `GROUP_ELM`: all elements in the group
            - `SELECTION_ELM`: all selected elements, ignoring `name`
            
    Returns:
        List of `AreaForceShellResult`.
        
    Example:
        results = get_area_force_shell(model, "1", ItemTypeElm.OBJECT_ELM)
        for r in results:
            print(f"Point {r.point_elm}: F11={r.f11}, M11={r.m11}")
    """
    result = native_read("Results.AreaForceShell", name, lambda: model.Results.AreaForceShell(
        name, int(item_type), 0, [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.AreaForceShell", array_indices=range(1, 24),
        string_indices=(1, 2, 3, 4, 5), step_type_index=5,
    )

    if num > 0:
        obj = com_data(result, 1)
        elm = com_data(result, 2)
        point_elm = com_data(result, 3)
        load_case = com_data(result, 4)
        step_type = com_data(result, 5)
        step_num = com_data(result, 6)
        f11 = com_data(result, 7)
        f22 = com_data(result, 8)
        f12 = com_data(result, 9)
        f_max = com_data(result, 10)
        f_min = com_data(result, 11)
        f_angle = com_data(result, 12)
        f_vm = com_data(result, 13)
        m11 = com_data(result, 14)
        m22 = com_data(result, 15)
        m12 = com_data(result, 16)
        m_max = com_data(result, 17)
        m_min = com_data(result, 18)
        m_angle = com_data(result, 19)
        v13 = com_data(result, 20)
        v23 = com_data(result, 21)
        v_max = com_data(result, 22)
        v_angle = com_data(result, 23)
        
        return [
            AreaForceShellResult(
                obj=obj[i],
                elm=elm[i],
                point_elm=point_elm[i],
                load_case=load_case[i],
                step_type=step_type[i] or "",
                step_num=step_num[i],
                f11=f11[i],
                f22=f22[i],
                f12=f12[i],
                f_max=f_max[i],
                f_min=f_min[i],
                f_angle=f_angle[i],
                f_vm=f_vm[i],
                m11=m11[i],
                m22=m22[i],
                m12=m12[i],
                m_max=m_max[i],
                m_min=m_min[i],
                m_angle=m_angle[i],
                v13=v13[i],
                v23=v23[i],
                v_max=v_max[i],
                v_angle=v_angle[i],
            )
            for i in range(num)
        ]
    return []


def get_area_joint_force_plane(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[AreaJointForcePlaneResult]:
    """
    Get joint force results for plane area elements.
    
    Args:
        model: SAP2000 SapModel object
        name: Area object name, area element name, or group name
        item_type: Element scope
            
    Returns:
        List of `AreaJointForcePlaneResult`.
    """
    result = native_read("Results.AreaJointForcePlane", name, lambda: model.Results.AreaJointForcePlane(
        name, int(item_type),
        0, [], [], [], [], [], [],
        [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.AreaJointForcePlane", array_indices=range(1, 13),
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
            AreaJointForcePlaneResult(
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


def get_area_joint_force_shell(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[AreaJointForceShellResult]:
    """
    Get joint force results for shell area elements.
    
    Args:
        model: SAP2000 SapModel object
        name: Area object name, area element name, or group name
        item_type: Element scope
            
    Returns:
        List of `AreaJointForceShellResult`.
    """
    result = native_read("Results.AreaJointForceShell", name, lambda: model.Results.AreaJointForceShell(
        name, int(item_type),
        0, [], [], [], [], [], [],
        [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.AreaJointForceShell", array_indices=range(1, 13),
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
            AreaJointForceShellResult(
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


def get_area_strain_shell(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[AreaStrainShellResult]:
    """
    Get shell strain results for area elements.
    
    Args:
        model: SAP2000 SapModel object
        name: Area object name, area element name, or group name
        item_type: Element scope
            
    Returns:
        List of `AreaStrainShellResult`.
    """
    result = native_read("Results.AreaStrainShell", name, lambda: model.Results.AreaStrainShell(
        name, int(item_type),
        0, [], [], [], [], [], [],
        [], [], [], [], [], [], [],
        [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.AreaStrainShell", array_indices=range(1, 25),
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
        g12 = com_data(result, 9)
        e_max = com_data(result, 10)
        e_min = com_data(result, 11)
        e_angle = com_data(result, 12)
        e_vm = com_data(result, 13)
        g13 = com_data(result, 21)
        g23 = com_data(result, 22)
        g_max = com_data(result, 23)
        g_angle = com_data(result, 24)
        
        return [
            AreaStrainShellResult(
                obj=obj[i],
                elm=elm[i],
                point_elm=point_elm[i],
                load_case=load_case[i],
                step_type=step_type[i] or "",
                step_num=step_num[i],
                e11=e11[i],
                e22=e22[i],
                g12=g12[i],
                e_max=e_max[i],
                e_min=e_min[i],
                e_angle=e_angle[i],
                e_vm=e_vm[i],
                e11_bot=result[14][i],
                e22_bot=result[15][i],
                g12_bot=result[16][i],
                e_max_bot=result[17][i],
                e_min_bot=result[18][i],
                e_angle_bot=result[19][i],
                e_vm_bot=result[20][i],
                g13=g13[i],
                g23=g23[i],
                g_max=g_max[i],
                g_angle=g_angle[i],
            )
            for i in range(num)
        ]
    return []


def get_area_strain_shell_layered(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[AreaStrainShellLayeredResult]:
    """
    Get layered shell strain results for area elements.
    
    Args:
        model: SAP2000 SapModel object
        name: Area object name, area element name, or group name
        item_type: Element scope
            
    Returns:
        List of `AreaStrainShellLayeredResult`.
    """
    result = native_read("Results.AreaStrainShellLayered", name, lambda: model.Results.AreaStrainShellLayered(
        name, int(item_type), 0, [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.AreaStrainShellLayered", array_indices=range(1, 21),
        string_indices=(1, 2, 3, 6, 7, 8), integer_indices=(4,), step_type_index=8,
    )

    if num > 0:
        obj = com_data(result, 1)
        elm = com_data(result, 2)
        layer = com_data(result, 3)
        int_pt_num = com_data(result, 4)
        int_pt_loc = com_data(result, 5)
        point_elm = com_data(result, 6)
        load_case = com_data(result, 7)
        step_type = com_data(result, 8)
        step_num = com_data(result, 9)
        e11 = com_data(result, 10)
        e22 = com_data(result, 11)
        g12 = com_data(result, 12)
        e_max = com_data(result, 13)
        e_min = com_data(result, 14)
        e_angle = com_data(result, 15)
        e_vm = com_data(result, 16)
        g13 = com_data(result, 17)
        g23 = com_data(result, 18)
        g_max = com_data(result, 19)
        g_angle = com_data(result, 20)
        
        return [
            AreaStrainShellLayeredResult(
                obj=obj[i],
                elm=elm[i],
                layer=layer[i],
                int_pt_num=int_pt_num[i],
                int_pt_loc=int_pt_loc[i],
                point_elm=point_elm[i],
                load_case=load_case[i],
                step_type=step_type[i] or "",
                step_num=step_num[i],
                e11=e11[i],
                e22=e22[i],
                g12=g12[i],
                e_max=e_max[i],
                e_min=e_min[i],
                e_angle=e_angle[i],
                e_vm=e_vm[i],
                g13=g13[i],
                g23=g23[i],
                g_max=g_max[i],
                g_angle=g_angle[i],
            )
            for i in range(num)
        ]
    return []


def get_area_stress_plane(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[AreaStressPlaneResult]:
    """
    Get plane element stress results for area elements.
    
    Args:
        model: SAP2000 SapModel object
        name: Area object name, area element name, or group name
        item_type: Element scope
            
    Returns:
        List of `AreaStressPlaneResult`.
    """
    result = native_read("Results.AreaStressPlane", name, lambda: model.Results.AreaStressPlane(
        name, int(item_type),
        0, [], [], [], [], [], [],
        [], [], [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.AreaStressPlane", array_indices=range(1, 15),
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
        s_max = com_data(result, 11)
        s_min = com_data(result, 12)
        s_angle = com_data(result, 13)
        s_vm = com_data(result, 14)
        
        return [
            AreaStressPlaneResult(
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
                s_max=s_max[i],
                s_min=s_min[i],
                s_angle=s_angle[i],
                s_vm=s_vm[i],
            )
            for i in range(num)
        ]
    return []


def get_area_stress_shell(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[AreaStressShellResult]:
    """
    Get shell stress results for area elements.
    
    Args:
        model: SAP2000 SapModel object
        name: Area object name, area element name, or group name
        item_type: Element scope
            
    Returns:
        List of `AreaStressShellResult`.
    """
    result = native_read("Results.AreaStressShell", name, lambda: model.Results.AreaStressShell(
        name, int(item_type),
        0, [], [], [], [], [], [],
        [], [], [], [], [], [], [],
        [], [], [], [], [], [], [],
        [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.AreaStressShell", array_indices=range(1, 25),
        string_indices=(1, 2, 3, 4, 5), step_type_index=5,
    )
    
    if num > 0:
        obj = com_data(result, 1)
        elm = com_data(result, 2)
        point_elm = com_data(result, 3)
        load_case = com_data(result, 4)
        step_type = com_data(result, 5)
        step_num = com_data(result, 6)
        s11_top = com_data(result, 7)
        s22_top = com_data(result, 8)
        s12_top = com_data(result, 9)
        s_max_top = com_data(result, 10)
        s_min_top = com_data(result, 11)
        s_angle_top = com_data(result, 12)
        s_vm_top = com_data(result, 13)
        s11_bot = com_data(result, 14)
        s22_bot = com_data(result, 15)
        s12_bot = com_data(result, 16)
        s_max_bot = com_data(result, 17)
        s_min_bot = com_data(result, 18)
        s_angle_bot = com_data(result, 19)
        s_vm_bot = com_data(result, 20)
        s13_avg = com_data(result, 21)
        s23_avg = com_data(result, 22)
        s_max_avg = com_data(result, 23)
        s_angle_avg = com_data(result, 24)
        
        return [
            AreaStressShellResult(
                obj=obj[i],
                elm=elm[i],
                point_elm=point_elm[i],
                load_case=load_case[i],
                step_type=step_type[i] or "",
                step_num=step_num[i],
                s11_top=s11_top[i],
                s22_top=s22_top[i],
                s12_top=s12_top[i],
                s_max_top=s_max_top[i],
                s_min_top=s_min_top[i],
                s_angle_top=s_angle_top[i],
                s_vm_top=s_vm_top[i],
                s11_bot=s11_bot[i],
                s22_bot=s22_bot[i],
                s12_bot=s12_bot[i],
                s_max_bot=s_max_bot[i],
                s_min_bot=s_min_bot[i],
                s_angle_bot=s_angle_bot[i],
                s_vm_bot=s_vm_bot[i],
                s13_avg=s13_avg[i],
                s23_avg=s23_avg[i],
                s_max_avg=s_max_avg[i],
                s_angle_avg=s_angle_avg[i],
            )
            for i in range(num)
        ]
    return []


def get_area_stress_shell_layered(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[AreaStressShellLayeredResult]:
    """
    Get layered shell stress results for area elements.
    
    Args:
        model: SAP2000 SapModel object
        name: Area object name, area element name, or group name
        item_type: Element scope
            
    Returns:
        List of `AreaStressShellLayeredResult`.
    """
    result = native_read("Results.AreaStressShellLayered", name, lambda: model.Results.AreaStressShellLayered(
        name, int(item_type), 0, [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.AreaStressShellLayered", array_indices=range(1, 21),
        string_indices=(1, 2, 3, 6, 7, 8), integer_indices=(4,), step_type_index=8,
    )

    if num > 0:
        obj = com_data(result, 1)
        elm = com_data(result, 2)
        layer = com_data(result, 3)
        int_pt_num = com_data(result, 4)
        int_pt_loc = com_data(result, 5)
        point_elm = com_data(result, 6)
        load_case = com_data(result, 7)
        step_type = com_data(result, 8)
        step_num = com_data(result, 9)
        s11 = com_data(result, 10)
        s22 = com_data(result, 11)
        s12 = com_data(result, 12)
        s_max = com_data(result, 13)
        s_min = com_data(result, 14)
        s_angle = com_data(result, 15)
        s_vm = com_data(result, 16)
        s13 = com_data(result, 17)
        s23 = com_data(result, 18)
        s_max_shear = com_data(result, 19)
        s_angle_shear = com_data(result, 20)
        
        return [
            AreaStressShellLayeredResult(
                obj=obj[i],
                elm=elm[i],
                layer=layer[i],
                int_pt_num=int_pt_num[i],
                int_pt_loc=int_pt_loc[i],
                point_elm=point_elm[i],
                load_case=load_case[i],
                step_type=step_type[i] or "",
                step_num=step_num[i],
                s11=s11[i],
                s22=s22[i],
                s12=s12[i],
                s_max=s_max[i],
                s_min=s_min[i],
                s_angle=s_angle[i],
                s_vm=s_vm[i],
                s13=s13[i],
                s23=s23[i],
                s_max_shear=s_max_shear[i],
                s_angle_shear=s_angle_shear[i],
            )
            for i in range(num)
        ]
    return []
