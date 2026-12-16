"""The CI inventory is immutable history plus explicitly reviewed live matches."""

import csv
from pathlib import Path
from runpy import run_path

import pytest


SCRIPT = run_path(str(Path(__file__).resolve().parents[1] / "tools" / "audit_reads.py"))


@pytest.fixture(scope="module")
def inventory():
    return SCRIPT["audit"]()


def test_repository_matches_ledger(inventory):
    assert SCRIPT["check"](inventory) == []


def test_fingerprint_tracks_behavior_but_ignores_lines(tmp_path):
    src = tmp_path / "read.py"
    source = "def get_item(model):\n    return model.GetRaw()[0]\n"
    src.write_text(source)
    first, = SCRIPT["audit"](tmp_path)["findings"]
    assert first["risks"] == ["unchecked_index"]
    src.write_text("# moved\n\n" + source)
    second, = SCRIPT["audit"](tmp_path)["findings"]
    assert first["line"] != second["line"] and first["digest"] == second["digest"]
    src.write_text(source.replace("[0]", "[1]"))
    third, = SCRIPT["audit"](tmp_path)["findings"]
    assert third["digest"] != first["digest"]


def test_new_and_changed_read_paths_must_be_reviewed(tmp_path, inventory):
    (tmp_path / "unsafe.py").write_text(
        "def get_item(model):\n"
        "    try:\n        model.SetPresentUnits(1)\n        model.Analyze.RunAnalysis()\n"
        "        return model.GetRaw()[0]\n    except Exception:\n        return 0\n"
    )
    new, = SCRIPT["audit"](tmp_path)["findings"]
    assert set(new["risks"]) == {"catch_without_raise", "unit_change", "implicit_run", "unchecked_index"}
    first, *rest = inventory["findings"]
    for rows, expected in [([*inventory["findings"], new], "Review required"),
                           ([dict(first, digest="modified"), *rest], "Review required"),
                           ([dict(first, risks=["unit_change"]), *rest], "Review required"),
                           (rest, "Stale review")]:
        errors = SCRIPT["check"]({"findings": rows})
        assert len(errors) == 1 and expected in errors[0]


def test_fingerprint_preserves_type_params_text_in_string_literals(tmp_path):
    src = tmp_path / "read.py"
    source = "def get_item(model):\n    return model.GetRaw()[0], ', type_params=[]'\n"
    src.write_text(source)
    first, = SCRIPT["audit"](tmp_path)["findings"]
    src.write_text(source.replace(", type_params=[]", ""))
    second, = SCRIPT["audit"](tmp_path)["findings"]
    assert first["digest"] != second["digest"]


def test_history_and_decisions_cannot_silently_disappear(tmp_path, inventory):
    with SCRIPT["LEDGER"].open(encoding="utf-8-sig", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert len([r for r in rows if r["batch"] == "initial"]) == 274
    ledger = tmp_path / "ledger.csv"
    for edited in (rows[1:], [*rows, rows[0]], [dict(rows[0], decision="pending"), *rows[1:]],
                   [dict(rows[0], evidence=""), *rows[1:]], [dict(rows[0], original_risks="other"), *rows[1:]]):
        with ledger.open("w", encoding="utf-8", newline="") as fh:
            writer = csv.DictWriter(fh, fieldnames=SCRIPT["COLUMNS"])
            writer.writeheader()
            writer.writerows(edited)
        assert SCRIPT["check"](inventory, ledger)
