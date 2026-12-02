"""Offline checks against the SAP2000 26 native COM signatures.

The fixture is a checked-in snapshot, so neither COM nor SAP2000 is needed.
This catches incorrect argument counts; it does not claim runtime coverage.
"""

import ast
import json
from pathlib import Path

import pytest

pytestmark = pytest.mark.smoke

ROOT = Path(__file__).resolve().parents[1] / "src" / "PySap2000"
CONTRACTS = json.loads(
    (Path(__file__).parent / "fixtures/sap2000_26_contracts.json").read_text(
        encoding="utf-8"
    )
)["interfaces"]
EXCLUDED = {
    "tests",
    "tests_unit",
    "tests_pure",
    "tests_live",
    "docs",
    "examples",
    "scripts",
    "build",
    ".venv",
    ".git",
    ".codex",
    "__pycache__",
}


def _calls():
    groups = {}
    for path in ROOT.rglob("*.py"):
        relative = path.relative_to(ROOT)
        if any(
            part in EXCLUDED or part.endswith(".egg-info") for part in relative.parts
        ):
            continue
        issues = []
        checked = 0
        tree = ast.parse(path.read_text(encoding="utf-8-sig"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            parts = []
            value = node.func
            while isinstance(value, ast.Attribute):
                parts.insert(0, value.attr)
                value = value.value
            key = next(
                (
                    ".".join(parts[i:])
                    for i in range(len(parts))
                    if ".".join(parts[i:]) in CONTRACTS
                ),
                None,
            )
            if (
                key is None
                or any(isinstance(arg, ast.Starred) for arg in node.args)
                or any(kw.arg is None for kw in node.keywords)
            ):
                continue
            checked += 1
            params = [p for p in CONTRACTS[key] if "in" in p["flags"]]
            # comtypes can provide placeholders for omitted [in, out] values.
            required = sum(
                "optional" not in p["flags"] and "out" not in p["flags"] for p in params
            )
            supplied = len(node.args) + len(node.keywords)
            if not required <= supplied <= len(params):
                issues.append(
                    f"{relative}:{node.lineno} {key}: {supplied} arguments, expected {required}..{len(params)}"
                )
        if checked:
            groups[str(relative)] = issues
    return groups


CALLS = _calls()


@pytest.mark.parametrize("source", sorted(CALLS))
def test_native_call_argument_counts(source):
    assert not CALLS[source], "\n".join(CALLS[source])


def test_no_unknown_native_methods():
    unknown = []
    roots = {key.split(".")[0] for key in CONTRACTS if "." in key}
    for path in ROOT.rglob("*.py"):
        relative = path.relative_to(ROOT)
        if any(part in EXCLUDED or part.endswith(".egg-info") for part in relative.parts):
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8-sig"))):
            if not isinstance(node, ast.Call):
                continue
            parts, value = [], node.func
            while isinstance(value, ast.Attribute):
                parts.insert(0, value.attr)
                value = value.value
            native = next((".".join(parts[i:]) for i, part in enumerate(parts) if part in roots), None)
            if native and native not in CONTRACTS:
                unknown.append(f"{relative}:{node.lineno}: {native}")
    assert not unknown, "Native methods missing from the verified signature catalog:\n" + "\n".join(unknown)
