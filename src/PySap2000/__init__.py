# -*- coding: utf-8 -*-
"""
PySap2000 - Python wrapper for the SAP2000 API.

The package follows a design inspired by `dlubal.api`.

Usage:
    from PySap2000 import Application
    from PySap2000.structure_core import Frame
    from PySap2000.global_parameters import Units, UnitSystem

    # Connect to a running SAP2000 instance and read its frame inventory.
    with Application() as app:
        Units.set_present_units(app.model, UnitSystem.KN_M_C)
        frames = Frame.get_all(app.model, include_length=False)

Author: JIANGYAO-AISA
Version: 3.0.0rc1
"""

__version__ = "3.0.0rc1"
__author__ = "JIANGYAO-AISA"

# Core class
from ._operations import OperationResult
from .batch import BatchItemResult, BatchResult, CreateSkip
from .contracts import OperationContract, get_operation_contract

# Exceptions
from .exceptions import (
    PySap2000Error,
    COMError,
    SAPConnectionError,
    ConnectionError,  # Backward-compatible alias; prefer SAPConnectionError
    ObjectError,
    PointError,
    FrameError,
    AreaError,
    CableError,
    LinkError,
    SurfaceError,
    MaterialError,
    SectionError,
    LoadError,
    AnalysisError,
    ResultError,
    # Deprecated exceptions kept for backward compatibility
    NodeError,
    MemberError,
)

# Configuration and logging
from .config import config
from .logger import logger, setup_logger, get_logger

# Utilities
from .utils.deprecation import deprecated

__all__ = [
    # Version info
    '__version__',
    '__author__',
    
    # Core class
    'Application',
    'BatchItemResult',
    'BatchResult',
    'OperationResult',
    'CreateSkip',
    'OperationContract',
    'get_operation_contract',
    
    # Configuration and logging
    'config',
    'logger',
    'setup_logger',
    'get_logger',
    
    # Utilities
    'deprecated',
    
    # Exceptions (recommended)
    'PySap2000Error',
    'COMError',
    'SAPConnectionError',
    'ConnectionError',  # Backward-compatible alias
    'ObjectError',
    'PointError',
    'FrameError',
    'AreaError',
    'CableError',
    'LinkError',
    'SurfaceError',
    'MaterialError',
    'SectionError',
    'LoadError',
    'AnalysisError',
    'ResultError',
    
    # Deprecated exceptions kept for backward compatibility
    'NodeError',
    'MemberError',
]


def __getattr__(name):
    if name == "Application":
        from .application import Application
        globals()[name] = Application
        return Application
    raise AttributeError("module {!r} has no attribute {!r}".format(__name__,name))
