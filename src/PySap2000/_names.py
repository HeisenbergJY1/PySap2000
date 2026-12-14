"""Normalize public name filters before any model operations."""
from collections.abc import Mapping
from numbers import Integral
from typing import Iterable, Union

from .utils.validation import validate_object_name


NameInput = Union[str, int, Iterable[Union[str, int]]]


def normalize_names(values: NameInput) -> list[str]:
    """Treat a scalar as one name. Validate eagerly and keep first occurrences."""
    if isinstance(values, (str, Integral)):
        values = (values,)
    if isinstance(values, (bytes, bytearray, memoryview, Mapping)):
        raise TypeError("Expected an object name or iterable of object names")
    return list(dict.fromkeys(validate_object_name(name) for name in values))
