# -*- coding: utf-8 -*-
"""
steel_usage.py - steel-usage statistics

Provides model-level steel-usage statistics with support for:
- Calculate total steel usage
- Grouped statistics by section/material/group
- Compute a selected frame subset

Formula:
- total = Σ(frame.weight) (kg) for frames assigned MaterialType.STEEL
- frame.weight = weight_per_meter × length (kg)
- weight_per_meter = area × density (kg/m)

Usage:
    from PySap2000.statistics import SteelUsage, get_steel_usage
    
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

from typing import Dict, Optional, Union

from PySap2000.contracts import model_operation
from PySap2000.structure_core import MaterialType

from .frame_mass import FrameMass, NameFilter


class SteelUsage(FrameMass):
    """
    Mass in kg of frames whose effective material has SAP2000 type STEEL.
    Cold-formed steel, rebar and tendons have separate native types.
    
    Attributes:
        total: Total steel usage (kg)
        by_section: Steel usage grouped by section name
        by_material: Steel usage grouped by material name
        by_group: Steel usage grouped by SAP2000 group name
    """
    
    @classmethod
    @model_operation(read_only=True, calculations=('mass_kg',))
    def calculate(
        cls,
        model,
        group_by: Optional[str] = None,
        frame_names: Optional[NameFilter] = None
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
        return calculate(model, "Frame", frame_names, group_by, cls(), material_type=MaterialType.STEEL)

    @staticmethod
    def _get_section_material(model, section_name: str) -> str:
        """Get section material name"""
        from ._usage import frame_material
        return frame_material(model, section_name, section_name)


@model_operation(read_only=True, calculations=("mass_kg",))
def get_steel_usage(
    model,
    group_by: Optional[str] = None,
    frame_names: Optional[NameFilter] = None
) -> Union[float, Dict[str, float]]:
    """
    Return mass in kg of frames whose effective material is STEEL.
    
    Args:
        model: SapModel object
        group_by: Grouping mode; `None` returns total, `"section"/"material"/"group"` returns grouped dict
        frame_names: A single name or iterable of names. None selects all frames.
        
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
    
    return usage.total if group_by is None else getattr(usage, "by_" + group_by)
