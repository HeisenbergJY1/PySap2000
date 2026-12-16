"""The SDK supports Python 3.9 through 3.12, including the Rhino host runtime."""

import inspect
from pathlib import Path

import pytest

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib

ROOT = Path(__file__).resolve().parents[1]


def test_package_supports_python39_through_python312_and_develops_on_312():
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert metadata["project"]["requires-python"] == ">=3.9,<3.13"
    assert (ROOT / ".python-version").read_text().strip() == "3.12"


@pytest.mark.parametrize(
    "module,name",
    [
        ("data_classes", "JointDisplResult"),
        ("data_classes", "JointReactResult"),
        ("data_classes", "FrameForceResult"),
        ("point_results", "PointDisplacement"),
        ("point_results", "PointReaction"),
        ("cable_results", "CableForce"),
    ],
)
def test_result_metadata_stays_keyword_only(module, name):
    import importlib
    from dataclasses import asdict, replace

    cls = getattr(importlib.import_module("PySap2000.results." + module), name)
    signature = inspect.signature(cls)
    assert signature.parameters["metadata"].kind == inspect.Parameter.KEYWORD_ONLY
    value = cls(metadata=None)
    assert asdict(value)["metadata"] is None
    assert replace(value, metadata=None) == value
    count = sum(
        p.kind == inspect.Parameter.POSITIONAL_OR_KEYWORD for p in signature.parameters.values()
    )
    with pytest.raises(TypeError):
        cls(*([""] * (count + 1)))
