"""All array-result readers reject malformed native success payloads."""

import ast
from dataclasses import fields
import importlib
import inspect
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

pytestmark = pytest.mark.smoke
from PySap2000.exceptions import COMError, ResultError

ROOT = Path(__file__).resolve().parents[1] / "src" / "PySap2000"
CONTRACTS = json.loads(
    (Path(__file__).parent / "fixtures/sap2000_26_contracts.json").read_text(
        encoding="utf-8"
    )
)["interfaces"]


def cases():
    output = []
    for path in (ROOT / "results").glob("*.py"):
        for node in ast.parse(path.read_text(encoding="utf-8-sig")).body:
            if not isinstance(node, ast.FunctionDef):
                continue
            for call in ast.walk(node):
                if not isinstance(call, ast.Call) or not isinstance(
                    call.func, ast.Attribute
                ):
                    continue
                key = "Results." + call.func.attr
                if key not in CONTRACTS:
                    continue
                values = [
                    p
                    for p in CONTRACTS[key]
                    if "out" in p["flags"] and "retval" not in p["flags"]
                ]
                if values and values[0]["name"] == "NumberResults":
                    output.append((path.stem, node.name, key, values))
    return output


CASES = cases()


def prepare(case, mode):
    module, name, key, columns = case
    function = getattr(importlib.import_module("PySap2000.results." + module), name)
    result = [1]
    expected = {}
    for index, column in enumerate(columns[1:], 1):
        if "BSTR" in column["type"]:
            value = f"{column['name']}:1"
        elif "VARIANT_BOOL" in column["type"]:
            value = True
        elif "c_int" in column["type"]:
            value = 100 + index
        else:
            value = float(100 + index)
        expected[column["name"].replace("_", "").lower()] = value
        result.append([value] if "SAFEARRAY" in column["type"] else value)
    result.append(0)
    if mode == "truncated":
        result = [1, [], 0]
    elif mode == "empty":
        result = (
            [0] + [[] if "SAFEARRAY" in p["type"] else 0 for p in columns[1:]] + [0]
        )
    elif mode == "error":
        result[-1] = 7
    elif isinstance(mode, int):
        # Corrupt exactly one scalar, preserving shape and the other native values.
        bad = 1.5 if "BSTR" in columns[mode]["type"] else "bad number"
        result[mode] = [bad] if "SAFEARRAY" in columns[mode]["type"] else bad
    signature = inspect.Signature(
        [
            inspect.Parameter(
                p["name"],
                inspect.Parameter.POSITIONAL_OR_KEYWORD,
                default=None
                if "out" in p["flags"] or "optional" in p["flags"]
                else inspect.Parameter.empty,
            )
            for p in CONTRACTS[key]
            if "in" in p["flags"]
        ]
    )

    def native(*args, **kwargs):
        signature.bind(*args, **kwargs)
        return result

    model = SimpleNamespace(
        Results=SimpleNamespace(**{key.split(".")[1]: native}),
        GetPresentUnits=lambda: 6,
    )
    args = [model]
    for p in list(inspect.signature(function).parameters.values())[1:]:
        if p.default is inspect.Parameter.empty:
            args.append(
                "Name:1"
                if name not in {"get_section_cut_analysis", "get_section_cut_design"}
                else "SCut:1"
            )
    return function, args, expected


@pytest.mark.parametrize("case", CASES, ids=lambda c: c[2])
def test_result_reader_uses_native_columns(case):
    function, args, expected = prepare(case, "normal")
    rows = function(*args)
    assert len(rows) == 1
    aliases = {"my": "parammy", "direction": "dir"}
    if name := case[1]:
        if name == "get_area_strain_shell":
            aliases.update({k: k + "top" for k in ("e11", "e22", "g12", "emax", "emin", "eangle", "evm")})
        if name in {"get_area_strain_shell", "get_area_strain_shell_layered"}:
            aliases.update({k: k + "avg" for k in ("g13", "g23", "gmax", "gangle")})
        if name == "get_area_stress_shell_layered":
            aliases.update({"s13": "s13avg", "s23": "s23avg", "smaxshear": "smaxavg", "sangleshear": "sangleavg"})
        if name == "get_base_react_with_centroid":
            aliases.update({axis + "centroid" + force: axis + "centroidfor" + force for axis in "xyz" for force in ("fx", "fy", "fz")})
        if name == "get_generalized_displ":
            aliases.update({"name": "gd", "doftype": "dtype"})
        if name.startswith("get_section_cut_"):
            aliases["name"] = "scut"
        if name == "get_assembled_joint_mass":
            aliases["elm"] = "pointelm"
    unavailable = {
        "get_joint_resp_spec": {"step_type", "step_num", "u1", "u2", "u3", "r1", "r2", "r3"},
        "get_assembled_joint_mass": {"obj"},
    }.get(case[1], set())
    for field in fields(rows[0]):
        if field.name == "metadata":
            continue
        if field.name in unavailable:
            assert getattr(rows[0], field.name) is None, field.name
            continue
        key = field.name.replace("_", "").lower()
        key = aliases.get(key, key)
        assert key in expected, f"Missing independent native mapping for {case[1]}.{field.name}"
        assert getattr(rows[0], field.name) == expected[key], field.name


@pytest.mark.parametrize("case", CASES, ids=lambda c: c[2])
def test_result_reader_rejects_truncated_success(case):
    function, args, _ = prepare(case, "truncated")
    with pytest.raises(ResultError):
        function(*args)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c[2])
def test_result_reader_rejects_wrong_column_types(case):
    for index in range(1, len(case[3])):
        function, args, _ = prepare(case, index)
        with pytest.raises(ResultError) as error:
            function(*args)
        assert error.value.details["index"] == index
        assert error.value.details["operation"] == case[2]



@pytest.mark.parametrize("case", CASES, ids=lambda c: c[2])
def test_result_reader_accepts_zero_rows(case):
    function, args, _ = prepare(case, "empty")
    assert function(*args) == []


@pytest.mark.parametrize("case", CASES, ids=lambda c: c[2])
def test_result_reader_does_not_parse_failure_as_data(case):
    function, args, _ = prepare(case, "error")
    with pytest.raises(COMError) as error:
        function(*args)
    assert error.value.details["native_return_code"] == 7
    assert error.value.details["operation"] == case[2]


def test_known_result_reader_count_is_not_silently_reduced():
    assert len(CASES) == 38
