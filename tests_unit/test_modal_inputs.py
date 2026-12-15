"""Native modal input validation and sensitivity of mixed-case fingerprints."""
from types import SimpleNamespace as NS

import pytest

from PySap2000 import COMError, comparison
from PySap2000.loading import get_modal_definition


def model():
    common = dict(GetInitialCase=lambda *_: ("None", 0), GetNumberModes=lambda *_: (12, 1, 0))
    return NS(GetPresentUnits=lambda: 6, LoadCases=NS(
        GetTypeOAPI_2=lambda n, *_: (1, 0, 1, 0, False, 0) if n == "D" else (3, 1 if n == "E" else 2, 8, 0, 0, 0),
        StaticLinear=NS(GetLoads=lambda *_: (1, ["Load"], ["D"], [1.], 0)),
        ModalEigen=NS(**common, GetParameters=lambda *_: (0., 0., 1e-9, 1, 0),
                      GetLoads=lambda *_: (1, ["Accel"], ["UX"], [95.], [True], 0)),
        ModalRitz=NS(**common, GetLoads=lambda *_: (1, ["Accel"], ["UY"], [3], [90.], 0)),
    ))


def capture(m):
    return comparison.capture_fingerprint(m, domains=["load_cases"], cases=["E", "R", "D"])


@pytest.mark.parametrize("api,method,changed", [
    ("ModalEigen", "GetNumberModes", (13, 1, 0)),
    ("ModalEigen", "GetInitialCase", ("D", 0)),
    ("ModalEigen", "GetParameters", (0., 0., 1e-8, 1, 0)),
    ("ModalEigen", "GetLoads", (1, ["Accel"], ["UX"], [95.], [False], 0)),
    ("ModalRitz", "GetLoads", (1, ["Accel"], ["UY"], [4], [90.], 0)),
    ("ModalRitz", "GetLoads", (1, ["Accel"], ["UY"], [3], [80.], 0)),
])
def test_mixed_case_inputs(api, method, changed):
    m = model()
    assert get_modal_definition(m, "E").loads[0].static_correction is True
    assert get_modal_definition(m, "R").loads[0].max_cycles == 3
    initial = capture(m)
    setattr(getattr(m.LoadCases, api), method, lambda *_: changed)
    assert capture(m)["digest"] != initial["digest"]


@pytest.mark.parametrize("bad", [
    (0, (), (), (), (), 7), (1, ["Accel"], [], [90.], [True], 0),
    (1, ["Accel"], ["UX"], [float("nan")], [True], 0),
    (1, ["Accel"], ["UX"], [1.], [1], 0),
])
def test_modal_input_failure_never_means_empty(bad):
    m = model()
    m.LoadCases.ModalEigen.GetLoads = lambda *_: bad
    with pytest.raises(COMError):
        capture(m)


def test_unsupported_case_has_a_distinct_error():
    from PySap2000.inspection.reads import UnsupportedCaseDefinition
    m = model()
    m.LoadCases.GetTypeOAPI_2 = lambda *_: (4, 0, 8, 0, 0, 0)
    with pytest.raises(UnsupportedCaseDefinition, match="Unsupported load case type"):
        comparison.capture_fingerprint(m, domains=["load_cases"], cases=["RS"])
