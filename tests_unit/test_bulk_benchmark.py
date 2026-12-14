"""Regression guard for measured call counts using small offline models."""
from pathlib import Path
from runpy import run_path


def test_benchmark_counts_real_sdk_invocations_and_scales_by_workload():
    path = Path(__file__).resolve().parents[1] / "scripts" / "benchmark_bulk.py"
    assert path.is_file()
    benchmark = run_path(str(path))["benchmark"]
    for size in (2, 7):
        rows = {sample["workload"]: sample for sample in benchmark(size)}
        assert rows["restraints_native"]["calls"] == size + 1
        assert rows["restraints_table"]["calls"] == 3
        assert rows["frame_assignments"]["calls"] == 2 * size + 2
        assert rows["loads_group"]["calls"] == 3
        assert rows["loads_group"]["rows"] == 3 * size
        assert rows["results_group"]["calls_by_method"]["Results.FrameForce"] == 1
        assert rows["results_group"]["calls_by_method"]["Results.JointDispl"] == 1
        assert rows["results_group"]["calls_by_method"]["GetPresentUnits"] == 1
        assert rows["results_group"]["rows"] == 2 * size
        assert rows["verified_sections"]["calls"] == 2 * size + 3
        for sample in rows.values():
            assert sample["size"] == size and sample["seconds"] > 0 and sample["peak_bytes"] > 0
            assert sample["calls"] == sum(sample["calls_by_method"].values())
