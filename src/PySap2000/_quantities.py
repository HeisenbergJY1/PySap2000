"""Required native inputs shared by section reads and model-wide quantities."""

import math

from .com_helper import required_fields, valid_numbers
from .exceptions import COMError


def fail(obj, operation, message, **details):
    return COMError(message, details={"object": obj, "operation": operation, **details})


def number(value, obj, operation):
    try:
        if isinstance(value, bool):
            raise ValueError("expected a number, not a flag")
        result = float(value)
        if not math.isfinite(result) or result < 0:
            raise ValueError("expected a finite nonnegative value")
        return result
    except (TypeError, ValueError, OverflowError) as exc:
        raise fail(obj, operation, "Invalid quantity value", value=value) from exc


def section_properties(model, section):
    return required_fields(
        "PropFrame.GetSectProps",
        section,
        lambda: model.PropFrame.GetSectProps(section),
        12,
        validate=lambda *values: valid_numbers(*values) and values[0] >= 0,
    )


def material_densities(model, material):
    """Get both weight and mass per volume in model display units."""
    return required_fields(
        "PropMaterial.GetWeightAndMass",
        material,
        lambda: model.PropMaterial.GetWeightAndMass(material),
        2,
        validate=lambda w, m: valid_numbers(w, m) and w >= 0 and m >= 0,
    )


def mass_density(model, material):
    return material_densities(model, material)[1]
