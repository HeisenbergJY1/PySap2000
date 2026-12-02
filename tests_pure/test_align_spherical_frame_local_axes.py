# -*- coding: utf-8 -*-
"""Pure tests for spherical frame local-axis alignment helpers."""

from __future__ import annotations

import pytest as _pytest
_pytest.importorskip('examples.align_spherical_frame_local_axes', reason="Optional workstation example is not included in this checkout")


import math

from examples.align_spherical_frame_local_axes import (
    _compute_alignment_geometry,
    _dot,
    _make_reference_vector,
    _normalize,
    _scale,
)


def test_normalize_returns_unit_vector():
    result = _normalize((3.0, 4.0, 0.0))

    assert result is not None
    assert result == (0.6, 0.8, 0.0)


def test_compute_alignment_geometry_projects_radial_to_plane():
    geometry, error = _compute_alignment_geometry(
        (1.0, 0.0, 0.0),
        (1.0, 1.0, 0.0),
        (0.0, 0.0, 0.0),
        outward=True,
        projection_tol=1e-9,
    )

    assert error is None
    assert geometry is not None
    assert geometry["axis_1"] == (0.0, 1.0, 0.0)
    assert geometry["midpoint"] == (1.0, 0.5, 0.0)
    assert math.isclose(_dot(geometry["normal"], geometry["axis_1"]), 0.0, abs_tol=1e-9)
    assert geometry["normal"][0] > 0.0


def test_compute_alignment_geometry_flips_for_inward_normal():
    outward_geometry, _ = _compute_alignment_geometry(
        (1.0, 0.0, 0.0),
        (1.0, 1.0, 0.0),
        (0.0, 0.0, 0.0),
        outward=True,
        projection_tol=1e-9,
    )
    inward_geometry, _ = _compute_alignment_geometry(
        (1.0, 0.0, 0.0),
        (1.0, 1.0, 0.0),
        (0.0, 0.0, 0.0),
        outward=False,
        projection_tol=1e-9,
    )

    assert outward_geometry is not None
    assert inward_geometry is not None
    assert inward_geometry["normal"] == _scale(outward_geometry["normal"], -1.0)


def test_make_reference_vector_for_target_axis_3_is_orthogonal():
    axis_1 = (0.0, 1.0, 0.0)
    normal = (1.0, 0.0, 0.0)

    reference = _make_reference_vector(axis_1, normal, target_axis=3)

    assert reference == (0.0, 0.0, 1.0)
    assert math.isclose(_dot(reference, axis_1), 0.0, abs_tol=1e-9)
    assert math.isclose(_dot(reference, normal), 0.0, abs_tol=1e-9)


def test_make_reference_vector_for_target_axis_2_is_orthogonal():
    axis_1 = (0.0, 1.0, 0.0)
    normal = (1.0, 0.0, 0.0)

    reference = _make_reference_vector(axis_1, normal, target_axis=2)

    assert reference == (0.0, 0.0, -1.0)
    assert math.isclose(_dot(reference, axis_1), 0.0, abs_tol=1e-9)
    assert math.isclose(_dot(reference, normal), 0.0, abs_tol=1e-9)


def test_compute_alignment_geometry_rejects_nearly_radial_axis():
    geometry, error = _compute_alignment_geometry(
        (1.0, 0.0, 0.0),
        (2.0, 0.0, 0.0),
        (0.0, 0.0, 0.0),
        outward=True,
        projection_tol=1e-9,
    )

    assert geometry is None
    assert error == "frame axis nearly radial to sphere center"
