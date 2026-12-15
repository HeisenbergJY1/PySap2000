# -*- coding: utf-8 -*-
"""
global_parameters - Global model parameters.

Includes unit systems, project information, degrees of freedom, and related settings.
"""

from .units import Units, UnitSystem
from .quantities import Dimension, Quantity
from .unit_profiles import ENGINEERING_UNITS, SI_UNITS
from .unit_conversion import UnitConversion
from .project_info import ProjectInfo
from .model_settings import ModelSettings, ActiveDOF

__all__ = [
    'Units',
    'UnitSystem',
    'Dimension',
    'Quantity',
    'ENGINEERING_UNITS',
    'SI_UNITS',
    'UnitConversion',
    'ProjectInfo',
    'ModelSettings',
    'ActiveDOF',
]
