"""Check documented Python APIs without executing examples or opening SAP2000.

Package imports happen in fixtures/test bodies, after the offline COM guard is
installed. Argument expressions are never evaluated; only their call shapes are
bound to real Python signatures. The receiver map covers the documented local
variables, not live instances.
"""

from __future__ import annotations

import ast
import builtins
from dataclasses import dataclass
import importlib
import inspect
import logging
from pathlib import Path

import pytest


pytestmark = pytest.mark.smoke
ROOT = Path(__file__).resolve().parents[1]
ARGUMENT = object()


@dataclass(frozen=True)
class Example:
    document: str
    line: int
    source: str

    @property
    def label(self):
        return f"{self.document}:{self.line}"


def _python_examples(document):
    examples = []
    start = None
    lines = []
    for number, line in enumerate(
        (ROOT / document).read_text(encoding="utf-8-sig").splitlines(), 1
    ):
        if start is None and line.strip() == "```python":
            start = number + 1
            lines = []
        elif start is not None and line.strip() == "```":
            examples.append(Example(document, start, "\n".join(lines)))
            start = None
        elif start is not None:
            lines.append(line)
    assert start is None, f"{document}: unterminated Python fence"
    assert examples, f"{document}: no Python examples found"
    return examples


EXAMPLES = _python_examples("README.md") + _python_examples("tests_unit/fixtures/api_contracts.md")
for document in ("AGENTS.md", "docs/EXAMPLES.md"):
    if (ROOT / document).is_file():
        covered = {case.source for case in EXAMPLES}
        EXAMPLES.extend(case for case in _python_examples(document) if case.source not in covered)


def _parse(example):
    tree = ast.parse(example.source, filename=example.label)
    # Compile only: this also catches syntax errors such as top-level return.
    compile(tree, example.label, "exec")
    return tree


def _imports(tree):
    symbols = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            assert not node.level, "Examples must use absolute public imports"
            module = importlib.import_module(node.module)
            for alias in node.names:
                assert alias.name != "*", "Use explicit imports in examples"
                symbols[alias.asname or alias.name] = getattr(module, alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                module = importlib.import_module(alias.name)
                symbols[alias.asname or alias.name.split(".")[0]] = (
                    module if alias.asname else importlib.import_module(alias.name.split(".")[0])
                )
    return symbols


@pytest.fixture
def receivers():
    # Lazy imports let tests_unit/conftest.py block COM before package loading.
    from PySap2000 import Application, OperationResult
    from PySap2000.database_tables import TableData
    from PySap2000.global_parameters import UnitConversion
    from PySap2000.results import FrameResults, PointResults
    from PySap2000.structure_core import Frame
    from PySap2000.visualization.rhino import RhinoPreview

    return {
        "app": Application,
        "point_results": PointResults,
        "frame_results": FrameResults,
        "data": TableData,
        "units": UnitConversion,
        "log": logging.Logger,
        "preview": RhinoPreview,
        "frame": Frame,
        "result": OperationResult,
    }


def _check_calls(tree, receivers):
    symbols = _imports(tree)
    local_functions = {
        node.name: node for node in ast.walk(tree)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    }
    defined = set(symbols) | set(local_functions) | {"app", "model"} | set(vars(builtins))
    defined.update(
        node.id for node in ast.walk(tree)
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store)
    )
    defined.update(node.name for node in ast.walk(tree) if isinstance(node, ast.ExceptHandler) and node.name)
    for function in local_functions.values():
        defined.update(argument.arg for argument in (*function.args.posonlyargs, *function.args.args,
                                                       *function.args.kwonlyargs))
        if function.args.vararg:
            defined.add(function.args.vararg.arg)
        if function.args.kwarg:
            defined.add(function.args.kwarg.arg)

    local_receivers = dict(receivers)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            value = node.value
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if isinstance(value, (ast.List, ast.ListComp)) or (isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "list"):
                local_receivers.update({target.id: list for target in targets if isinstance(target, ast.Name)})
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load):
            assert node.id in defined, f"Undefined example name: {node.id}"

    checked = 0
    for call in (node for node in ast.walk(tree) if isinstance(node, ast.Call)):
        function = call.func
        prefix = []
        if isinstance(function, ast.Name):
            if function.id in vars(builtins):
                continue
            if function.id in local_functions:
                local = local_functions[function.id]
                positional = [*local.args.posonlyargs, *local.args.args]
                defaults = local.args.defaults
                parameters = []
                for index, argument in enumerate(positional):
                    default_index = index - (len(positional) - len(defaults))
                    default = inspect.Parameter.empty if default_index < 0 else ARGUMENT
                    kind = (inspect.Parameter.POSITIONAL_ONLY if index < len(local.args.posonlyargs)
                            else inspect.Parameter.POSITIONAL_OR_KEYWORD)
                    parameters.append(inspect.Parameter(argument.arg, kind, default=default))
                if local.args.vararg:
                    parameters.append(inspect.Parameter(local.args.vararg.arg, inspect.Parameter.VAR_POSITIONAL))
                for argument, default in zip(local.args.kwonlyargs, local.args.kw_defaults):
                    parameters.append(inspect.Parameter(argument.arg, inspect.Parameter.KEYWORD_ONLY,
                                                        default=inspect.Parameter.empty if default is None else ARGUMENT))
                if local.args.kwarg:
                    parameters.append(inspect.Parameter(local.args.kwarg.arg, inspect.Parameter.VAR_KEYWORD))
                target = inspect.Signature(parameters)
            else:
                assert function.id in symbols, f"Unsupported example call: {ast.unparse(function)}"
                target = symbols[function.id]
        else:
            assert isinstance(function, ast.Attribute), (
                f"Unsupported example call: {ast.unparse(function)}"
            )
            receiver = function.value
            if isinstance(receiver, ast.Name) and receiver.id in symbols:
                target = getattr(symbols[receiver.id], function.attr)
            else:
                if isinstance(receiver, ast.Name):
                    assert receiver.id in local_receivers, f"Unknown example receiver: {receiver.id}"
                    owner = local_receivers[receiver.id]
                else:
                    # Resolve Reader(model).method without constructing Reader.
                    assert isinstance(receiver, ast.Call) and isinstance(receiver.func, ast.Name), (
                        f"Unsupported example receiver: {ast.unparse(receiver)}"
                    )
                    owner = symbols.get(receiver.func.id)
                    assert inspect.isclass(owner), f"Not a class: {receiver.func.id}"
                descriptor = inspect.getattr_static(owner, function.attr)
                target = getattr(owner, function.attr)
                if not isinstance(descriptor, (staticmethod, classmethod)):
                    prefix = [ARGUMENT]

        assert callable(target) or isinstance(target, inspect.Signature), f"Not callable: {ast.unparse(function)}"
        assert not any(isinstance(arg, ast.Starred) for arg in call.args)
        assert all(keyword.arg is not None for keyword in call.keywords)
        signature = target if isinstance(target, inspect.Signature) else inspect.signature(target)
        signature.bind(
            *prefix,
            *[ARGUMENT for _ in call.args],
            **{keyword.arg: ARGUMENT for keyword in call.keywords},
        )
        checked += 1
    return checked


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda example: example.label)
def test_documented_python_syntax(example):
    _parse(example)


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda example: example.label)
def test_documented_python_imports(example):
    _imports(_parse(example))


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda example: example.label)
def test_documented_api_methods_and_signatures(example, receivers):
    assert _check_calls(_parse(example), receivers) > 0


@pytest.mark.parametrize(
    ("source", "error"),
    [
        ("from PySap2000.loads import PointLoad", AttributeError),
        (
            'from PySap2000.structure_core import Point\nPoint(no=1, unknown=0)',
            TypeError,
        ),
        ('frame_results = None\nframe_results.get_forces("1", load_case="DEAD")', AttributeError),
        ('frame_results = None\nframe_results.forces("1", load_case="DEAD")', TypeError),
        ('frame = None\nframe.is_loaded()', TypeError),
        ('result = None\nresult.to_dict(unknown=True)', TypeError),
        ('units = None\nunits.convert(5)', TypeError),
        (
            'from PySap2000.loads import set_point_load_force\n'
            'set_point_load_force(model, "2", "DEAD", fz=-10.0)',
            TypeError,
        ),
        (
            'from PySap2000.loads import set_point_load_force\n'
            'set_point_load_force(model, "2", "DEAD")',
            TypeError,
        ),
        (
            'from PySap2000.design import get_steel_summary_results\n'
            'get_steel_summary_results(model, "ALL", ItemType.GROUP)',
            AssertionError,
        ),
        (
            'from PySap2000.database_tables import DatabaseTables\n'
            'DatabaseTables.read_scope()',
            TypeError,
        ),
        (
            'from PySap2000.database_tables import DatabaseTables\n'
            'DatabaseTables.read_scope(model, cache_rows=True)',
            TypeError,
        ),
        (
            'from PySap2000.structure_core import Frame\n'
            'Frame.get_by_name(model, "1", False, False)',
            TypeError,
        ),
        (
            'from PySap2000.results import FrameResults\n'
            'FrameResults(model).get_forces("BEAM")',
            AttributeError,
        ),
        (
            'from PySap2000.results import FrameResults\n'
            'FrameResults(model).forces("BEAM", load_case="DEAD")',
            TypeError,
        ),
        (
            'from PySap2000.results import result_read_scope\n'
            'result_read_scope(model, load_case="DEAD")',
            TypeError,
        ),
        (
            'data = None\ndata.iter_rows(fields=["Joint"])',
            TypeError,
        ),
        (
            'data = None\ndata.iter_dicts(["Joint"], ["XorR"])',
            TypeError,
        ),
    ],
)
def test_example_checks_reject_stale_calls(source, error, receivers):
    with pytest.raises(error):
        _check_calls(ast.parse(source), receivers)


def test_chained_result_examples_never_construct_or_query_models(monkeypatch, receivers):
    from functools import wraps

    from PySap2000 import results

    def prohibit_call(owner, name):
        original = getattr(owner, name)

        @wraps(original)
        def forbidden(*args, **kwargs):
            raise AssertionError(f"Example checker executed {name}")

        monkeypatch.setattr(owner, name, forbidden)

    for owner, name in (
        (results, "result_read_scope"),
        (results.PointResults, "__init__"),
        (results.PointResults, "get_displacement"),
        (results.FrameResults, "__init__"),
        (results.FrameResults, "forces"),
    ):
        prohibit_call(owner, name)

    source = (
        "from PySap2000.results import PointResults, FrameResults, result_read_scope\n"
        "with result_read_scope(model, load_cases=['DEAD']):\n"
        "    displacement = PointResults(model).get_displacement('1')\n"
        "    forces = FrameResults(model).forces('BEAM')\n"
    )
    assert _check_calls(ast.parse(source), receivers) == 5
