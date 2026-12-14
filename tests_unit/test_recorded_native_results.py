"""Replay real SAP2000 arrays without a live SAP2000 installation."""

import importlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.smoke
DATA = json.loads(
    (Path(__file__).parent / "fixtures/sap2000_26_live_responses.json").read_text(
        encoding="utf-8"
    )
)["results"]
CASES = [
    ("joint_displ", "joint_results", "get_joint_displ", "JointDispl", "TIP"),
    ("joint_react", "joint_results", "get_joint_react", "JointReact", "FIX"),
    ("frame_force", "frame_results", "get_frame_force", "FrameForce", "BEAM"),
    ("base_react", "base_react", "get_base_react", "BaseReact", None),
    ("modal_period", "modal_results", "get_modal_period", "ModalPeriod", None),
    (
        "AreaForceShell",
        "area_results",
        "get_area_force_shell",
        "AreaForceShell",
        "SLAB",
    ),
    (
        "AreaStressShell",
        "area_results",
        "get_area_stress_shell",
        "AreaStressShell",
        "SLAB",
    ),
    (
        "AreaStrainShell",
        "area_results",
        "get_area_strain_shell",
        "AreaStrainShell",
        "SLAB",
    ),
]


@pytest.mark.parametrize("key,module,function,native,name", CASES)
def test_real_arrays_parse_without_sap2000(key, module, function, native, name):
    raw = DATA[key]
    model = SimpleNamespace(
        Results=SimpleNamespace(**{native: lambda *args: raw}),
        GetPresentUnits=lambda: 6,
    )
    function = getattr(importlib.import_module("PySap2000.results." + module), function)
    rows = function(model) if name is None else function(model, name)
    assert len(rows) == raw[0] and rows
    if native == "JointDispl":
        assert rows[0].u3 == pytest.approx(-0.0010078)
        assert rows[0].step_type == ""
    elif native == "JointReact":
        assert rows[0].f3 == pytest.approx(10)
    elif native == "BaseReact":
        assert rows[0].fz == pytest.approx(10)
    elif native == "ModalPeriod":
        assert rows[0].period * rows[0].frequency == pytest.approx(1)


def test_actual_no_selected_results_preserve_nonzero_code():
    from PySap2000.results import get_joint_displ

    model = SimpleNamespace(
        Results=SimpleNamespace(
            JointDispl=lambda *args: DATA["zero_result_joint_displ"]
        ),
        GetPresentUnits=lambda: 6,
    )
    from PySap2000.exceptions import COMError
    with pytest.raises(COMError) as error:
        get_joint_displ(model, "TIP")
    assert error.value.details["native_return_code"] == 1
