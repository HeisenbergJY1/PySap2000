# Engineering evidence: SDK usage and limits

Use Python 3.9–3.12 with an installed PySap2000 build. Only the reads shown inside
`Application` need SAP2000. Use a stable model and display system during each
operation. No example changes the model, runs a solver or performs design.

## Dynamic cases and result options in 3.2.0

`PySap2000.loading.cases` implements the readers re-exported from `PySap2000.loading`.
Excitation curves stay in `loading.functions`. The interfaces use SAP2000 26.3
case settings. A definition does not establish analysis completion or result freshness.

| Reader | Returned evidence |
| --- | --- |
| `get_time_history_definition(model, name)` | Linear or nonlinear, modal or direct integration. Ordered loads, arrival times in seconds, time scales, output grid, damping, and applicable initial case, integration or solver controls. |
| `get_time_history_step(model, name)` | Validated case type followed by the output step count and spacing in seconds. No loads or damping queries. |
| `get_response_spectrum_definition(model, name)` | Excitations, modal source, damping and mode overrides, directional and modal combinations, rigid combination, eccentricity and overrides. |

Quantities retain the present SAP length unit. Check each load's `scale_unit`.
Translational acceleration factors use display length/s². Rotational factors and
load-pattern multipliers are dimensionless. The spectrum eccentricity is a ratio.
Diaphragm overrides are lengths. Blank excitation axes imply Global. Damping
points use the `axis_unit` of the active definition. Frequencies use Hz, periods
use s, and damping values are fractions. Non-applicable inputs are omitted or
set to None. The direct-integration HHT method exposes its input alpha.
Never combine unrelated component maxima as a common physical state.

The existing custom function setters preserve their native output arrays.
For `set_func_th_user`, `set_func_th_user_periodic` and `set_func_rs_user`,
read the native status with `PySap2000.com_helper.com_ret(reply)`.

### Result settings and generated nodes

- `results.result_options_scope` can be nested with `result_read_scope`.
  Use `modal_history`, `direct_history`, `nl_static` or `multi_step_static` for
  step modes. `mode_shape` and `buckling_mode` take `ModeRange(start, end, all_modes)`.
  `section_cuts` temporarily enables the named cuts. Other cuts remain selected
  if they were already selected. Only settings requested by this scope are managed.
  Do not change these settings independently while the scope is active.
- All requested settings are read before changes. Each change and restoration
  is checked by readback. Inspect `restore_failures` if restoring state also
  fails during a query error. Do not continue assuming the original state.
- `get_mode_shape_range` and `get_buckling_mode_range` retain all three values.
  The older getters still return a pair and a single integer respectively.
  Scope a named point explicitly with `ItemTypeElm.OBJECT_ELM` when calling
  `get_mode_shape`, whose default selects a group.
- A restricted ModeShape query on SAP2000 26.3 can return the capacity of the
  all-mode array. Only a null-text, zero-numeric suffix after a complete selected
  range for each reported case and point is discarded. Missing modes, nonzero
  suffixes and inconsistent arrays fail validation.
- For generated joints `obj` may be an empty string. Match on `elm` against
  `get_analysis_point_names(model)` and shell `point_elm`. Group results can
  include indirectly associated points. Check coverage and request missing
  elements individually with `ItemTypeElm.ELEMENT`. Never fabricate geometric
  objects for generated points. `get_section_cut_names(model)` lists defined cuts.

The isolated regression in `tests_live/test_dynamic_cases.py` creates new models
for four time histories, a response spectrum and a meshed plate in two unit
systems. These fixtures exercise result retrieval, not structural design checks.

## Python 3.12 alignment — 2026-12-16

The SDK supports Python 3.9–3.12, and the development interpreter is Python
3.12. The MCP frontend and isolated COM worker both use Python 3.12. Their
separate environments preserve the protocol/COM dependency boundary.

| Check | Passed | Skipped |
| --- | ---: | ---: |
| SDK offline, Python 3.9.25 | 1,842 | 24 |
| SDK offline, Python 3.12.13 | 1,842 | 24 |
| Isolated SAP2000 26.3, Python 3.12.13 | 51 | 20 |
| MCP frontend, Python 3.12.13 | 491 | 1 |
| MCP worker, Python 3.12.13 | 1,501 | 5 |

The live suite created and closed its own SAP2000 instance and used temporary
models. Its 20 skips are the opt-in Rhino runtime suite. MCP skips are Windows
symlink privilege checks. Both Python versions passed the unchanged read-review
ledger after normalizing Python 3.12's empty AST `type_params` field; string
literals and nonempty type parameters still contribute to the digest.

SDK and MCP source distributions and wheels passed `twine check --strict`.
Fresh SDK wheel environments on Python 3.9 and 3.12 imported all 29 package
namespaces outside the checkout. Fresh Python 3.12 MCP frontend and worker
environments passed archive-hash, dependency-separation and console-launcher
checks; all 107 worker operations resolved. All five offline stdio contract
profiles passed with the real Python 3.12 worker diagnostics handshake.

CI now covers SDK Python 3.9, 3.10, 3.11 and 3.12; hosted CI and local 3.10/3.11
runs were not performed here. The previously published Python 3.9-only 3.0.0
artifacts are unchanged; this source change has not been published.

## Inspect once, choose the checks

```python
from PySap2000 import Application
from PySap2000.inspection import Check, DEFINITION_CHECKS, ModelInspector

with Application() as app:
    inspector = ModelInspector(app.model)
    report = inspector.inspect(DEFINITION_CHECKS | {Check.ISOLATED_POINTS})

for key, assessment in report.checks.items():
    print(key.value, assessment.complete, assessment.assessed_count)
    for gap in assessment.gaps:
        print(gap.operation, gap.object_name, gap.native_return_code, gap.reason)
    for item in assessment.findings:
        print(item.object_type, item.object_names, item.evidence)
```

`inspect()` defaults to spatial checks only. `inspect(Check)` selects all 28.
An empty finding list without coverage is not a pass. A catalog can be unused
by the inspected direct assignments and still be referenced elsewhere. Local
selection/group scope never expands to the full definition catalog. Buckling and
static loads are supported; acceleration entries are not pattern names. This
checks immediate combination membership, not indirect dependency cycles.

## Evaluate result rows, not the live model

```python
from PySap2000.results.data_classes import BaseReactResult
from PySap2000.statistics.analysis import equilibrium_residuals
from PySap2000.statistics.design import filter_steel_ratios, summarize_steel_ratios

# A deliberately synthetic example: one global load + one base reaction at O.
row = BaseReactResult(load_case="D", fz=10.1)
residuals = equilibrium_residuals(row, (0, 0, -10, 0, 0, 0), case="D", origin=(0, 0, 0))
print(residuals["fz"].signed, residuals["fx"].relative)  # ~0.1, None

def steel_controls(steel_rows):
    rows = list(steel_rows)  # records from get_steel_summary_results
    stats = summarize_steel_ratios(rows)
    print(stats.histogram, stats.invalid_count)
    if stats.control is not None:
        print(stats.control.frame_name, stats.control.combo_name, stats.control.location)
    return filter_steel_ratios(rows, minimum=0.9)
```

Supply a complete applied resultant, not a sum of only the loads that happen to
be visible. Forces, moments and origin coordinates must each match their opposing
quantities. Only compare one finished linear static state; an unstepped label alone
cannot prove the analysis type. For `relative_translation`, confirm aligned local
axes, use a positive length in displacement units, and supply exactly one static
row per point. Absolute extrema preserve sign and the original controlling row.
`summarize_modes` requires consecutive modes starting at 1 and reports the last
returned cumulative fractions, **not** their sum. A partial page is not a full
spectrum. `summarize_buckling` keeps zero and reverse-direction factors separate.

## Compare detached snapshots

```python
from PySap2000 import Application
from PySap2000.comparison import capture_snapshot, compare_snapshots

with Application() as app:
    before = capture_snapshot(app.model)
    # A real application captures again after an independently authorized change.
    after = capture_snapshot(app.model)

delta = compare_snapshots(before, after)
print(delta.counts, delta.warnings)
for change in delta.changes:
    print(change["kind"], change["object_type"], change.get("fields"))
```

Standalone capture uses global coordinates in mm, point restraints, ordered frame
and area connectivity, direct assignments, frame releases and GUIDs. It excludes
selection, definition catalogs, loads, results, cables, links and internal meshes.
The returned dictionaries are data, not backups. Treat them as immutable. They
are not the visualization subsystem's short-lived geometry cache.

For extended sources, `build_snapshot(inventory, read_record, units=..., lineage=...)`
requires an exhaustive inventory for each provided category, not a page. The
callback takes `(kind, name)` and returns a normalized dictionary with `name`.
Supply `point`, `frame`, `area` and optionally `frame_section`, `area_section`,
`material`, `load_pattern`, `load_case` and `load_combination`. Omit absent domains.
Provide `definition_complete` for load cases. Use `include_assignments=True` only
with complete `loads` lists on every object. Do not use empty data on failure.

Comparison requires equal unit metadata. Matching uses unique GUIDs, then names
only with common nonempty `lineage`, then unique global geometry. Supply the same
opaque lineage only when a common source is known. Conflicting GUIDs are never
forced together. Geometry matches rounded global coordinates (six decimal places)
and undirected edges for identity; ordered connectivity is still compared. Missing
or incomplete domains cannot establish removals. Inspect warnings and ambiguous
groups explicitly. No approval, persistence, restore or model editing is implied.

## Hard-contract rollout: four current improvements (2026-12-14)

### 1. Query failures no longer masquerade as values

`com_data()` now requires a valid explicit COM status code and raises for failed,
missing, malformed, or out-of-range replies instead of returning a caller default.
New required readers validate scalar values, counted row arrays, and exact column
alignment. Critical load, assignment, mass, loading-definition, and model-state
read paths have been migrated. This is a staged migration, **not** proof that every
SDK getter has been individually classified.

The initial offline AST audit scanned **213 SDK Python files** and reported **274
candidate functions**. Its categories overlap: 255 `legacy_unpack`, 84
`catch_without_raise`, 4 `check_parallel_arrays`, and 2 `implicit_run` candidates.
This count described the review backlog before stages 1–3. The review outcomes,
new checks, and remaining limitations are recorded below.

### 2. MCP read-boundary identity checks

The worker records the SAP2000 process ID and checks path/file stamp, units, lock
state, connection state, PID, and SDK model-generation before and after guarded
read operations. A changed boundary rejects the read rather than returning a
result sampled across a detected switch. Successful reads still carry
`result_freshness="unknown_external_changes"`: this evidence cannot detect every
unsaved in-place GUI edit, nor does it hash the full live model.

### 3. Bounded batch reads

`inspection.members.read_frames()` uses validated database-table projections
instead of per-frame COM queries when the table API is available. The synthetic
10,000-frame test verifies exactly three table reads (connectivity, section
assignments, shared joint coordinates); an offline object-reader fallback remains.
SAP2000's display-table API clears the active selection. The SDK now snapshots
selection immediately before the first display-table read in a scope and verifies
restoration on exit, including failed reads. If a currently selected object type
cannot be restored through the native API, the query fails before the table call.

### 4. Read-after-write verification and retry safety

MCP frame-section assignment, point-restraint, and area-section mutation paths
read back the requested state after a native success. A mismatch or readback
failure is surfaced as an unknown write outcome; the guarded ledger persists that
state and refuses a retry, including after a worker restart. This is not a
transaction and does not roll back SAP2000 changes. The integration test asserts
a verified-write mismatch reaches the ledger and the native write is called once.

### Verification run on 2026-12-14

- SDK offline suite: **1,463 passed, 24 skipped**.
- Isolated SAP2000 live suite (`tests_live --sap2000-live`): **36 passed, 20 skipped**.
  It created a separate SAP2000 instance and temporary models; the existing user
  model was not used. A separate native verified-write round-trip test also passed
  against the isolated model.
- MCP offline frontend suite: **489 passed, 1 skipped**.
- MCP offline Python 3.9 worker suite: **1,416 passed, 5 skipped**.
- Worker diagnostics: ready; protocol 2, `engineering_v1`, Python 3.9.25,
  PySap2000 3.0.0rc1.
- `compileall` and `git diff --check`: passed. Ruff was not installed in the SDK
  environment, so the requested Ruff rule check could not be run.

Some skips are expected for flag-gated tests, including separate Rhino runtime
coverage that requires `--rhino-live`. Windows symlink cases were skipped because
the runner lacks symlink-creation privileges.

## SDK read audit, stages 1–3 (2026-12-14)

### Stage 1. Review inventory and CI

The [inventory](tools/read_audit.csv) retains one row for each of the original
274 functions and two additional candidates found by checking direct indexing
of getter replies. The additional functions were `Application.get_user_comment`
and `FrameHinge.get_from_frame`. The 276 records describe decisions about code
paths. The count of confirmed SAP2000 defects cannot be inferred from it.

| Decision | Functions | Evidence |
| --- | ---: | --- |
| Strict read | 177 | Validate native scalars, fields, counted columns or preconditions for selection updates. |
| Delegated read | 37 | Reuse a checked SDK reader and propagate its failure. |
| Edit output | 8 | Check returned names, native status or object-list evidence. |
| Result extraction | 43 | Verify the complete response before extracting individual fields. |
| Display options | 1 | Validate 18 typed fields before pairing names and values. |
| Diagnostic fallback | 6 | One connectivity probe, one empty-class cross-check and four geometry diagnostics. |
| Cleanup and UI | 2 | Analysis cleanup preserves the primary failure. Rhino handles display errors. |
| Local quantity calculation | 2 | Steel and cable quantities use explicit SDK computations with local unit conversion. |

The scan now covers 214 SDK Python files. Of 276 reviewed paths, 222 no longer
match a warning and 54 still match. The remaining matches comprise 43
`legacy_unpack`, 8 `catch_without_raise`, 1 `check_parallel_arrays` and 2
`implicit_run`. No direct `unchecked_index` or `unit_change` match remains.

Run `python tools/audit_reads.py --check` with Python 3.9, or use `--json`
to inspect locations, matched rules and function digests. The offline CI job
checks the original inventory, unique review records and exact remaining
matches. New matches, changed syntax trees in retained functions, missing
classifications and stale exceptions fail the check. Line moves and comments
do not change a function digest. Investigate a new match before editing the
ledger. Preserve historical rows. For a justified new exception add a `future`
row with its specific evidence, rule set and digest. When a match is resolved,
record the resolution with `-` in both `remaining` and `digest`.

The scanner uses local syntax. It cannot establish behavior across arbitrary
aliases, native calls selected at runtime or changes in an unflagged helper.
It does not replace tests. The review used the local SAP2000 type library,
recorded replies, code inspection, fault injection and selected live tests.
Only the exercised scenarios have live evidence.

### Stage 2. Errors and legitimate empty data

Required engineering queries reject failed status codes, missing fields,
invalid values and truncated parallel arrays in both strict-mode settings.
The operation and native return code travel with the error when available.
A native exception before any return code retains its cause. A successful
zero, `False`, empty selection or absent optional assignment remains meaningful.
The optional `get_table_for_display(..., required=False)` mode and diagnostic
geometry paths retain separate documented behavior. Missing geometry may be
reported as an issue on an incomplete scene. A failed connectivity probe
continues to return `False`.

A malformed selection stops a dependent edit before the native write. For
join and merge, compare the complete name lists before and after a successful
native call. Require exactly one new or surviving object and preservation of
unrelated names. A failed verification after a write carries `retryable=False`.
This check cannot prevent concurrent edits and provides no rollback.

### Stage 3. Native field order and domain checks

- The offline suite checks 38 array result calls, including column type and
  length faults, and six design summary signatures. Numeric columns require
  finite numbers. Integer enum fields reject booleans and unknown values.
  A static `StepType` may be null. Only `AssembledJointMass_1` accepts recorded
  excess capacity beyond `NumberResults`.
- `VerifyPassed` requires a consistent failed and unchecked count and a matching
  list of names. A failed native design query cannot establish that checks passed.
- SAP2000 26.3 returned `[0, (None,), 0]` for empty table display selections.
  The placeholder is accepted only by the display selection decoder at zero
  count with a successful status. An inactive area axis can report option 0.
- Periodic functions return cycles before count and the two arrays. The
  Chinese 2010 spectrum exposes floating point `Tg` as `characteristic_period`.
  Both paths were exercised with separate writes and reads in a temporary model.
- `GetAsolid` includes the coordinate system before color, notes and GUID.
  Native `SetAsolid` returned success for several requested arc values, but
  `GetAsolid` consistently reported 0.25 in the test model. The SDK preserves
  the observed value. This test does not certify an arbitrary arc write.
- Section Designer centers, dimensions and rotation now follow output positions
  only. Off-center rectangles and circles were checked on the isolated instance.
  Standard profiles reuse validated section geometry without a mass calculation.
- Frame split and join, and area division returned names checked against actual
  object inventories. `EditArea.Merge` returned code 1 for the divided panels
  in the live probe. The successful merge and ambiguous outcomes were tested
  offline. No successful live area merge is claimed.

### Verification

| Suite | Passed | Skipped |
| --- | ---: | ---: |
| SDK offline, Python 3.9.25 | 1,549 | 24 |
| Isolated SAP2000, temporary models | 43 | 20 |
| MCP frontend, Python 3.12 | 489 | 1 |
| MCP Worker, Python 3.9 | 1,416 | 5 |

`python -m pytest -q` runs the SDK offline tests. `python -m pytest tests_live
--sap2000-live -q` runs the dedicated instance tests. The adjacent MCP checkout
uses `scripts/test_offline.py` to select the correct interpreter per test file.
The SDK skips cover optional examples and dependencies. Rhino runtime tests
require `--rhino-live`. MCP skips cover Windows symlink privileges. The read
inventory, `compileall`, Ruff F811/F821 checks and `git diff --check` passed.

These stages do not change the MCP model identity boundary. A process ID,
file stamp, generation and model state cannot prove that arbitrary unsaved
in-place edits did not occur. Result freshness remains `unknown_external_changes`.

## Scoped input evidence

`comparison.capture_fingerprint` returns a versioned SHA-256 digest plus the
scope and per-domain digests. `coverage="complete"` means the **listed fields**
were read for that scope, not all SAP2000 inputs. Failed required reads raise.
An explicit frame list selects its endpoints and excludes areas; `frames=None`
includes all frames and, where applicable, all points and areas. Empty explicit
frame or case lists are rejected. A scalar name is one identifier.

| Domain | Sampled fields |
| --- | --- |
| `geometry` | Joint GUID and global coordinates, frame GUID and ordered endpoints, area GUID and ordered boundary |
| `assignments` | Restraints, frame section/auto list/material override, releases and partial fixities, modifiers, axis angle and advanced flag, area property name |
| `sections` | Referenced and explicitly added frame section types, materials, available dimensions, section properties and available GUIDs |
| `materials` | These frame materials and overrides: type, isotropic or uniaxial elastic properties, thermal coefficient, weight and mass densities |
| `loads` | Global load patterns, types and self-weight factors; point force/moment and imposed displacement, frame distributed and point loads, uniform area loads |
| `load_cases` | Selected cases (all if omitted) include classification, direct linear/nonlinear static and buckling load entries, and Eigen/Ritz modal inputs described below |
| `combinations` | Global combination types, direct members, modes and factors |
| `mass` | Global source definitions and assigned point, frame and area masses |
| `analysis` | Global active degrees of freedom and run flags |

Both modal subtypes include the initial case, minimum and maximum mode counts,
and ordered load or acceleration vectors with target participation. Eigen also
includes static correction per vector, frequency shift, cutoff, tolerance and
automatic shifting. Ritz includes the maximum cycle count per vector. A failed
or malformed read stops capture. Referenced cases are sampled according to the
selected scope, without recursively expanding their definitions.

Only the first four domains are selected by default. No cable or link inputs,
area section definitions, full advanced-axis vectors, Section Designer constituent
geometry, detailed solver options, complete nonlinear settings, design inputs or
result rows are certified. Unsupported case types in `load_cases`, nonprismatic
frame definitions in `sections` or `materials`, and unsupported material symmetries
stop the corresponding read. Keep the model stable; sampling is not an atomic lock.

The hash normalizes dimensional values and uses 12 significant digits for floats.
It reverses SAP2000 26.3 display ratios for lb, kip, kgf, tonf and Fahrenheit;
these are **not** replacements for the physical `UnitConversion` constants used
for engineering quantities. `tests_live/test_scoped_evidence.py` compares the
same cantilever across 16 display systems with force and distributed loads.
This fixture does not certify every property type or SAP2000 version.

`run_analysis_with_evidence` requires a full saved model path and compares samples
before and after a verified analysis. Only the host persists the receipt. The
checksum detects accidental changes, not forgery. `check_result_evidence` checks
path, inputs and case completion without rerunning anything: `different_model`,
`changed`, `unfinished` or `unchanged_in_scope`. Inspect both `changed_domains`
and `unfinished`. A failed read is not a match. Even equal samples cannot rule
out other edits, replacement at the same path, or use of existing solver results;
`result_freshness` stays `unknown_external_changes`.

## Bulk benchmark

Run `python tools/benchmark_bulk.py` with the installed SDK. Each cell is
**simulated API calls / elapsed seconds / peak MiB** in one Python 3.9.25 run,
with `tracemalloc` active and fixture construction excluded. The fixture has
dense assignments and one output case. These are Python workload measurements,
not SAP2000 COM latency, solver time or total process memory.

| Workload | 1,000 objects | 10,000 objects | 100,000 objects |
| --- | ---: | ---: | ---: |
| Joint restraints, native | 1,001 / 0.010 / 0.14 | 10,001 / 0.110 / 1.20 | 100,001 / 0.916 / 15.60 |
| Joint restraints, dense table | 3 / 0.008 / 0.33 | 3 / 0.088 / 2.42 | 3 / 0.852 / 25.44 |
| Frame releases + modifiers | 2,002 / 0.062 / 0.53 | 20,002 / 0.641 / 5.17 | 200,002 / 6.325 / 53.83 |
| Three group load types | 3 / 0.044 / 0.41 | 3 / 0.426 / 2.92 | 3 / 4.412 / 26.95 |
| Joint displacements + frame forces | 12 / 0.039 / 0.67 | 12 / 0.381 / 6.35 | 12 / 3.861 / 63.33 |
| Verified frame section edits | 2,003 / 0.027 / 0.11 | 20,003 / 0.233 / 1.36 | 200,003 / 2.606 / 13.76 |

Group reads reduce round trips, not payload size. The per-frame assignment
readers and verified edits still have linear call counts. The tests assert
call and row counts, not machine-specific timing thresholds.

## Initial release candidate check — 2026-12-14

This historical check prepared release-candidate artifacts. It did not verify
or publish the stable release. At that time the SDK version was `3.0.0rc1` and
the adjacent MCP server was `0.2.0.dev0`.

The latest test runs in this session completed with the following results:

| Suite | Passed | Skipped |
| --- | ---: | ---: |
| SDK offline, Python 3.9.25 | 1,729 | 24 |
| Isolated SAP2000 26.3, temporary models | 47 | 20 |
| MCP frontend, Python 3.12 | 489 | 1 |
| MCP Worker, Python 3.9 | 1,426 | 5 |

Fresh source distributions were built from both working trees, then wheels
were built from those source distributions. All four archives passed
`twine check --strict`. Wheel Python sources matched the checkout byte for
byte: 221 SDK modules and 105 MCP modules, without missing or extra modules.

The SDK wheel installed into a fresh Python 3.9 environment, passed
`pip check`, and imported all 29 package namespaces outside the checkout.
The installation checker now inspects the wheel archive for bytecode rather
than pip's installed RECORD, which includes generated bytecode. The clean
wheel passed and an intentionally contaminated archive was rejected. The CI
invocation was updated to pass the wheel path; hosted CI was not run here.

Fresh Python 3.12 frontend and Python 3.9 Worker environments passed the MCP
package checks, including archive hashes, role dependency separation and
installed launcher diagnostics. All 107 Worker operations resolved. The
installed Python stdio contract harness passed without connecting to SAP2000.
Node/Inspector clients were not repeated in this packaging check.

Exact wheel SHA-256 values from this check:

- SDK: `b4b9d8be35b925672291dec3df1bd8edccb3b68485ca65748e59603266c6e24d`
- MCP: `8e7fc6eb79a4410d63e94abf2797998ba94a3a6d2c1a3cc5066093fea481c6f5`

Before uploading, select the release versions, freeze the intended source and
release notes, and associate the final artifacts and hashes with that revision.
Changing package inputs requires rebuilding and checking those final artifacts.
The compatibility, skipped-test and scoped-evidence limits above still apply.

## Stable SDK release decision — 2026-12-15

The selected release is **PySap2000 3.0.0**, as a stable PyPI release and
GitHub release tagged `v3.0.0`. The adjacent MCP server is outside this release.
See `CHANGELOG.md` for migration notes and `RELEASE.md` for the artifact,
verification and publication procedure.

The release-candidate hashes above belong to an earlier build and must not be
used for this release. Stable artifacts are built from the frozen Git commit.
Record its verification results and artifact hashes in the release report.
