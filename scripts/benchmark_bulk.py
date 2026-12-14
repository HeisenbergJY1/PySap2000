"""Measure the installed bulk SDK against deterministic synthetic SAP2000 replies.

Run from an editable installation with Python 3.9:

    python scripts/benchmark_bulk.py
    python scripts/benchmark_bulk.py --sizes 1000 10000

Outputs one JSON record per workload and size. Sizes are the number of objects
per category. Each group has one load and one result row per object per query.
The model supplies one load case, no combos, no object selection interface and
dense restraints. Object names and repeated scalar values are shared. Counts
are actual invocations of the synthetic native methods. Elapsed time includes
synthetic reply generation and tracemalloc overhead. Peak traced Python bytes
exclude fixture construction, native COM allocation and SAP2000. These figures
do not predict live server or interprocess latency.
"""
import argparse
import gc
import json
import sys
import tracemalloc
from collections import Counter
from time import perf_counter
from types import SimpleNamespace

from PySap2000 import bulk
from PySap2000.database_tables import TABLE_KEYS


def _fixture(size):
    names = tuple(map(str, range(1, size + 1)))
    key = TABLE_KEYS.JOINT_RESTRAINTS
    calls = Counter()
    assigned = {}

    def counted(method, reply):
        def invoke(*args):
            calls[method] += 1
            return reply(*args)
        return invoke

    def table(_key, fields, *_):
        data = [value for name in names for value in (name, "Yes", "Yes", "Yes", "Yes", "Yes", "Yes")]
        return 1, fields, size, data, 0

    def rows(*values):
        return size, names, *([v] * size if v is not names else names for v in values), 0

    def set_section(name, section, *_):
        assigned[name] = section
        return 0

    def all_names(*_):
        return size, names, 0

    setup = SimpleNamespace()
    for method, response in {
        "GetCaseSelectedForOutput": (True, 0),
        "GetOptionMultiValuedCombo": (2, 0),
        "DeselectAllCasesAndCombosForOutput": 0,
        "SetCaseSelectedForOutput": 0,
        "SetOptionMultiValuedCombo": 0,
    }.items():
        setattr(setup, method, counted("Results.Setup." + method, lambda *_, value=response: value))
    model = SimpleNamespace(
        GetPresentUnits=counted("GetPresentUnits", lambda: 6),
        GetModelIsLocked=counted("GetModelIsLocked", lambda: False),
        LoadCases=SimpleNamespace(GetNameList_1=counted("LoadCases.GetNameList_1", lambda *_: (1, ["D"], 0))),
        RespCombo=SimpleNamespace(GetNameList=counted("RespCombo.GetNameList", lambda *_: (0, [], 0))),
        PropFrame=SimpleNamespace(GetNameList=counted("PropFrame.GetNameList", lambda *_: (1, ["S"], 0))),
        DatabaseTables=SimpleNamespace(
            GetAvailableTables=counted("DatabaseTables.GetAvailableTables", lambda *_: (1, [key], [key], [1], 0)),
            GetTableForDisplayArray=counted("DatabaseTables.GetTableForDisplayArray", table),
        ),
        PointObj=SimpleNamespace(
            GetNameList=counted("PointObj.GetNameList", all_names),
            GetRestraint=counted("PointObj.GetRestraint", lambda _: ([True] * 6, 0)),
            GetLoadForce=counted("PointObj.GetLoadForce", lambda *_: rows(
                "D", 0, "Global", 1., 2., 3., 4., 5., 6.)),
        ),
        FrameObj=SimpleNamespace(
            GetNameList=counted("FrameObj.GetNameList", all_names),
            GetModifiers=counted("FrameObj.GetModifiers", lambda *_: ([1.] * 8, 0)),
            GetReleases=counted("FrameObj.GetReleases", lambda _: (
                [False] * 6, [False] * 6, [0.] * 6, [0.] * 6, 0)),
            GetLoadDistributed=counted("FrameObj.GetLoadDistributed", lambda *_: rows(
                "D", 1, "Global", 10, 0., 1., 0., 5., 1., 2.)),
            SetSection=counted("FrameObj.SetSection", set_section),
            GetSection=counted("FrameObj.GetSection", lambda n: (assigned[n], "", 0)),
        ),
        AreaObj=SimpleNamespace(
            GetLoadUniform=counted("AreaObj.GetLoadUniform", lambda *_: rows("D", "Global", 10, 1.))),
        Results=SimpleNamespace(
            Setup=setup,
            JointDispl=counted("Results.JointDispl", lambda *_: rows(
                names, "D", "", 0., 1., 2., 3., 4., 5., 6.)),
            FrameForce=counted("Results.FrameForce", lambda *_: rows(
                1., names, 1., "D", "", 0., 1., 2., 3., 4., 5., 6.)),
        ),
    )
    return model, calls, dict.fromkeys(names, "S")


def benchmark(size):
    """Run each workload once, counting rows and calls without timing fixture setup."""
    if size <= 0:
        raise ValueError("size must be positive")
    m, calls, assignments = _fixture(size)

    def results():
        batch = bulk.read_results(m, load_cases="D")
        return len(batch.point_displacements) + len(batch.frame_forces)

    workloads = {
        "restraints_native": lambda: len(bulk.read_point_restraints(m)),
        "restraints_table": lambda: len(bulk.read_point_restraints(m, source="table")),
        "frame_assignments": lambda: len(bulk.read_frame_releases(m)) + len(bulk.read_frame_modifiers(m)),
        "loads_group": lambda: (
            len(bulk.read_point_loads(m, kinds="force")) +
            len(bulk.read_frame_loads(m, kinds="distributed")) +
            len(bulk.read_area_loads(m, kinds="uniform"))
        ),
        "results_group": results,
        "verified_sections": lambda: len(bulk.set_frame_sections(m, assignments).completed_objects),
    }
    for workload, run in workloads.items():
        calls.clear()
        gc.collect()
        tracemalloc.start()
        try:
            start = perf_counter()
            count = run()
            elapsed = perf_counter() - start
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        yield {
            "synthetic": True, "python": sys.version.split()[0], "size": size, "workload": workload,
            "rows": count, "seconds": elapsed, "peak_bytes": peak,
            "calls": sum(calls.values()), "calls_by_method": dict(calls),
        }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", nargs="+", type=int, default=[1_000, 10_000, 100_000])
    for model_size in parser.parse_args().sizes:
        for sample in benchmark(model_size):
            print(json.dumps(sample), flush=True)
