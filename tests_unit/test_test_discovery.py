"""A mixed collection must not mark offline tests as SAP2000 integrations."""
import subprocess
import sys
from pathlib import Path


def test_integration_marker_is_limited_to_live_directory():
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run([sys.executable, "-B", "-m", "pytest", "--collect-only", "-q",
        "-p", "no:cacheprovider", "-m", "not integration",
        "tests_live/test_native_smoke.py", "tests_unit/test_library_boundary.py"],
        cwd=root, capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
    assert "test_core_configuration_does_not_include_application_state" in result.stdout

    assert "tests_live/test_native_smoke.py::" not in result.stdout
