"""A failed read cannot evade strict mode through broad exception handlers."""
import importlib
from types import SimpleNamespace
import pytest

pytestmark = pytest.mark.smoke
from PySap2000 import config
from PySap2000.com_helper import com_data
from PySap2000.exceptions import COMError


@pytest.mark.parametrize("strict", [False, True])
def test_failed_response_never_has_readable_payload(monkeypatch, strict):
    monkeypatch.setattr(config, "strict_mode", strict)
    with pytest.raises(COMError) as error:
        com_data((1, ["stale"], 9), 1, [])
    assert error.value.details["native_return_code"] == 9


@pytest.mark.parametrize("module,function,branch,method,response", [
    ("point.support", "get_point_restraint", "PointObj", "GetRestraint", ([False] * 6, 9)),
    ("loads.point_load", "get_point_load_force", "PointObj", "GetLoadForce", (0, [], [], [], [], [], [], [], [], [], [], 9)),
    ("frame.mass", "get_frame_mass", "FrameObj", "GetMass", (0.0, 9)),
    ("area.mass", "get_area_mass", "AreaObj", "GetMass", (0.0, 9)),
])
def test_strict_errors_reach_caller(module, function, branch, method, response, monkeypatch):
    monkeypatch.setattr(config, "strict_mode", True)
    model = SimpleNamespace(**{branch: SimpleNamespace(**{method: lambda *args: response})})
    with pytest.raises(COMError):
        getattr(importlib.import_module("PySap2000." + module), function)(model, "A")
