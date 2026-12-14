"""Offline bulk workflows exercise SDK validators against synthetic COM replies."""
from types import SimpleNamespace

import pytest

from PySap2000 import get_operation_contract
from PySap2000.database_tables import DatabaseTables, TABLE_KEYS
from PySap2000.exceptions import COMError


def test_assignments_preserve_partial_fixity_modifiers_and_name_order():
    from PySap2000 import bulk

    calls = []

    def releases(name):
        calls.append(name)
        return [True] * 6, [False] * 6, [0.1] * 6, [0.] * 6, 0

    m = SimpleNamespace(FrameObj=SimpleNamespace(
        GetNameList=lambda *_: (2, ["F1", "F2"], 0), GetReleases=releases,
        GetModifiers=lambda name, _: ([1., 2., 3., 4., 5., 6., 0., 8.], 0),
    ))
    assert list(bulk.read_frame_releases(m, iter(["F2", "F1", "F2"]))) == ["F2", "F1"]
    assert calls == ["F2", "F1"]
    assert bulk.read_frame_releases(m, "F1")["F1"].start_value[3] == 0.1
    rows = bulk.read_frame_modifiers(m)
    assert list(rows) == ["F1", "F2"]
    assert rows["F1"].inertia_33 == 6. and rows["F2"].mass == 0.
    with pytest.raises(ValueError, match="max_objects"):
        bulk.read_frame_releases(m, max_objects=1)
    assert calls == ["F2", "F1", "F1"]
    for reader in (bulk.read_frame_releases, bulk.read_frame_modifiers, bulk.read_point_restraints):
        assert get_operation_contract(reader).read_only
        assert reader(object(), []) == {}


@pytest.mark.parametrize("code", [0, 9])
def test_invalid_native_assignment_aborts_the_whole_read(code):
    from PySap2000 import bulk

    m = SimpleNamespace(PointObj=SimpleNamespace(
        GetRestraint=lambda n: ([True] * 6, 0) if n == "A" else ([1] * 6, code)))
    with pytest.raises(COMError) as error:
        bulk.read_point_restraints(m, ["A", "B"])
    assert error.value.details["object"] == "B"
    assert error.value.details["native_return_code"] == code


def test_restraint_projection_is_fresh_and_sparse_rows_use_native_evidence():
    from PySap2000 import bulk

    calls = []
    key = TABLE_KEYS.JOINT_RESTRAINTS
    value = ["No"]

    def display(table, fields, *_):
        calls.append(table)
        assert fields == ["Joint", "U1", "U2", "U3", "R1", "R2", "R3"]
        return 1, fields[::-1], 1, [*value, *(["Yes"] * 5), "P1"], 0

    m = SimpleNamespace(
        PointObj=SimpleNamespace(
            GetNameList=lambda *_: (2, ["P2", "P1"], 0),
            GetRestraint=lambda n: (calls.append(n) or [False] * 6, 0)),
        DatabaseTables=SimpleNamespace(
            GetAvailableTables=lambda *_: (calls.append("catalog") or 1, [key], [key], [1], 0),
            GetTableForDisplayArray=display),
    )
    with DatabaseTables.read_scope(m):
        result = bulk.read_point_restraints(m, source="table")
        assert list(result) == ["P2", "P1"]
        assert result["P1"] == (True,) * 5 + (False,)
        assert result["P2"] == (False,) * 6
        value[0] = "Yes"
        assert bulk.read_point_restraints(m, "P1", source="table")["P1"] == (True,) * 6
    assert calls == ["catalog", key, "P2", key]


@pytest.mark.parametrize("response", ["bad_flag", "duplicate", "missing_column", "failed"])
def test_bad_restraint_table_never_defaults_to_free_or_retries(response):
    from PySap2000 import bulk

    key = TABLE_KEYS.JOINT_RESTRAINTS

    def display(table, fields, *_):
        row = ["P", *(["No"] * 6)]
        if response == "bad_flag":
            row[2] = ""
        if response == "duplicate":
            return 1, fields, 2, row * 2, 0
        if response == "missing_column":
            return 1, fields[:-1], 1, row[:-1], 0
        return 1, fields, 1, row, 7 if response == "failed" else 0

    m = SimpleNamespace(DatabaseTables=SimpleNamespace(
        GetAvailableTables=lambda *_: (1, [key], [key], [1], 0),
        GetTableForDisplayArray=display))
    with pytest.raises(COMError) as error:
        bulk.read_point_restraints(m, "P", source="table")
    assert error.value.details["table_key"] == key


def _columns(*rows):
    return len(rows), *zip(*rows), 0


def test_load_group_query_per_kind_keeps_steps_values_and_name_filters():
    from PySap2000 import bulk

    calls = []

    def read(*rows):
        def native(name, *args):
            calls.append((name, args[-1]))
            return _columns(*rows)
        return native

    m = SimpleNamespace(
        PointObj=SimpleNamespace(
            GetLoadForce=read(*[(n, "D", i, "Local", 1., 2., 3., 4., 5., 6.)
                                for i, n in enumerate(["P1", "P2", "P1"])]),
            GetLoadDispl=read(("P1", "D", 5, "Global", 1., 2., 3., 4., 5., 6.))),
        FrameObj=SimpleNamespace(
            GetLoadPoint=read(("F", "D", 1, "Global", 10, .5, 2., 10.)),
            GetLoadDistributed=read(("F", "D", 1, "Global", 10, 0., 1., 0., 4., 8., 9.))),
        AreaObj=SimpleNamespace(
            GetLoadUniform=read(("A", "D", "Global", 10, 6.)),
            GetLoadWindPressure_1=read(("A", "D", 1, .5, 3))),
    )
    points = bulk.read_point_loads(m, "P1", group="SUPPORTS")
    assert [row.lc_step for row in points] == [0, 2, 5]
    assert points[0].csys == "Local" and points[2].r3 == 6.
    frames = bulk.read_frame_loads(m, kinds=["point", "distributed", "point"])
    assert frames[0].dist == 2. and frames[1].dist2 == 4.
    areas = bulk.read_area_loads(m, kinds=["uniform", "wind_pressure"])
    assert areas[0].value == 6. and areas[1].distribution_type == 3
    assert calls == [("SUPPORTS", 1)] * 2 + [("ALL", 1)] * 4
    for reader in (bulk.read_point_loads, bulk.read_frame_loads, bulk.read_area_loads):
        assert get_operation_contract(reader).read_only
        assert reader(object(), []) == reader(object(), kinds=[]) == []
        with pytest.raises(ValueError, match="kind"):
            reader(object(), kinds=["unsupported"])


def test_load_failure_and_limit_before_filter_do_not_return_a_partial_prefix():
    from PySap2000 import bulk

    m = SimpleNamespace(PointObj=SimpleNamespace(
        GetLoadForce=lambda *_: _columns(("P", "D", 1, "Local", 1., 2., 3., 4., 5., 6.)),
        GetLoadDispl=lambda *_: (0, *([None] * 10), 9),
    ))
    with pytest.raises(COMError) as error:
        bulk.read_point_loads(m)
    assert error.value.details["operation"] == "PointObj.GetLoadDispl"
    assert error.value.details["native_return_code"] == 9
    with pytest.raises(ValueError, match="max_rows"):
        bulk.read_point_loads(m, "other", max_rows=0)
    m.PointObj.GetLoadDispl = m.PointObj.GetLoadForce
    with pytest.raises(ValueError, match="max_rows"):
        bulk.read_point_loads(m, max_rows=1)


def test_combined_group_results_share_one_scope_and_keep_each_station_and_step():
    from PySap2000 import bulk
    from test_result_read_scope import FakeModel, assert_one_snapshot

    model = FakeModel()
    original = model.Results.Setup.state()
    calls = []

    def rows(kind, name, item, *_):
        calls.append((name, item))
        return model.rows(kind, "P1" if kind == "JointDispl" else "F1")

    model.Results.JointDispl = lambda *args: rows("JointDispl", *args)
    model.Results.FrameForce = lambda *args: rows("FrameForce", *args)
    model.payloads["FrameForce"] = _columns(*[
        (n, sta, n + "-elm", sta, "LIVE", "Step", i, 3., 0., 0., 0., 0., 0.)
        for i, (n, sta) in enumerate([("F1", .1), ("F2", .4), ("F1", .5)])
    ])
    result = bulk.read_results(model, points="P1", frames=["F1"], group="TEST", load_cases="LIVE")
    assert [r.load_case for r in result.point_displacements] == ["LIVE"]
    assert [(r.obj_sta, r.step_num) for r in result.frame_forces] == [(.1, 0), (.5, 2)]
    assert result.point_displacements[0].metadata.length_unit == "m"
    assert result.frame_forces[0].metadata.moment_unit == "kN*m"
    assert calls == [("TEST", 2)] * 2
    assert_one_snapshot(model)
    assert model.calls["GetPresentUnits"] == 1
    assert model.Results.Setup.state() == original


def test_result_wrappers_reuse_outer_scope_but_refresh_rows_and_skip_empty_filters():
    from PySap2000 import bulk
    from PySap2000.results import result_read_scope
    from test_result_read_scope import FakeModel, assert_one_snapshot

    model = FakeModel()
    with result_read_scope(model, load_combos=["COMB2"]):
        first = bulk.read_point_displacements(model, load_combos="COMB2")
        model.payloads["JointDispl"] = _columns(("P2", "J", "COMB2", "", 0., 7., 2., 3., 4., 5., 6.))
        second = bulk.read_point_displacements(model)
        assert (first[0].u1, second[0].u1) == (1., 7.)
        assert bulk.read_frame_forces(model)[0].load_case == "COMB2"
    assert_one_snapshot(model)
    assert model.calls["JointDispl"] == 2 and model.calls["FrameForce"] == 1
    assert model.calls["GetPresentUnits"] == 1
    for reader in (bulk.read_point_displacements, bulk.read_frame_forces):
        assert reader(object(), []) == []
        assert reader(object(), load_combos=[]) == []
        with pytest.raises(TypeError, match="max_rows"):
            reader(object(), max_rows=True)
        assert get_operation_contract(reader).read_only


def test_result_limit_and_native_failure_restore_selection():
    from PySap2000 import bulk
    from test_result_read_scope import FakeModel

    model = FakeModel()
    original = model.Results.Setup.state()
    with pytest.raises(ValueError, match="max_rows"):
        bulk.read_results(model, load_cases="LIVE", max_rows=1)
    assert model.Results.Setup.state() == original
    model.fail("FrameForce", ("ALL",))
    with pytest.raises(COMError):
        bulk.read_results(model, load_cases="LIVE")
    assert model.Results.Setup.state() == original
