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
    from PySap2000.statistics import CableUsage, get_cable_usage
    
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

from dataclasses import dataclass, field
from typing import Dict, Optional, Union

from PySap2000.contracts import model_operation
from .frame_mass import NameFilter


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
    @model_operation(read_only=True, calculations=('mass_kg',))
    def calculate(
        cls,
        model,
        group_by: Optional[str] = None,
        cable_names: Optional[NameFilter] = None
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


@model_operation(read_only=True, calculations=("mass_kg",))
def get_cable_usage(
    model,
    group_by: Optional[str] = None,
    cable_names: Optional[NameFilter] = None
) -> Union[float, Dict[str, float]]:
    """
    Return mass in kg of cables of every material type.
    
    Args:
        model: SapModel object
        group_by: Grouping mode; `None` returns total, `"section"/"material"/"group"` returns grouped dict
        cable_names: A single name or iterable of names. None selects all cables.
        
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
    
    return usage.total if group_by is None else getattr(usage, "by_" + group_by)
