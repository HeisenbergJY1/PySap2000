# -*- coding: utf-8 -*-
"""
Backend registration for visualization.
"""

from __future__ import annotations

from . import rhino_backend  # noqa: F401
from .threejs_backend import ThreeJSBackend  # noqa: F401

try:  # Optional desktop backend.
    from . import pyvista_backend  # noqa: F401
except ImportError:
    pyvista_backend = None
