# -*- coding: utf-8 -*-
"""
cable_usage.py - cable-usage statistics

Provides model-level cable-usage statistics with support for:
- Calculate total cable usage
- Grouped statistics by section/material/group
- Compute a selected cable subset

Formula:
- total = Σ(cable.weight) (kg)
- cable.weight = weight_per_meter × length (kg)
- weight_per_meter = area × density (kg/m)

Usage:
    from statistics import CableUsage, get_cable_usage
    
    # Method 1: use the convenience function
    total = get_cable_usage(model)
    by_section = get_cable_usage(model, group_by="section")
    
    # Method 2: use the `CableUsage` class
    usage = CableUsage.calculate(model)
    print(f"Total cable usage: {usage.total} kg")
    
    # Group by section
    usage = CableUsage.calculate(model, group_by="section")
    for section, weight in usage.by_section.items():
        print(f"{section}: {weight} kg")
"""

from PySap2000.com_helper import propagate_com_error

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Union


@dataclass
class CableUsage:
    """
    Cable-usage statistics result
    
    Attributes:
        total: Total cable usage (kg)
        by_section: Cable usage grouped by section name
        by_material: Cable usage grouped by material name
        by_group: Cable usage grouped by SAP2000 group name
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
        cable_names: Optional[List[str]] = None
    ) -> 'CableUsage':
        """
        Compute cable usage (direct API retrieval for unit consistency)
        
        Args:
            model: SapModel object
            group_by: Grouping mode ("section", "material", "group")
            cable_names: Cable names to include; `None` means all cables
            
        Returns:
            `CableUsage` object
        """
        from ._usage import calculate
        return calculate(model, "Cable", cable_names, group_by, cls())

    @staticmethod
    def _group_by_group_fast(model, cable_data) -> Dict[str, float]:
        """Group by SAP2000 group"""
        from PySap2000.group.group import Group
        
        result: Dict[str, float] = {}
        cable_weights = {name: weight for name, _, weight in cable_data}
        
        group_names = Group.get_name_list(model)
        for group_name in group_names:
            try:
                group = Group.get_by_name(model, group_name)
                group_cables = group.get_cables(model)
                group_weight = sum(
                    cable_weights.get(cname, 0.0)
                    for cname in group_cables
                    if cname in cable_weights
                )
                if group_weight > 0:
                    result[group_name] = group_weight
            except Exception as _com_exc:
                propagate_com_error(_com_exc, context="statistics/cable_usage.py")
                pass
        
        return result


def get_cable_usage(
    model,
    group_by: Optional[str] = None,
    cable_names: Optional[List[str]] = None
) -> Union[float, Dict[str, float]]:
    """
    Convenience function to get cable usage
    
    Args:
        model: SapModel object
        group_by: Grouping mode; `None` returns total, `"section"/"material"/"group"` returns grouped dict
        cable_names: Cable names to include; `None` means all cables
        
    Returns:
        - When `group_by=None`, returns total cable usage (`float`)
        - When `group_by` is set, returns grouped dict (`Dict[str, float]`)
        
    Example:
        # Get total cable usage
        total = get_cable_usage(model)
        print(f"Total cable usage: {total} kg")
        
        # Group by section
        by_section = get_cable_usage(model, group_by="section")
        for section, weight in by_section.items():
            print(f"{section}: {weight} kg")
        
        # Selected cables
        weight = get_cable_usage(model, cable_names=["1", "2"])
    """
    usage = CableUsage.calculate(model, group_by=group_by, cable_names=cable_names)
    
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
