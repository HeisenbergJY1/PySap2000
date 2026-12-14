# -*- coding: utf-8 -*-
"""
global_parameters - Global model parameters.

Includes unit systems, project information, degrees of freedom, and related settings.
"""

from .units import Units, UnitSystem
from .unit_conversion import UnitConversion
from .project_info import ProjectInfo
from .model_settings import ModelSettings, ActiveDOF

__all__ = [
    'Units',
    'UnitSystem',
    'UnitConversion',
    'ProjectInfo',
    'ModelSettings',
    'ActiveDOF',
]
