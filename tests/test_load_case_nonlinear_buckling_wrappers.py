# -*- coding: utf-8 -*-

from PySap2000.loading.load_case import (
    LoadCaseLoad,
    StaticNonlinearLoadApplication,
    StaticNonlinearResultsSaved,
    get_buckling_loads,
    get_static_nonlinear_geometric_nonlinearity,
    get_static_nonlinear_initial_case,
    get_static_nonlinear_load_application,
    get_static_nonlinear_loads,
    get_static_nonlinear_modal_case,
    get_static_nonlinear_results_saved,
    set_buckling_loads,
    set_static_nonlinear_geometric_nonlinearity,
    set_static_nonlinear_initial_case,
    set_static_nonlinear_load_application,
    set_static_nonlinear_loads,
    set_static_nonlinear_modal_case,
    set_static_nonlinear_results_saved,
)


class FakeStaticNonlinear:
    def __init__(self):
        self.calls = []

    def GetInitialCase(self, name, initial_case):
        self.calls.append(("GetInitialCase", name, initial_case))
        return ("1.0D", 0)

    def SetInitialCase(self, name, initial_case):
        self.calls.append(("SetInitialCase", name, initial_case))
        return 0

    def GetGeometricNonlinearity(self, name, nl_geom_type):
        self.calls.append(("GetGeometricNonlinearity", name, nl_geom_type))
        return (1, 0)

    def SetGeometricNonlinearity(self, name, nl_geom_type):
        self.calls.append(("SetGeometricNonlinearity", name, nl_geom_type))
        return 0

    def GetLoads(self, name, number_loads, load_types, load_names, scale_factors):
        self.calls.append(("GetLoads", name, number_loads, load_types, load_names, scale_factors))
        return (
            2,
            ["Load", "Accel"],
            ["Live_01_roof", "UZ"],
            [1.0, -0.2],
            0,
        )

    def SetLoads(self, name, number_loads, load_types, load_names, scale_factors):
        self.calls.append(("SetLoads", name, number_loads, load_types, load_names, scale_factors))
        return 0

    def GetLoadApplication(self, name, load_control, disp_type, displ, monitor, dof, point_name, gdispl):
        self.calls.append(("GetLoadApplication", name, load_control, disp_type, displ, monitor, dof, point_name, gdispl))
        return (1, 2, 2000.0, 1, 3, "818", "Global", 0)

    def SetLoadApplication(self, name, load_control, disp_type, displ, monitor, dof, point_name, gdispl):
        self.calls.append(("SetLoadApplication", name, load_control, disp_type, displ, monitor, dof, point_name, gdispl))
        return 0

    def GetModalCase(self, name, modal_case):
        self.calls.append(("GetModalCase", name, modal_case))
        return ("MODAL", 0)

    def SetModalCase(self, name, modal_case):
        self.calls.append(("SetModalCase", name, modal_case))
        return 0

    def GetResultsSaved(self, name, save_multiple_steps, min_saved_states, max_saved_states, positive_only):
        self.calls.append(("GetResultsSaved", name, save_multiple_steps, min_saved_states, max_saved_states, positive_only))
        return (True, 5, 200, False, 0)

    def SetResultsSaved(self, name, save_multiple_steps, min_saved_states, max_saved_states, positive_only):
        self.calls.append(("SetResultsSaved", name, save_multiple_steps, min_saved_states, max_saved_states, positive_only))
        return 0


class FakeBuckling:
    def __init__(self):
        self.calls = []

    def GetLoads(self, name, number_loads, load_types, load_names, scale_factors):
        self.calls.append(("GetLoads", name, number_loads, load_types, load_names, scale_factors))
        return (
            2,
            ["Load", "Load"],
            ["DEAD", "W0"],
            [1.0, 0.6],
            0,
        )

    def SetLoads(self, name, number_loads, load_types, load_names, scale_factors):
        self.calls.append(("SetLoads", name, number_loads, load_types, load_names, scale_factors))
        return 0


class FakeLoadCases:
    def __init__(self):
        self.StaticNonlinear = FakeStaticNonlinear()
        self.Buckling = FakeBuckling()


class FakeModel:
    def __init__(self):
        self.LoadCases = FakeLoadCases()


def test_static_nonlinear_wrappers_parse_getters_and_call_setters():
    model = FakeModel()

    initial_case, initial_ret = get_static_nonlinear_initial_case(model, "NL")
    nl_geom_type, geom_ret = get_static_nonlinear_geometric_nonlinearity(model, "NL")
    loads, loads_ret = get_static_nonlinear_loads(model, "NL")
    load_application, application_ret = get_static_nonlinear_load_application(model, "NL")
    modal_case, modal_ret = get_static_nonlinear_modal_case(model, "NL")
    results_saved, saved_ret = get_static_nonlinear_results_saved(model, "NL")

    assert (initial_case, initial_ret) == ("1.0D", 0)
    assert (nl_geom_type, geom_ret) == (1, 0)
    assert loads_ret == 0
    assert loads == [
        LoadCaseLoad(load_type="Load", load_name="Live_01_roof", scale_factor=1.0),
        LoadCaseLoad(load_type="Accel", load_name="UZ", scale_factor=-0.2),
    ]
    assert application_ret == 0
    assert load_application == StaticNonlinearLoadApplication(
        load_control=1,
        disp_type=2,
        displ=2000.0,
        monitor=1,
        dof=3,
        point_name="818",
        gdispl="Global",
    )
    assert (modal_case, modal_ret) == ("MODAL", 0)
    assert saved_ret == 0
    assert results_saved == StaticNonlinearResultsSaved(
        save_multiple_steps=True,
        min_saved_states=5,
        max_saved_states=200,
        positive_only=False,
    )

    set_loads = [
        LoadCaseLoad(load_type="Load", load_name="LIVE", scale_factor=1.0),
        LoadCaseLoad(load_type="Load", load_name="W0", scale_factor=0.6),
    ]
    assert set_static_nonlinear_initial_case(model, "NL", "1.0D") == 0
    assert set_static_nonlinear_geometric_nonlinearity(model, "NL", 1) == 0
    assert set_static_nonlinear_loads(model, "NL", set_loads) == 0
    assert set_static_nonlinear_load_application(
        model,
        "NL",
        StaticNonlinearLoadApplication(
            load_control=2,
            disp_type=1,
            displ=3000.0,
            monitor=1,
            dof=3,
            point_name="818",
            gdispl="Global",
        ),
    ) == 0
    assert set_static_nonlinear_modal_case(model, "NL", "MODAL") == 0
    assert set_static_nonlinear_results_saved(
        model,
        "NL",
        StaticNonlinearResultsSaved(
            save_multiple_steps=True,
            min_saved_states=10,
            max_saved_states=400,
            positive_only=True,
        ),
    ) == 0

    assert ("SetInitialCase", "NL", "1.0D") in model.LoadCases.StaticNonlinear.calls
    assert ("SetGeometricNonlinearity", "NL", 1) in model.LoadCases.StaticNonlinear.calls
    assert (
        "SetLoads",
        "NL",
        2,
        ["Load", "Load"],
        ["LIVE", "W0"],
        [1.0, 0.6],
    ) in model.LoadCases.StaticNonlinear.calls
    assert (
        "SetLoadApplication",
        "NL",
        2,
        1,
        3000.0,
        1,
        3,
        "818",
        "Global",
    ) in model.LoadCases.StaticNonlinear.calls
    assert ("SetModalCase", "NL", "MODAL") in model.LoadCases.StaticNonlinear.calls
    assert ("SetResultsSaved", "NL", True, 10, 400, True) in model.LoadCases.StaticNonlinear.calls


def test_buckling_load_wrappers_parse_getter_and_call_setter():
    model = FakeModel()

    loads, ret = get_buckling_loads(model, "Buck")

    assert ret == 0
    assert loads == [
        LoadCaseLoad(load_type="Load", load_name="DEAD", scale_factor=1.0),
        LoadCaseLoad(load_type="Load", load_name="W0", scale_factor=0.6),
    ]

    new_loads = [
        LoadCaseLoad(load_type="Load", load_name="DEAD", scale_factor=1.0),
        LoadCaseLoad(load_type="Load", load_name="LIVE", scale_factor=1.0),
    ]
    assert set_buckling_loads(model, "Buck", new_loads) == 0
    assert (
        "SetLoads",
        "Buck",
        2,
        ["Load", "Load"],
        ["DEAD", "LIVE"],
        [1.0, 1.0],
    ) in model.LoadCases.Buckling.calls
