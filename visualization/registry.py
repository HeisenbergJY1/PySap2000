# -*- coding: utf-8 -*-
"""
Backend registry for visualization backends.
"""

from __future__ import annotations

from typing import Callable, Dict


BackendFactory = Callable[[], object]

_BACKENDS: Dict[str, BackendFactory] = {}


def register_backend(name: str, factory: BackendFactory) -> None:
    _BACKENDS[name.lower()] = factory


def get_backend(name: str):
    backend_name = name.lower()
    if backend_name not in _BACKENDS:
        raise KeyError(f"Unknown visualization backend: {name}")
    return _BACKENDS[backend_name]()


def available_backends() -> tuple[str, ...]:
    return tuple(sorted(_BACKENDS.keys()))
