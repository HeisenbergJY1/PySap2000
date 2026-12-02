"""Validation for local coordinate bases shared by extraction and display."""

import math


def validate_basis(value):
    if value is None:
        return None
    axes = tuple(tuple(float(c) for c in axis) for axis in value)
    if len(axes) != 3 or any(len(a) != 3 for a in axes):
        raise ValueError("local_axes must contain three 3D axes")
    if any(not math.isfinite(c) for a in axes for c in a):
        raise ValueError("local_axes must be finite")
    for i, axis in enumerate(axes):
        for j, other in enumerate(axes):
            if abs(sum(a * b for a, b in zip(axis, other)) - (1 if i == j else 0)) > 1e-6:
                raise ValueError("local_axes must be orthonormal")
    a, b, c = axes
    determinant = (
        (a[1] * b[2] - a[2] * b[1]) * c[0]
        + (a[2] * b[0] - a[0] * b[2]) * c[1]
        + (a[0] * b[1] - a[1] * b[0]) * c[2]
    )
    if determinant < 0:
        raise ValueError("local_axes must be right handed")
    return axes
