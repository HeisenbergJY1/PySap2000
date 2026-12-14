# -*- coding: utf-8 -*-
"""
misc_results.py - Miscellaneous result helpers.

Wraps miscellaneous result functions from the SAP2000 Results API.

SAP2000 API:
- `Results.AssembledJointMass_1` - assembled joint mass
- `Results.BaseReactWithCentroid` - base reactions with centroid data
- `Results.BucklingFactor` - buckling factors
- `Results.GeneralizedDispl` - generalized displacements
- `Results.PanelZoneDeformation` - panel zone deformations
- `Results.PanelZoneForce` - panel zone forces
- `Results.SectionCutAnalysis` - section-cut analysis results
- `Results.SectionCutDesign` - section-cut design results
- `Results.StepLabel` - step labels
"""

from typing import List
from .enums import ItemTypeElm
from .data_classes import (
    AssembledJointMassResult, BaseReactWithCentroidResult, BucklingFactorResult,
    GeneralizedDisplResult, PanelZoneDeformationResult, PanelZoneForceResult,
    SectionCutAnalysisResult, SectionCutDesignResult, StepLabelResult,
)
from PySap2000.com_helper import com_data, native_read


def get_assembled_joint_mass(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM,
    *,
    mass_source: str = "",
) -> List[AssembledJointMassResult]:
    """
    Get assembled joint mass results.
    
    Args:
        model: SAP2000 SapModel object
        name: Point object name, point element name, or group name
        item_type: Element scope
        mass_source: Mass source filter; empty returns all mass sources.
            
    Returns:
        List of `AssembledJointMassResult`.
    """
    result = native_read("Results.AssembledJointMass_1", name, lambda: model.Results.AssembledJointMass_1(
        mass_source, str(name), int(item_type),
        0, [], [],
        [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    # SAP2000 26.3 can allocate more array entries than NumberResults. Only
    # the first NumberResults entries contain results; trailing capacity is ignored.
    num = result_count(
        result, context="Results.AssembledJointMass_1", array_indices=range(1, 9),
        string_indices=(1, 2), allow_trailing_values=True,
    )

    if num > 0:
        elm = com_data(result, 1)
        mass_sources = com_data(result, 2)
        u1 = com_data(result, 3)
        u2 = com_data(result, 4)
        u3 = com_data(result, 5)
        r1 = com_data(result, 6)
        r2 = com_data(result, 7)
        r3 = com_data(result, 8)
        
        return [
            AssembledJointMassResult(
                mass_source=mass_sources[i],
                elm=elm[i],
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


def get_base_react_with_centroid(model) -> List[BaseReactWithCentroidResult]:
    """
    Get base reaction results with centroid data.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        List of `BaseReactWithCentroidResult`.
    """
    result = native_read("Results.BaseReactWithCentroid", "results", lambda: model.Results.BaseReactWithCentroid(
        0, [], [], [],
        [], [], [], [], [], [],
        0.0, 0.0, 0.0,
        [], [], [],
        [], [], [],
        [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.BaseReactWithCentroid", array_indices=(1, 2, 3, 4, 5, 6, 7, 8, 9, 13, 14, 15, 16, 17, 18, 19, 20, 21),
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
        xcentroid_fx = com_data(result, 13)
        ycentroid_fx = com_data(result, 14)
        zcentroid_fx = com_data(result, 15)
        xcentroid_fy = com_data(result, 16)
        ycentroid_fy = com_data(result, 17)
        zcentroid_fy = com_data(result, 18)
        xcentroid_fz = com_data(result, 19)
        ycentroid_fz = com_data(result, 20)
        zcentroid_fz = com_data(result, 21)
        
        return [
            BaseReactWithCentroidResult(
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
                xcentroid_fx=xcentroid_fx[i],
                ycentroid_fx=ycentroid_fx[i],
                zcentroid_fx=zcentroid_fx[i],
                xcentroid_fy=xcentroid_fy[i],
                ycentroid_fy=ycentroid_fy[i],
                zcentroid_fy=zcentroid_fy[i],
                xcentroid_fz=xcentroid_fz[i],
                ycentroid_fz=ycentroid_fz[i],
                zcentroid_fz=zcentroid_fz[i],
            )
            for i in range(num)
        ]
    return []


def get_buckling_factor(model) -> List[BucklingFactorResult]:
    """
    Get buckling factor results.
    
    Args:
        model: SAP2000 SapModel object
        
    Returns:
        List of `BucklingFactorResult`.
    """
    result = native_read("Results.BucklingFactor", "results", lambda: model.Results.BucklingFactor(
        0, [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.BucklingFactor", array_indices=range(1, 5),
        string_indices=(1, 2), step_type_index=2,
    )
    
    if num > 0:
        load_case = com_data(result, 1)
        step_type = com_data(result, 2)
        step_num = com_data(result, 3)
        factor = com_data(result, 4)
        
        return [
            BucklingFactorResult(
                load_case=load_case[i],
                step_type=step_type[i] or "",
                step_num=step_num[i],
                factor=factor[i],
            )
            for i in range(num)
        ]
    return []


def get_generalized_displ(model, name: str) -> List[GeneralizedDisplResult]:
    """
    Get generalized displacement results.
    
    Args:
        model: SAP2000 SapModel object
        name: Generalized displacement name
        
    Returns:
        List of `GeneralizedDisplResult`.
    """
    result = native_read("Results.GeneralizedDispl", name, lambda: model.Results.GeneralizedDispl(
        name,
        0, [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.GeneralizedDispl", array_indices=range(1, 7),
        string_indices=(1, 2, 3, 5), step_type_index=3,
    )
    
    if num > 0:
        gd_name = com_data(result, 1)
        load_case = com_data(result, 2)
        step_type = com_data(result, 3)
        step_num = com_data(result, 4)
        dof_type = com_data(result, 5)
        value = com_data(result, 6)
        
        return [
            GeneralizedDisplResult(
                name=gd_name[i],
                load_case=load_case[i],
                step_type=step_type[i] or "",
                step_num=step_num[i],
                dof_type=dof_type[i],
                value=value[i],
            )
            for i in range(num)
        ]
    return []


def get_panel_zone_deformation(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[PanelZoneDeformationResult]:
    """
    Get panel zone deformation results.
    
    Args:
        model: SAP2000 SapModel object
        name: Element name or group name
        item_type: Element scope
            
    Returns:
        List of `PanelZoneDeformationResult`.
    """
    result = native_read("Results.PanelZoneDeformation", name, lambda: model.Results.PanelZoneDeformation(
        name, int(item_type),
        0, [], [], [], [],
        [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.PanelZoneDeformation", array_indices=range(1, 11),
        string_indices=(1, 2, 3), step_type_index=3,
    )
    
    if num > 0:
        elm = com_data(result, 1)
        load_case = com_data(result, 2)
        step_type = com_data(result, 3)
        step_num = com_data(result, 4)
        u1 = com_data(result, 5)
        u2 = com_data(result, 6)
        u3 = com_data(result, 7)
        r1 = com_data(result, 8)
        r2 = com_data(result, 9)
        r3 = com_data(result, 10)
        
        return [
            PanelZoneDeformationResult(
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


def get_panel_zone_force(
    model,
    name: str,
    item_type: ItemTypeElm = ItemTypeElm.OBJECT_ELM
) -> List[PanelZoneForceResult]:
    """
    Get panel zone force results.
    
    Args:
        model: SAP2000 SapModel object
        name: Element name or group name
        item_type: Element scope
            
    Returns:
        List of `PanelZoneForceResult`.
    """
    result = native_read("Results.PanelZoneForce", name, lambda: model.Results.PanelZoneForce(
        name, int(item_type),
        0, [], [], [], [],
        [], [], [], [], [], []
    ))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.PanelZoneForce", array_indices=range(1, 12),
        string_indices=(1, 2, 3, 4), step_type_index=4,
    )
    
    if num > 0:
        elm = com_data(result, 1)
        point_elm = com_data(result, 2)
        load_case = com_data(result, 3)
        step_type = com_data(result, 4)
        step_num = com_data(result, 5)
        p = com_data(result, 6)
        v2 = com_data(result, 7)
        v3 = com_data(result, 8)
        t = com_data(result, 9)
        m2 = com_data(result, 10)
        m3 = com_data(result, 11)
        
        return [
            PanelZoneForceResult(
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


def get_section_cut_analysis(model, name: str) -> List[SectionCutAnalysisResult]:
    """
    Get section-cut analysis results.
    
    Args:
        model: SAP2000 SapModel object
        name: Section-cut name
        
    Returns:
        List of `SectionCutAnalysisResult`.
    """
    result = native_read("Results.SectionCutAnalysis", name, lambda: model.Results.SectionCutAnalysis(0, [], [], [], [], [], [], [], [], [], []))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.SectionCutAnalysis", array_indices=range(1, 11),
        string_indices=(1, 2, 3), step_type_index=3,
    )

    if num > 0:
        sc_name = com_data(result, 1)
        load_case = com_data(result, 2)
        step_type = com_data(result, 3)
        step_num = com_data(result, 4)
        f1 = com_data(result, 5)
        f2 = com_data(result, 6)
        f3 = com_data(result, 7)
        m1 = com_data(result, 8)
        m2 = com_data(result, 9)
        m3 = com_data(result, 10)
        
        return [
            SectionCutAnalysisResult(
                name=sc_name[i],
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
            for i in range(num) if not name or sc_name[i] == name
        ]
    return []


def get_section_cut_design(model, name: str) -> List[SectionCutDesignResult]:
    """
    Get section-cut design results.
    
    Args:
        model: SAP2000 SapModel object
        name: Section-cut name
        
    Returns:
        List of `SectionCutDesignResult`.
    """
    result = native_read("Results.SectionCutDesign", name, lambda: model.Results.SectionCutDesign(0, [], [], [], [], [], [], [], [], [], []))
    
    from ._validation import result_count
    num = result_count(
        result, context="Results.SectionCutDesign", array_indices=range(1, 11),
        string_indices=(1, 2, 3), step_type_index=3,
    )

    if num > 0:
        sc_name = com_data(result, 1)
        load_case = com_data(result, 2)
        step_type = com_data(result, 3)
        step_num = com_data(result, 4)
        p = com_data(result, 5)
        v2 = com_data(result, 6)
        v3 = com_data(result, 7)
        t = com_data(result, 8)
        m2 = com_data(result, 9)
        m3 = com_data(result, 10)
        
        return [
            SectionCutDesignResult(
                name=sc_name[i],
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
            for i in range(num) if not name or sc_name[i] == name
        ]
    return []


def get_step_label(model, load_case: str, step_num: float = 0.0) -> List[StepLabelResult]:
    """Return the label of one requested analysis step."""
    from PySap2000.com_helper import required_values, text
    label, = required_values("Results.StepLabel", load_case,
                             lambda: model.Results.StepLabel(load_case, step_num, ""), text)
    return [StepLabelResult(load_case=load_case, step_num=step_num, label=label)]
