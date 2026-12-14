"""Contracts for assignment reads, regardless of the global logging policy."""

import importlib
import json
import runpy
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from PySap2000 import config
from PySap2000.exceptions import COMError
from PySap2000.loading import LoadPattern, MassSource
from PySap2000.loads.point_load import get_point_load_force

ROOT = Path(__file__).resolve().parents[1]
CONTRACTS = json.loads((ROOT / "tests_unit/fixtures/sap2000_26_contracts.json").read_text("utf8"))[
    "interfaces"
]


def load_getters():
    for kind in ("frame", "area", "point", "cable", "link"):
        module = importlib.import_module(f"PySap2000.loads.{kind}_load")
        prefix = f"get_{kind}_load_"
        for name, getter in vars(module).items():
            if name.startswith(prefix):
                method = "GetLoad" + name[len(prefix) :].title().replace("_", "")
                if method == "GetLoadWindPressure":
                    method += "_1"
                yield pytest.param(kind.title() + "Obj", method, getter, id=name)


def example_value(field):
    name=field["name"]
    if "out" not in field["flags"]:
        return None
    if name in {"FrameName","AreaName","PointName","CableName","LinkName","LoadPat","CSys","PatternName","MyName"}:
        return "X"
    if "c_double" in field.get("type", "").lower():
        return 1.0
    if name in {"DOF1","DOF2","DOF3","DOF4","DOF5","DOF6"}:
        return True
    if name == "NumberItems":
        return 1
    if field.get("type","").lower() in {"bool","boolean"}:
        return True
    if field.get("type","").lower() in {"string","bstr"}:
        return "X"
    return 1


@pytest.mark.parametrize("branch,method,getter", list(load_getters()))
def test_load_arrays_are_all_or_nothing(monkeypatch, branch, method, getter):
    monkeypatch.setattr(config, "strict_mode", False)
    operation = branch + "." + method
    columns = [f for f in CONTRACTS[operation] if "out" in f["flags"] and f["name"] not in {"NumberItems", "pRetVal"}]
    names = [f["name"] for f in columns]
    model = NS(**{branch: NS(**{method: lambda *a: reply})})
    reply = (0, *([None] * len(names)), 0)
    assert getter(model, "X") == []

    values = [example_value(field) for field in columns]
    reply = (1, *([value] for value in values), 0)
    assert len(getter(model, "X")) == 1, operation

    for index in range(len(names)):
        malformed = [[example_value(field)] for field in columns]
        malformed[index] = []
        reply = (1, *malformed, 0)
        with pytest.raises(COMError) as error:
            getter(model, "X")
        assert error.value.details["operation"] == operation
        assert error.value.details["object"] == "X"

    for reply in [
        (0, *([[]] * len(names)), 17),
        (1, *([[]] * len(names)), 0),
        (False, *([[]] * len(names)), 0),
        (0, 0),
    ]:
        with pytest.raises(COMError) as error:
            getter(model, "X")
        assert error.value.details["operation"] == operation
        assert error.value.details["object"] == "X"
        assert error.value.details["native_return_code"] == reply[-1]


def test_no_partial_load_list_or_invented_zeros():
    last = [0, 0]
    model = NS(
        PointObj=NS(
            GetLoadForce=lambda *a: (
                2,
                ["P"] * 2,
                ["D"] * 2,
                [0] * 2,
                ["Global"] * 2,
                *([[0] * 2] * 5),
                last,
                0,
            )
        )
    )
    assert [v.m3 for v in get_point_load_force(model, "P")] == [0, 0]
    for last in ([0], [0, float("nan")], [0, False], [0, None], [0, 0, 0]):
        with pytest.raises(COMError):
            get_point_load_force(model, "P")


@pytest.mark.parametrize("patterns,factors", [(None, None), ([], []), ((None,), (0.0,))])
def test_empty_mass_source_loads(patterns, factors):
    reply = (True, True, False, True, 0, patterns, factors, 0)
    source = MassSource.get_by_name(NS(SourceMass=NS(GetMassSource=lambda *args: reply)), "MSSSRC1")
    assert source == MassSource(name="MSSSRC1", is_default=True)


@pytest.mark.parametrize("count,patterns,factors,code", [
    (0, ("DEAD",), (0.0,), 0), (0, (None,), (1.0,), 0), (0, (None,), (False,), 0),
    (False, (None,), (0.0,), 0), (1, (None,), (0.0,), 0), (0, (None,), (0.0,), 6),
])
def test_empty_mass_source_sentinel_is_strict(count, patterns, factors, code):
    reply = (True, True, False, True, count, patterns, factors, code)
    with pytest.raises(COMError) as error:
        MassSource.get_by_name(NS(SourceMass=NS(GetMassSource=lambda *args: reply)), "MSSSRC1")
    assert error.value.details["native_return_code"] == code


def test_definition_read_does_not_publish_half_a_definition():
    pattern = LoadPattern("D", self_weight_multiplier=4)
    mass = MassSource("S")
    mass.add_load("D", 3)
    model = NS(
        LoadPatterns=NS(GetLoadType=lambda *a: (1, 0), GetSelfWTMultiplier=lambda *a: (0.0, 15)),
        SourceMass=NS(GetMassSource=lambda *a: (False, False, True, False, 2, ["D"], [0.0], 0)),
    )
    with pytest.raises(COMError) as failure:
        pattern._get(model)
    assert failure.value.details["native_return_code"] == 15 and pattern.self_weight_multiplier == 4
    with pytest.raises(COMError):
        mass._get(model)
    assert mass.loads[0].scale_factor == 3
    model.LoadPatterns.GetLoadType = lambda *a: (999, 0)
    with pytest.raises(COMError, match="GetLoadType"):
        LoadPattern.get_by_name(model, "D")


@pytest.mark.parametrize("kind", ["point", "area", "frame", "cable"])
def test_zero_mass_is_not_an_error(kind):
    read = getattr(importlib.import_module(f"PySap2000.{kind}.mass"), f"get_{kind}_mass")
    api = NS(GetMass=lambda *a: reply)
    model = NS(**{kind.title() + "Obj": api})
    zero = [0] * 6 if kind == "point" else 0
    reply = (zero, 0)
    actual = read(model, "X")
    assert (actual.m1 if kind == "point" else actual) == 0
    for reply in ((zero, 7), (None, 0), (0,), (False, 0)):
        with pytest.raises(COMError, match="GetMass"):
            read(model, "X")


def test_audit_guards_migrated_readers():
    audit = runpy.run_path(str(ROOT / "scripts/audit_reads.py"))["audit"]
    report = audit()
    assert report["files"] > 200
    assert not [
        r
        for r in report["findings"]
        if r["file"].startswith("loads/")
        or r["file"]
        in ("frame/property.py", "area/property.py", "loading/load_pattern.py", "loading/mass_source.py")
        or r["file"].endswith("/mass.py")
    ]
