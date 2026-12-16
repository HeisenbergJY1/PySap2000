"""Inventory potential silent read failures. Use --check for CI or --json to inspect candidates."""

import argparse
import ast
import csv
import hashlib
import json
from collections import Counter
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "src" / "PySap2000"


def local_nodes(node):
    for child in ast.iter_child_nodes(node):
        if not isinstance(child, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            yield child
            yield from local_nodes(child)


def stable_ast_dump(node):
    """Ignore the empty ``type_params`` field added to AST nodes in Python 3.12."""
    tree = deepcopy(node)
    for child in ast.walk(tree):
        if getattr(child, "type_params", None) == []:
            del child.type_params
    return ast.dump(tree)


LEDGER = Path(__file__).with_name("read_audit.csv")


def indexes_unchecked_reply(nodes, calls):
    """Flag direct subscripting of a native getter result without a local check."""
    if any(getattr(c.func, "id", "") in {
        "required_fields", "com_ret", "readback_data", "result_count", "design_result_count",
        "required_rows", "com_data", "native_return_code",
    } for c in calls):
        return False

    def getter(expr):
        return (isinstance(expr, ast.Call) and isinstance(expr.func, ast.Attribute)
                and expr.func.attr.startswith(("Get", "Count")))

    replies = {target.id for node in nodes if isinstance(node, ast.Assign) and getter(node.value)
               for target in node.targets if isinstance(target, ast.Name)}
    return any(isinstance(node, ast.Subscript) and (
        getter(node.value) or getattr(node.value, "id", None) in replies
    ) for node in nodes)


def audit(root=ROOT):
    report = []
    files = 0
    for path in sorted(root.rglob("*.py")):
        files += 1
        tree = ast.parse(path.read_text("utf-8-sig"))
        owners = {
            child: parent.name
            for parent in ast.walk(tree)
            if isinstance(parent, ast.ClassDef)
            for child in parent.body
        }
        for fn in ast.walk(tree):
            if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            nodes = list(local_nodes(fn))
            calls = [n for n in nodes if isinstance(n, ast.Call)]
            native = sorted(
                {
                    n.func.attr
                    for n in calls
                    if isinstance(n.func, ast.Attribute) and n.func.attr.startswith(("Get", "Count"))
                }
            )
            names = {getattr(c.func, "id", getattr(c.func, "attr", "")) for c in calls}
            read = fn.name.startswith(("get_", "read_", "is_", "has_", "_get", "_read"))
            risks = []
            if "com_data" in names:
                risks.append("legacy_unpack")
            if read or native or risks:
                if any(
                    isinstance(n, ast.ExceptHandler)
                    and (not n.type or getattr(n.type, "id", "") in ("Exception", "BaseException"))
                    and not any(isinstance(t, ast.Raise) for t in local_nodes(n))
                    for n in nodes
                ):
                    risks.append("catch_without_raise")
                if read and names & {
                    "SetPresentUnits",
                    "SetPresentUnits_2",
                    "set_units",
                    "set_present_units",
                    "temporary_units",
                }:
                    risks.append("unit_change")
                if read and names & {"RunAnalysis", "run_analysis", "calculate", "StartDesign"}:
                    risks.append("implicit_run")
                if native and "zip" in names and not names & {"required_fields", "required_rows"}:
                    risks.append("check_parallel_arrays")
                if any(
                    isinstance(n, ast.Expr)
                    and isinstance(n.value, ast.Call)
                    and isinstance(n.value.func, ast.Attribute)
                    and n.value.func.attr in native
                    for n in nodes
                ):
                    risks.append("discarded_read")
                if native and indexes_unchecked_reply(nodes, calls):
                    risks.append("unchecked_index")
                if risks:
                    report.append(
                        dict(
                            file=path.relative_to(root).as_posix(),
                            line=fn.lineno,
                            function=(owners[fn] + "." if fn in owners else "") + fn.name,
                            risks=risks,
                            digest=hashlib.sha256(stable_ast_dump(fn).encode()).hexdigest()[:20],
                            native=native,
                        )
                    )
    return dict(
        files=files,
        candidates=len(report),
        counts=dict(Counter(r for f in report for r in f["risks"])),
        findings=report,
    )


# Preserve the identities and original rule sets of the 274 initial and two
# supplemental records. A new review uses batch=future, never a bulk reset.
HISTORY = "30db392bf17b93af4c2787e96848daf7f95109135fd7e20b780249b717a30c54"
COLUMNS = ("batch", "file", "function", "original_risks", "native", "decision", "evidence",
           "remaining", "digest")
KEPT = {"validated_result", "validated_options", "diagnostic", "cleanup", "local_calculation", "ui"}
CLOSED = {"strict_read", "delegated", "checked_edit"}


def check(report, ledger=LEDGER):
    """Reject unknown patterns, stale reviews, changed bodies and incomplete history."""
    with ledger.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != COLUMNS:
            return ["Unexpected review ledger columns"]
        rows = list(reader)
    expected = {}
    seen = set()
    errors = []
    history = []
    batches = Counter()
    for row in rows:
        key = row["file"], row["function"]
        if (None in row or not all(v and v.strip() for v in row.values()) or key in seen
                or row["batch"] not in {"initial", "extended", "future"}
                or row["evidence"] == "-"):
            errors.append(f"Invalid or duplicate review: {key}")
            continue
        seen.add(key)
        if row["batch"] != "future":
            history.append("\t".join((*key, row["original_risks"])))
            batches[row["batch"]] += 1
        if row["remaining"] == "-":
            if row["decision"] not in CLOSED or row["digest"] != "-":
                errors.append(f"Invalid closed review: {key}")
        else:
            if row["decision"] not in KEPT:
                errors.append(f"Missing review decision: {key}")
            expected[key] = row
    signature = hashlib.sha256("\n".join(sorted(history)).encode()).hexdigest()
    if signature != HISTORY or batches != {"initial": 274, "extended": 2}:
        errors.append("Historical inventory changed. Preserve all 274 initial and two extended reviews.")
    for finding in report["findings"]:
        key = finding["file"], finding["function"]
        row = expected.pop(key, None)
        if (not row or row["digest"] != finding["digest"]
                or row["remaining"] != "|".join(finding["risks"])):
            errors.append(f"Review required: {key} {finding['risks']} {finding['digest']}")
    errors.extend(f"Stale review: {key}" for key in expected)
    return errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    result = audit()
    if args.check:
        errors = check(result)
        if errors:
            raise SystemExit("\n".join(errors))
        print(f"{result['files']} files, {result['candidates']} reviewed matches, 274 + 2 historical entries verified.")
    elif args.json:
        print(json.dumps(result, indent=2))
    else:
        for row in result.pop("findings"):
            print("{file}:{line} {function}:".format(**row), ", ".join(row["risks"]))
        print(result)
