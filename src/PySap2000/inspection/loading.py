"""Model-wide load definition and analysis diagnostics; no result selection or solver calls."""

from __future__ import annotations

from ..analyze.enums import CaseStatus
from ..com_helper import read_name_list
from ..loading.load_case import LoadCase
from ..loading.load_combination import ComboCaseType
from .reads import (
    read_case_loads,
    read_case_status,
    read_combo_members,
    read_run_flags,
    read_self_weight,
)
from .types import LOAD_CHECKS, Check

CASE_LOADS = (Check.PATTERN_REFERENCES, Check.EMPTY_LOAD_CASES, Check.UNREFERENCED_PATTERNS)
COMBOS = (Check.COMBINATION_REFERENCES, Check.EMPTY_COMBINATIONS)
FLAGS = (Check.NO_ENABLED_CASES, Check.UNFINISHED_CASES)


def check_patterns(run, cases):
    patterns = None
    if run.wants(Check.PATTERN_REFERENCES, Check.MULTIPLE_SELF_WEIGHT_PATTERNS, Check.UNREFERENCED_PATTERNS):
        patterns = run.read(
            (Check.PATTERN_REFERENCES, Check.MULTIPLE_SELF_WEIGHT_PATTERNS, Check.UNREFERENCED_PATTERNS),
            "Load patterns",
            lambda model: set(read_name_list(model, "LoadPatterns")),
        )
    if patterns is not None:
        run.assessed(Check.PATTERN_REFERENCES)
        if not patterns:
            run.found(Check.PATTERN_REFERENCES, "model", [], pattern_count=0)
        if run.wants(Check.MULTIPLE_SELF_WEIGHT_PATTERNS):
            weighted = {}
            for name in sorted(patterns):
                value = run.read(
                    (Check.MULTIPLE_SELF_WEIGHT_PATTERNS,),
                    f"Pattern {name} self-weight",
                    read_self_weight,
                    name,
                )
                if value is not None:
                    run.assessed(Check.MULTIPLE_SELF_WEIGHT_PATTERNS)
                    if value != 0:
                        weighted[name] = value
            if len(weighted) > 1:
                run.found(
                    Check.MULTIPLE_SELF_WEIGHT_PATTERNS, "load_pattern", list(weighted), multipliers=weighted
                )
    if cases is None or not run.wants(*CASE_LOADS):
        return
    used = set()
    complete = True
    for name in sorted(cases):
        items = run.read(
            CASE_LOADS, f"Case {name}: unsupported type or unreadable loads", read_case_loads, name
        )
        if items is None:
            complete = False
            continue
        run.assessed(Check.EMPTY_LOAD_CASES)
        if not items:
            run.found(Check.EMPTY_LOAD_CASES, "load_case", [name], entry_count=0)
        refs = {item.load_name for item in items if item.load_type.casefold() == "load"}
        used.update(refs)
        if patterns is not None:
            run.assessed(Check.PATTERN_REFERENCES, len(refs))
            for ref in sorted(refs - patterns):
                run.found(Check.PATTERN_REFERENCES, "load_case", [name], missing_pattern=ref)
    if complete and patterns is not None:
        run.assessed(Check.UNREFERENCED_PATTERNS, len(patterns))
        for name in sorted(patterns - used):
            run.found(Check.UNREFERENCED_PATTERNS, "load_pattern", [name], inspected_case_count=len(cases))


def check_combos(run, cases):
    combos = run.read(COMBOS, "Combination catalog", lambda model: set(read_name_list(model, "RespCombo")))
    if combos is None:
        return
    for name in sorted(combos):
        members = run.read(COMBOS, f"Combination {name}", read_combo_members, name)
        if members is None:
            continue
        run.assessed(Check.EMPTY_COMBINATIONS)
        if not members:
            run.found(Check.EMPTY_COMBINATIONS, "combination", [name], entry_count=0)
        for index, member in enumerate(members):
            ref = member.case_name
            is_combo = member.case_type == ComboCaseType.LOAD_COMBO
            catalog = combos if is_combo else cases
            if catalog is None:
                continue
            run.assessed(Check.COMBINATION_REFERENCES)
            if ref not in catalog or (is_combo and ref == name):
                run.found(
                    Check.COMBINATION_REFERENCES,
                    "combination",
                    [name],
                    reference=ref,
                    index=index,
                    reference_type="combination" if is_combo else "case",
                )


def check_analysis(run, cases):
    flags = run.read(FLAGS, "Analysis run flags", read_run_flags, cases)
    if flags is None:
        return
    enabled = sorted(n for n, flag in flags.items() if flag)
    run.assessed(Check.NO_ENABLED_CASES)
    if not enabled:
        run.found(Check.NO_ENABLED_CASES, "model", [], enabled_count=0, case_count=len(cases))
    elif run.wants(Check.UNFINISHED_CASES):
        status = run.read((Check.UNFINISHED_CASES,), "Analysis status", read_case_status, cases)
        if status is not None:
            for name in enabled:
                run.assessed(Check.UNFINISHED_CASES)
                if status[name] != CaseStatus.FINISHED:
                    run.found(
                        Check.UNFINISHED_CASES, "load_case", [name], status=status[name].name, enabled=True
                    )


def check_loading(run):
    if run.local:
        run.gap(LOAD_CHECKS, "Model-wide load and analysis checks require all scope.")
        return
    cases = None
    case_rules = (*CASE_LOADS, Check.COMBINATION_REFERENCES, *FLAGS)
    if run.wants(*case_rules):
        cases = run.read(case_rules, "Case catalog", lambda model: set(LoadCase.get_name_list(model)))
    if run.wants(*CASE_LOADS, Check.MULTIPLE_SELF_WEIGHT_PATTERNS):
        check_patterns(run, cases)
    if run.wants(*COMBOS):
        check_combos(run, cases)
    if cases is not None and run.wants(*FLAGS):
        check_analysis(run, cases)
