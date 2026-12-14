"""Library boundaries must not require configuration or dependencies of old apps."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib

import pytest

pytestmark = pytest.mark.smoke

from PySap2000.config import PySap2000Config


ROOT = Path(__file__).resolve().parents[1]


def test_core_configuration_does_not_include_application_state(monkeypatch):
    monkeypatch.setenv("PYSAP_LOG_LEVEL", "DEBUG")
    monkeypatch.setenv("PYSAP_STRICT_MODE", "true")
    monkeypatch.setenv("PYSAP_AGENT_PROVIDER", "retired-provider")
    monkeypatch.setenv("PYSAP_AGENT_MODEL", "retired-model")

    config = PySap2000Config()

    assert config.log_level == "DEBUG"
    assert config.strict_mode is True
    assert config.connection.default_units == 6
    assert not hasattr(config, "agent")


def test_configuration_export_keeps_library_settings_only():
    config = PySap2000Config()
    config.connection.connection_timeout = 17
    config.visualization.point_color = "#123456"

    exported = config.to_dict()

    assert "agent" not in exported
    assert exported["connection"]["connection_timeout"] == 17
    assert exported["visualization"]["point_color"] == "#123456"


def test_legacy_application_payload_does_not_block_core_updates():
    config = PySap2000Config()

    config.update_from_dict({
        "agent": {"max_history_rounds": 50, "temperature": 0.9},
        "log_level": "WARNING",
        "debug": True,
    })

    assert config.log_level == "WARNING"
    assert config.debug is True
    assert "agent" not in config.to_dict()


def test_install_options_only_include_supported_library_capabilities():
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    extras = metadata["project"]["optional-dependencies"]

    assert set(extras) == {"vis", "all"}
    assert extras["all"] == extras["vis"]
    assert metadata["project"]["dependencies"] == ["comtypes>=1.1.11"]
    assert metadata["dependency-groups"]["local-gui"] == ["PySide6>=6.5.0"]


def test_core_imports_do_not_require_optional_app_or_rendering_packages():
    script = r"""
import importlib.abc
import sys

blocked = {
    "langchain", "langchain_community", "dlubal", "numpy",
    "pyvista", "pyvistaqt", "PySide6", "pyqtgraph", "cryptography",
}

class BlockOptionalPackages(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in blocked:
            raise ModuleNotFoundError(f"Optional package blocked: {fullname}", name=fullname)
        return None

sys.meta_path.insert(0, BlockOptionalPackages())
import importlib
from pathlib import Path
try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib
metadata = tomllib.loads((Path(sys.argv[1]) / "pyproject.toml").read_text(encoding="utf-8"))
for package in metadata["tool"]["setuptools"]["packages"]:
    importlib.import_module(package)
from PySap2000 import Application, config
from PySap2000.structure_core import Point, Frame
from PySap2000 import loading, loads, results, geometry, statistics
from PySap2000.visualization import Scene3D

assert Application is not None
assert Point(no=1, x=0, y=0, z=0).no == 1
assert Frame(no=1, start_point=1, end_point=2).no == 1
assert Scene3D is not None
print("core-imports-ok")
"""
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    result = subprocess.run(
        [sys.executable, "-I", "-B", "-c", script, str(ROOT)],
        capture_output=True, text=True, env=env, timeout=30,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "core-imports-ok" in result.stdout


def test_declared_packages_use_src_layout_and_installed_package_is_consistent():
    import importlib
    import PySap2000
    import sysconfig

    source_root = ROOT / "src" / "PySap2000"
    package_root = Path(PySap2000.__file__).resolve().parent
    # Editable development installs and release wheels have different roots.
    assert package_root in {
        source_root.resolve(),
        (Path(sysconfig.get_path("purelib")) / "PySap2000").resolve(),
    }
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    for name in metadata["tool"]["setuptools"]["packages"]:
        assert (ROOT / "src" / Path(*name.split(".")) / "__init__.py").is_file()
        module = importlib.import_module(name)
        assert Path(module.__file__).resolve().is_relative_to(package_root)
    assert (source_root / "py.typed").is_file()
    assert (package_root / "py.typed").is_file()
    assert not (ROOT / "__init__.py").exists()
