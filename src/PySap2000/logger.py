# -*- coding: utf-8 -*-
"""
logger.py - Unified logging helpers.

Provides logging utilities for PySap2000 with configurable levels and outputs.

Usage:
    from PySap2000.logger import logger, setup_logger
    
    # Use the default logger
    logger.info("Connected to SAP2000")
    logger.debug("Creating point at (0, 0, 0)")
    logger.error("Failed to create frame")
    
    # Use custom logging configuration
    setup_logger(level="DEBUG", log_file="pysap2000.log")
"""

import json
import logging
from datetime import datetime, timezone
import sys
from typing import Optional
from pathlib import Path
from logging.handlers import RotatingFileHandler


# Create the package logger.
logger = logging.getLogger("pysap2000")

# Default formats
DEFAULT_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"
SIMPLE_FORMAT = "%(levelname)s: %(message)s"


class ColoredFormatter(logging.Formatter):
    """
    Log formatter with ANSI colors for terminal output.
    """
    COLORS = {
        'DEBUG': '\033[36m',     # Cyan
        'INFO': '\033[32m',      # Green
        'WARNING': '\033[33m',   # Yellow
        'ERROR': '\033[31m',     # Red
        'CRITICAL': '\033[35m',  # Magenta
    }
    RESET = '\033[0m'
    
    def format(self, record):
        color = self.COLORS.get(record.levelname, '')
        message = super().format(record)
        return f"{color}{message}{self.RESET}" if color else message


_STANDARD_RECORD_FIELDS = frozenset(logging.makeLogRecord({}).__dict__) | {"message", "asctime"}


class JsonFormatter(logging.Formatter):
    """Write one JSON object per record, with explicit context and tracebacks."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        for key, value in record.__dict__.items():
            if key not in _STANDARD_RECORD_FIELDS and key not in payload:
                payload[key] = value
        if record.exc_info:
            if record.exc_info[0] is not None:
                payload["error_type"] = record.exc_info[0].__name__
            payload["exception"] = self.formatException(record.exc_info)
        if record.stack_info:
            payload["stack"] = record.stack_info
        return json.dumps(payload, ensure_ascii=False, default=str)


def setup_logger(
    level: str = "INFO",
    log_file: Optional[str] = None,
    format_string: Optional[str] = None,
    use_colors: bool = True,
    max_bytes: int = 10 * 1024 * 1024,  # 10MB
    backup_count: int = 5,
    *,
    log_format: str = "text",
) -> logging.Logger:
    """
    Configure the PySap2000 logger.

    Args:
        level: Logging level
        log_file: Optional log file path
        format_string: Optional log format override
        use_colors: Whether to use ANSI colors in terminal output
        max_bytes: Maximum size of a single log file
        backup_count: Number of rotated log files to keep
        log_format: "text" (default) or one JSON object per line ("json").
            JSON output includes custom ``extra`` fields and exception details;
            it does not use ``format_string`` or terminal colors.

    Returns:
        The configured logger

    Example:
        # Development mode: show DEBUG output
        setup_logger(level="DEBUG")

        # Production mode: write to a rotating file
        setup_logger(level="INFO", log_file="app.log", max_bytes=10*1024*1024, backup_count=5)
    """
    if log_format not in {"text", "json"}:
        raise ValueError("log_format must be 'text' or 'json'")

    # Replace only handlers owned by this library; preserve application handlers.
    for handler in list(logger.handlers):
        if getattr(handler, "_pysap2000_owned", False):
            logger.removeHandler(handler)
            handler.close()

    # Configure log level
    log_level = getattr(logging, level.upper(), logging.INFO)
    logger.setLevel(log_level)

    # Resolve format
    fmt = format_string or DEFAULT_FORMAT

    # Console handler. In windowed/frozen applications, sys.stdout can be None.
    stream = sys.stdout or sys.stderr
    if stream is not None:
        console_handler = logging.StreamHandler(stream)
        console_handler.setLevel(log_level)

        if log_format == "json":
            console_handler.setFormatter(JsonFormatter())
        elif use_colors and hasattr(stream, "isatty") and stream.isatty():
            console_handler.setFormatter(ColoredFormatter(fmt))
        else:
            console_handler.setFormatter(logging.Formatter(fmt))

        console_handler._pysap2000_owned = True
        logger.addHandler(console_handler)

    # Rotating file handler, when requested
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding='utf-8'
        )
        file_handler.setLevel(log_level)
        file_handler.setFormatter(JsonFormatter() if log_format == "json" else logging.Formatter(fmt))
        file_handler._pysap2000_owned = True
        logger.addHandler(file_handler)

    # Prevent propagation to the root logger
    logger.propagate = False

    return logger


def get_logger(name: str) -> logging.Logger:
    """
    Return a child logger.
    
    Args:
        name: Child logger name
        
    Returns:
        A child logger inheriting the package logger configuration
        
    Example:
        from PySap2000.logger import get_logger
        
        logger = get_logger("application")  # pysap2000.application
        logger.info("Application started")
    """
    return logging.getLogger(f"pysap2000.{name}")


# Importing a library must not install console/file handlers in its host.
if not logger.handlers:
    logger.addHandler(logging.NullHandler())
