# -*- coding: utf-8 -*-
"""
config.py - Centralized configuration management.

This module stores project-wide configuration and supports environment-variable
overrides.

Usage:
    from PySap2000.config import config
    
    # Read config values
    print(config.connection.default_units)
    print(config.visualization.frame_color)
    
    # Update config values
    config.log_level = "DEBUG"
    
    # Override values with environment variables
    # export PYSAP_LOG_LEVEL=DEBUG
    # export PYSAP_STRICT_MODE=true
"""

import os
import warnings
from dataclasses import asdict, dataclass, field, fields, is_dataclass
from copy import deepcopy
import math
from typing import Optional


def _get_env(key: str, default: str = "") -> str:
    """Return an environment variable with the `PYSAP_` prefix."""
    return os.environ.get(f"PYSAP_{key}", default)


def _get_env_int(key: str, default: int) -> int:
    """Read an integer environment variable."""
    value = _get_env(key).strip()
    try:
        return int(value) if value else default
    except ValueError:
        return default


def _get_env_bool(key: str, default: bool) -> bool:
    """Read a boolean environment variable."""
    value = _get_env(key).strip().lower()
    if value in ("true", "1", "yes"):
        return True
    elif value in ("false", "0", "no"):
        return False
    return default


@dataclass
class VisualizationConfig:
    """Visualization-related configuration."""
    
    # Default colors
    point_color: str = "#FF0000"
    frame_color: str = "#0066CC"
    area_color: str = "#00CC66"
    cable_color: str = "#FF6600"
    
    # Rendering configuration
    default_opacity: float = 0.8
    show_grid: bool = True
    show_axes: bool = True
    
    def __post_init__(self):
        """Load values from environment variables."""
        self.point_color = _get_env("VIS_POINT_COLOR", self.point_color)
        self.frame_color = _get_env("VIS_FRAME_COLOR", self.frame_color)
        self.area_color = _get_env("VIS_AREA_COLOR", self.area_color)


@dataclass
class ConnectionConfig:
    """SAP2000 connection configuration."""
    
    # Connection mode
    attach_to_instance: bool = True
    program_path: str = ""
    
    # Reserved compatibility fields: synchronous COM calls do not enforce deadlines.
    connection_timeout: int = 30  # seconds
    operation_timeout: int = 60   # seconds
    
    # Retry configuration
    max_retries: int = 3
    retry_delay: float = 1.0  # seconds
    
    # Default units
    default_units: int = 6  # kN_m_C
    
    def __post_init__(self):
        """Load values from environment variables."""
        self.attach_to_instance = _get_env_bool("ATTACH_TO_INSTANCE", self.attach_to_instance)
        self.program_path = _get_env("SAP_PROGRAM_PATH", self.program_path)
        self.connection_timeout = _get_env_int("CONNECTION_TIMEOUT", self.connection_timeout)
        self.max_retries = _get_env_int("MAX_RETRIES", self.max_retries)


@dataclass
class PySap2000Config:
    """
    Main configuration object for PySap2000.

    All top-level config values live here and can be overridden through
    environment variables.

    Environment variable prefix: `PYSAP_`
    
    Example:
        # Set environment variables
        export PYSAP_LOG_LEVEL=DEBUG
        export PYSAP_STRICT_MODE=true
        
        # Use in code
        from PySap2000.config import config
        config.log_level = "INFO"
    """
    
    # Logging
    log_level: str = "INFO"
    log_file: Optional[str] = None
    log_format: str = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
    
    # Debug mode
    debug: bool = False
    
    # Strict mode: raise instead of silently returning COM error codes
    strict_mode: bool = False
    
    # Nested config sections
    visualization: VisualizationConfig = field(default_factory=VisualizationConfig)
    connection: ConnectionConfig = field(default_factory=ConnectionConfig)
    
    def __post_init__(self):
        """Load values from environment variables."""
        self.log_level = _get_env("LOG_LEVEL", self.log_level)
        self.log_file = _get_env("LOG_FILE", self.log_file or "") or None
        self.debug = _get_env_bool("DEBUG", self.debug)
        self.strict_mode = _get_env_bool("STRICT_MODE", self.strict_mode)
        self._validate()
    
    def to_dict(self) -> dict:
        """Return a complete detached snapshot of all supported settings."""
        return asdict(self)

    def update_from_dict(self, data: dict) -> None:
        """Validate and atomically update settings; unknown legacy keys are ignored."""
        if not isinstance(data, dict):
            raise TypeError("Configuration must be a dictionary")
        candidate = deepcopy(self)

        def apply(target, changes):
            if not isinstance(changes, dict):
                raise TypeError("Nested configuration must be a dictionary")
            known = {item.name for item in fields(target)}
            for name, value in changes.items():
                if name not in known:
                    continue
                current = getattr(target, name)
                if is_dataclass(current):
                    apply(current, value)
                else:
                    if name == "log_file":
                        valid = value is None or isinstance(value, str)
                    elif isinstance(current, bool):
                        valid = isinstance(value, bool)
                    elif isinstance(current, int):
                        valid = type(value) is int
                    elif isinstance(current, float):
                        valid = type(value) in (int, float) and math.isfinite(value)
                    else:
                        valid = isinstance(value, type(current))
                    if not valid:
                        raise TypeError(f"Invalid type for configuration field {name}")
                    setattr(target, name, float(value) if isinstance(current, float) else value)

        apply(candidate, data)
        candidate._validate()
        for key in ("connection_timeout", "operation_timeout"):
            if key in data.get("connection", {}) and getattr(candidate.connection, key) != getattr(self.connection, key):
                warnings.warn(
                    f"{key} is reserved; PySap2000 does not enforce synchronous COM deadlines",
                    DeprecationWarning, stacklevel=2,
                )
        # Keep references to nested configuration objects valid for callers.
        for item in fields(self):
            value = getattr(candidate, item.name)
            current = getattr(self, item.name)
            if is_dataclass(current):
                for nested in fields(current):
                    setattr(current, nested.name, getattr(value, nested.name))
            else:
                setattr(self, item.name, value)

    def _validate(self):
        if self.log_level.upper() not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL", "NOTSET"}:
            raise ValueError("Invalid log_level")
        connection = self.connection
        if connection.connection_timeout <= 0 or connection.operation_timeout <= 0:
            raise ValueError("Timeouts must be positive")
        if connection.max_retries < 0 or connection.retry_delay < 0:
            raise ValueError("Retry settings must not be negative")
        if not 1 <= connection.default_units <= 16:
            raise ValueError("Invalid default_units")
        if not 0 <= self.visualization.default_opacity <= 1:
            raise ValueError("default_opacity must be between zero and one")



# Global config instance
config = PySap2000Config()
