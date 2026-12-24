"""Check the exact CSI signatures without a running process."""

from types import SimpleNamespace as NS

import pytest

from PySap2000 import loading as sdk, get_operation_contract
from PySap2000.exceptions import COMError

INTERFACES = {
    4: "ResponseSpectrum",
    5: "ModHistLinear",
    6: "ModHistNonlinear",
    7: "DirHistLinear",
    8: "DirHistNonlinear",
}


def model_for(kind):
    api = NS(
        GetTimeStep=lambda n: (50, 0.002, 0),
        GetDampType=lambda n: (4, 0),
        GetDampConstant=lambda n: (0.05, 0),
        GetDampOverrides=lambda n: (1, [2], [0.03], 0),
        GetInitialCase=lambda n: ("BASE", 0),
        GetMotionType=lambda n: (2, 0),
        GetModalCase=lambda n: ("MODAL", 0),
    )
    if kind in (7, 8):
        api.GetDampProportional = lambda n: (1, 0.8, 0.02, 0.0, 0.0, 0.0, 0.0, 0)
        api.GetTimeIntegration = lambda n: (4, -0.1, 0.1, 0.2, 0.0, 0.0, 0)
    if kind == 6:
        api.GetSolControlParameters = lambda n: (0.0, 0.02, 0.001, 0.01, 0.02, 80, 2, 1.0, 0)
    if kind == 8:
        api.GetSolControlParameters = lambda n: (0.01, 0.0001, 5, 40, 0.001, True, 0.02, 3, 0.1, 1.618, 0)
        api.GetMassSource = lambda n: ("MS", 0)
        api.GetGeometricNonlinearity = lambda n: (1, 0)
    if kind == 4:
        api.GetLoads = lambda n: (2, ["U3", "R1"], ["S", "S"], [9810.0, 2.0], ["Global", ""], [20.0, 0.0], 0)
        api.GetDirComb = lambda n: (1, 0.0, 0)
        api.GetModalComb_1 = lambda n: (1, 1.0, 0.0, 1, 0.0, 0)
        api.GetEccentricity = lambda n: (0.05, 0)
        api.GetDiaphragmEccentricityOverride = lambda n: (1, ["D"], [0.1], 0)
    else:
        api.GetLoads = lambda n: (
            3,
            ["Load", "Accel", "Accel"],
            ["U1", "U1", "R1"],
            ["F"] * 3,
            [7.0, 9810.0, 2.0],
            [1.0, 0.5, 1.0],
            [0.0, 0.02, 0.0],
            ["", "Global", ""],
            [0.0, 10.0, 0.0],
            0,
        )
    cases = NS(GetTypeOAPI_2=lambda *args: (kind, 0, 5, 0, 0, 0))
    if kind in INTERFACES:
        setattr(cases, INTERFACES[kind], api)
    return NS(LoadCases=cases), api


@pytest.mark.parametrize("kind", [5, 6, 7, 8])
def test_dispatch_history(kind):
    model, _ = model_for(kind)
    d = sdk.get_time_history_definition(model, "X")
    assert d.name == "X" and d.case_type == kind and d.output_steps == 50 and d.dt_s == 0.002
    assert [x.scale_unit for x in d.loads] == ["dimensionless", "length/s^2", "dimensionless"]
    assert d.loads[1].arrival_time_s == 0.02 and d.loads[1].time_scale == 0.5
    assert d.loads[1].scale_factor == 9810 and d.loads[1].angle_deg == 10
    assert sdk.get_time_history_step(model, "X") == (50, 0.002)
    if kind in (5, 6):
        assert d.modal_case == "MODAL" and d.damping.constant == 0.05 and d.damping.overrides == ((2, 0.03),)
    else:
        assert d.integration.method.name == "HHT" and d.integration.alpha == -0.1
        assert d.integration.theta is None and d.damping.mass_coefficient == 0.8
    if kind == 5:
        assert d.motion_type.name == "PERIODIC"
    else:
        assert d.initial_case == "BASE"
    if kind == 6:
        assert d.solver.max_iterations == 80 and d.solver.min_iterations == 2
    if kind == 8:
        assert d.mass_source == "MS" and d.geometric_nonlinearity == 1 and d.solver.event_stepping
        assert d.solver.max_newton_iterations == 40


def test_lightweight_grid_does_not_query_unrelated_data():
    model, api = model_for(5)
    api.GetLoads = lambda n: pytest.fail("unexpected full load read")
    assert sdk.get_time_history_step(model, "X") == (50, 0.002)


@pytest.mark.parametrize("kind", [1, 3, 4, 10])
def test_wrong_history_type(kind):
    with pytest.raises(ValueError):
        sdk.get_time_history_definition(model_for(kind)[0], "X")


def test_spectrum_units_and_inactive_parameters():
    m, a = model_for(4)
    d = sdk.get_response_spectrum_definition(m, "RS")
    assert d.modal_case == "MODAL" and d.modal_combination.name == "CQC"
    assert d.direction_combination.name == "SRSS" and d.direction_factor is None
    assert d.rigid_combination.name == "SRSS" and d.duration_s is d.frequency_1_hz is None
    assert d.eccentricity == 0.05 and d.diaphragm_overrides == (("D", 0.1),)
    assert d.loads[0].scale_unit == "length/s^2" and d.loads[1].scale_unit == "dimensionless"
    assert d.loads[1].coordinate_system == "Global"
    a.GetModalComb_1 = lambda n: (4, 1.0, 5.0, 2, 0.0, 0)
    a.GetDirComb = lambda n: (2, 0.3, 0)
    d = sdk.get_response_spectrum_definition(m, "RS")
    assert (d.frequency_1_hz, d.frequency_2_hz, d.direction_factor) == (1.0, 5.0, 0.3)
    a.GetModalComb_1 = lambda n: (6, 1.0, 5.0, 2, 3.0, 0)
    assert sdk.get_response_spectrum_definition(m, "RS").duration_s == 3.0
    with pytest.raises(ValueError):
        sdk.get_response_spectrum_definition(model_for(8)[0], "X")


@pytest.mark.parametrize("typ", [1, 2, 3, 4, 5, 6])
def test_only_active_damping_branch(typ):
    m, a = model_for(5)
    a.GetDampType = lambda n: (typ, 0)
    if typ < 4:
        a.GetDampProportional = lambda n: (typ, 0.1, 0.2, 1.0, 5.0, 0.05, 0.04, 0)
    if typ >= 5:
        a.GetDampInterpolated = lambda n: (typ, 2, [1.0, 5.0], [0.05, 0.04], 0)
    d = sdk.get_time_history_definition(m, "X").damping
    assert d.kind == typ and d.overrides == ((2, 0.03),)
    if typ in (2, 3, 5, 6):
        assert d.points == ((1.0, 0.05), (5.0, 0.04)) and d.axis_unit == ("s" if typ in (2, 5) else "Hz")
    else:
        assert d.points == () and d.axis_unit is None


@pytest.mark.parametrize(
    "kind,method,raw",
    [
        (4, "GetModalComb_1", (1, 0.0, 0.0, 0)),
        (4, "GetDirComb", (8, 0.0, 0)),
        (4, "GetLoads", (1, ["U9"], ["S"], [1.0], [""], [0.0], 0)),
        (4, "GetLoads", (2, ["U1"], ["S"], [1.0], [""], [0.0], 0)),
        (4, "GetDampType", (7, 0)),
        (4, "GetDampOverrides", (1, [1], [], 0)),
        (5, "GetTimeStep", (True, 0.1, 0)),
        (6, "GetTimeStep", (0, 0.2, 0)),
        (7, "GetTimeStep", (1, float("nan"), 0)),
        (8, "GetTimeStep", (50, 0.001, 6)),
        (8, "GetSolControlParameters", (0.0, 0.0, 2, 3, 0.1, 1, 0.1, 5, 0.1, 1.0, 0)),
        (7, "GetTimeIntegration", (10, 0.1, 0.2, 0.3, 0.4, 0.5, 0)),
        (6, "GetLoads", (1, ["Accel"], ["R9"], ["g"], [1.0], [1.0], [1.0], [""], [0.0], 0)),
    ],
)
def test_reject_bad_data(kind, method, raw):
    m, a = model_for(kind)
    setattr(a, method, lambda n: raw)
    with pytest.raises(COMError) as err:
        (sdk.get_response_spectrum_definition if kind == 4 else sdk.get_time_history_definition)(m, "X")
    assert err.value.details["operation"].endswith(method)
    assert err.value.details["native_return_code"] == raw[-1]


def test_empty_confirmed_loads_and_public_contract():
    m, a = model_for(4)
    a.GetLoads = lambda n: (0, None, None, None, None, None, 0)
    assert sdk.get_response_spectrum_definition(m, "RS").loads == ()
    for q in (
        sdk.get_time_history_step,
        sdk.get_time_history_definition,
        sdk.get_response_spectrum_definition,
    ):
        assert get_operation_contract(q).read_only
