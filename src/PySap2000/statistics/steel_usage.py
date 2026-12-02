# -*- coding: utf-8 -*-
"""
steel_usage.py - steel-usage statistics

Provides model-level steel-usage statistics with support for:
- Calculate total steel usage
- Grouped statistics by section/material/group
- Compute a selected frame subset

Formula:
- total = Σ(frame.weight) (kg)
- frame.weight = weight_per_meter × length (kg)
- weight_per_meter = area × density (kg/m)

Usage:
    from statistics import SteelUsage, get_steel_usage
    
    # Method 1: use the convenience function
    total = get_steel_usage(model)
    by_section = get_steel_usage(model, group_by="section")
    
    # Method 2: use the `SteelUsage` class
    usage = SteelUsage.calculate(model)
    print(f"Total steel usage: {usage.total} kg")
    
    # Group by section
    usage = SteelUsage.calculate(model, group_by="section")
    for section, weight in usage.by_section.items():
        print(f"{section}: {weight} kg")
    
    # Selected frames
    usage = SteelUsage.calculate(model, frame_names=["1", "2", "3"])
"""

from PySap2000.com_helper import propagate_com_error

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Union


@dataclass
class SteelUsage:
    """
    Steel-usage statistics result
    
    Attributes:
        total: Total steel usage (kg)
        by_section: Steel usage grouped by section name
        by_material: Steel usage grouped by material name
        by_group: Steel usage grouped by SAP2000 group name
    """
    
    total: float = 0.0
    by_section: Dict[str, float] = field(default_factory=dict)
    by_material: Dict[str, float] = field(default_factory=dict)
    by_group: Dict[str, float] = field(default_factory=dict)
    
    @classmethod
    def calculate(
        cls,
        model,
        group_by: Optional[str] = None,
        frame_names: Optional[List[str]] = None
    ) -> 'SteelUsage':
        """
        Compute steel usage (batch from tables for best speed)
        
        Args:
            model: SapModel object
            group_by: Grouping mode ("section", "material", "group")
            frame_names: Frame names to include; `None` means all frames
            
        Returns:
            `SteelUsage` object
        """
        from ._usage import calculate
        return calculate(model, "Frame", frame_names, group_by, cls())

    @staticmethod
    def _get_section_material(model, section_name: str) -> str:
        """Get section material name"""
        from ._usage import frame_material
        return frame_material(model, section_name, section_name)

    @staticmethod
    def _group_by_group_fast(model, frame_data) -> Dict[str, float]:
        """Group by SAP2000 group"""
        from PySap2000.group.group import Group
        
        result: Dict[str, float] = {}
        frame_weights = {name: weight for name, _, weight in frame_data}
        
        group_names = Group.get_name_list(model)
        for group_name in group_names:
            try:
                group = Group.get_by_name(model, group_name)
                group_frames = group.get_frames(model)
                group_weight = sum(
                    frame_weights.get(fname, 0.0)
                    for fname in group_frames
                    if fname in frame_weights
                )
                if group_weight > 0:
                    result[group_name] = group_weight
            except Exception as _com_exc:
                propagate_com_error(_com_exc, context="statistics/steel_usage.py")
                pass
        
        return result


def get_steel_usage(
    model,
    group_by: Optional[str] = None,
    frame_names: Optional[List[str]] = None
) -> Union[float, Dict[str, float]]:
    """
    Convenience function to get steel usage
    
    Args:
        model: SapModel object
        group_by: Grouping mode; `None` returns total, `"section"/"material"/"group"` returns grouped dict
        frame_names: Frame names to include; `None` means all frames
        
    Returns:
        - When `group_by=None`, returns total steel usage (`float`)
        - When `group_by` is set, returns grouped dict (`Dict[str, float]`)
        
    Example:
        # Get total steel usage
        total = get_steel_usage(model)
        print(f"Total steel usage: {total} kg")
        
        # Group by section
        by_section = get_steel_usage(model, group_by="section")
        for section, weight in by_section.items():
            print(f"{section}: {weight} kg")
        
        # Selected frames
        weight = get_steel_usage(model, frame_names=["1", "2"])
    """
    usage = SteelUsage.calculate(model, group_by=group_by, frame_names=frame_names)
    
    if group_by is None:
        return usage.total
    elif group_by == "section":
        return usage.by_section
    elif group_by == "material":
        return usage.by_material
    elif group_by == "group":
        return usage.by_group
    else:
        return usage.total
