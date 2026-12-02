# -*- coding: utf-8 -*-
"""
validation.py - Validation and sanitization helpers.

Provides light-weight validation helpers for names and numeric inputs.

Usage:
    from PySap2000.utils.validation import sanitize_name, validate_coordinate

    name = sanitize_name(user_input)
    x = validate_coordinate(x_value, "x")
"""

import re
from numbers import Integral, Real
from typing import Union


def sanitize_name(name: Union[str, int]) -> str:
    """
    Sanitize an object name.

    SAP2000 object names should contain only letters, digits, underscores,
    hyphens, and dots.

    Args:
        name: Raw input name

    Returns:
        Sanitized name

    Example:
        >>> sanitize_name("Frame<script>")
        'Framescript'
        >>> sanitize_name("Node-1.2")
        'Node-1.2'
    """
    name_str = str(name)
    # Keep only letters, digits, underscores, hyphens, and dots.
    return re.sub(r'[^\w\-.]', '', name_str)


def validate_coordinate(value: float, coord_name: str = "coordinate") -> float:
    """
    Validate a coordinate value.

    Args:
        value: Coordinate value
        coord_name: Coordinate label used in error messages

    Returns:
        Validated coordinate as float

    Raises:
        TypeError: Raised when the value is not numeric
        ValueError: Raised when the value is NaN or infinite
    """
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{coord_name} must be numeric, got {type(value).__name__}")

    if value != value:  # NaN check
        raise ValueError(f"{coord_name} cannot be NaN")

    if abs(value) == float('inf'):
        raise ValueError(f"{coord_name} cannot be infinite")

    return float(value)


def validate_positive(value: Union[int, float], param_name: str = "value") -> Union[int, float]:
    """
    Validate that a value is positive.

    Args:
        value: Value to validate
        param_name: Parameter name

    Returns:
        The validated value

    Raises:
        ValueError: Raised when the value is not positive
    """
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{param_name} must be numeric")

    validate_coordinate(value, param_name)
    if value <= 0:
        raise ValueError(f"{param_name} must be positive, got {value}")

    return value


def validate_range(
    value: Union[int, float],
    min_val: Union[int, float],
    max_val: Union[int, float],
    param_name: str = "value"
) -> Union[int, float]:
    """
    Validate that a value falls within a range.

    Args:
        value: Value to validate
        min_val: Minimum allowed value
        max_val: Maximum allowed value
        param_name: Parameter name

    Returns:
        The validated value

    Raises:
        ValueError: Raised when the value is outside the allowed range
    """
    if isinstance(value, bool) or not isinstance(value, Real):
        raise TypeError(f"{param_name} must be numeric")

    validate_coordinate(value, param_name)
    validate_coordinate(min_val, "min_val")
    validate_coordinate(max_val, "max_val")
    if min_val > max_val:
        raise ValueError("min_val must not exceed max_val")
    if not (min_val <= value <= max_val):
        raise ValueError(
            f"{param_name} must be between {min_val} and {max_val}, got {value}"
        )

    return value


def validate_object_name(value, *, allow_empty: bool = False) -> str:
    """Validate a name without silently changing spelling or precision."""
    if value is None or value == "":
        if allow_empty:
            return ""
        raise ValueError("Object name must not be empty")
    if isinstance(value, bool) or not isinstance(value, (str, Integral)):
        raise TypeError("Object name must be a string or integer")
    name = str(value)
    if not name.strip() or any(ord(char) < 32 for char in name):
        raise ValueError("Object name must not be blank or contain control characters")
    return name


def validate_line_geometry(obj, *, single_joint: bool = False, allow_zero_length: bool = False) -> None:
    """Check line geometry before any COM calls, preserving optional zero axes."""
    values = [getattr(obj, f"{end}_{axis}") for end in ("start", "end") for axis in "xyz"]
    if any(value is not None for value in values):
        if obj.start_x is None or (obj.end_x is None and not single_joint):
            raise ValueError("Coordinate geometry requires both start_x and end_x")
        coordinates = [validate_coordinate(0.0 if value is None else value, name)
                       for value, name in zip(values, ("start_x", "start_y", "start_z", "end_x", "end_y", "end_z"))]
        if not single_joint and not allow_zero_length and coordinates[:3] == coordinates[3:]:
            raise ValueError("Start and end coordinates must be distinct")
    else:
        start = validate_object_name(obj.start_point)
        if single_joint:
            return
        end = validate_object_name(obj.end_point)
        if not allow_zero_length and start == end:
            raise ValueError("Start and end point names must be distinct")


def validate_area_geometry(obj) -> None:
    """Require a polygon with matching finite coordinate arrays or point names."""
    if obj.points is not None:
        names = [validate_object_name(value) for value in obj.points]
        if len(names) < 3 or len(set(names)) != len(names):
            raise ValueError("Area requires at least three distinct point names")
        return
    arrays = (obj.x_coords, obj.y_coords, obj.z_coords)
    if any(values is None for values in arrays):
        raise ValueError("Area requires x_coords, y_coords and z_coords")
    if len(arrays[0]) < 3 or len({len(values) for values in arrays}) != 1:
        raise ValueError("Area coordinate arrays must have the same length, at least three")
    for axis, values in zip("xyz", arrays):
        for index, value in enumerate(values):
            validate_coordinate(value, f"{axis}_coords[{index}]")
    if len(set(zip(*arrays))) != len(arrays[0]):
        raise ValueError("Area coordinates must be distinct")


def validate_count(value, name="count", *, allow_zero=False) -> int:
    if isinstance(value, bool) or not isinstance(value, Integral):
        raise TypeError(f"{name} must be an integer")
    if value < (0 if allow_zero else 1):
        raise ValueError(f"{name} must be {'nonnegative' if allow_zero else 'positive'}")
    return int(value)


def validate_vector(values, length, name, *, boolean=False):
    if isinstance(values, (str, bytes)):
        raise TypeError(f"{name} must be a sequence")
    values = list(values)
    if len(values) != length:
        raise ValueError(f"{name} must contain exactly {length} values")
    for i, value in enumerate(values):
        if boolean:
            if not isinstance(value, bool):
                raise TypeError(f"{name}[{i}] must be bool")
        else:
            validate_coordinate(value, f"{name}[{i}]")
    return values
