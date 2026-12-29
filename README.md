# PySap2000

Python wrapper for SAP2000. It uses `comtypes` to call the COM API and exposes a Pythonic interface for working with SAP2000 models.

## Requirements

- Windows (SAP2000 COM is Windows-only)
- Python 3.9 through 3.12 (`>=3.9,<3.13`); Python 3.9 remains supported for
  Rhino hosts, while Python 3.12 is the recommended development and MCP runtime
- SAP2000 v24 or later is the compatibility target. This release has been
  validated on SAP2000 26.3.0; other versions still require validation.

## Installation

Install this checkout with Python 3.12:

```bash
py -3.12 -m pip install .
```

Install from PyPI:

```bash
py -3.12 -m pip install pysap2000==3.2.1
```

Python 3.9 through 3.12 are supported. Python 3.12 is also the runtime used by
both the MCP frontend and its COM worker.

Optional visualization dependencies from the source checkout:

```bash
py -3.12 -m pip install ".[vis]"

# Compatibility alias for all supported optional library dependencies
py -3.12 -m pip install ".[all]"
```

The former `agent` and `converters` extras are no longer provided. The base
installation requires only `comtypes`; visualization dependencies remain optional.
Review the [3.1 migration notes](https://github.com/HeisenbergJY1/PySap2000/blob/v3.1.0/CHANGELOG.md)
before upgrading automation from 2.x.

## Development with uv

This repository uses `uv` as the primary development workflow.

Install Python 3.12 and create the project environment:

```bash
uv python install 3.12
uv sync
```

Add the Qt binding when embedding the optional desktop visualization:

```bash
uv sync --group local-gui
```

Useful commands:

```bash
# Import check
uv run python -c "import PySap2000"

# Offline tests (default; no SAP2000 connection)
uv run pytest

# Check the reviewed read inventory
uv run python tools/audit_reads.py --check

# Fast import, native signature and result-layout smoke tests (no SAP2000)
uv run pytest -m smoke

# Real tests: create and close a separate SAP2000 instance, using temporary models
uv run pytest tests_live --sap2000-live
```

Notes:

- `uv sync` installs the project plus the default `dev` group.
- `PySide6` is available through the optional `local-gui` group; it is not a core dependency.
- `requirements.txt` is no longer maintained. Export one only when needed via `uv export`.

## Library scope and architecture

PySap2000 is a single library for connecting to SAP2000, manipulating engineering
objects, running analyses, reading results, and extracting data for statistics and
optional visualization. Application-specific interfaces and report generators
belong in separate projects.

| Responsibility | Existing entry points |
|----------------|-----------------------|
| Public API and connection lifecycle | `Application`, module-level functions |
| Engineering operations | Object/property modules, `loading`, `loads`, `analyze`, `results`, `statistics` |
| Read-only model inspection | `inspection.ModelInspector`, `inspection.reads` |
| COM return handling and diagnostics | `com_helper`, exceptions, logging |
| Shared data and configuration | Data classes, enums, `config` |
| Optional geometry and rendering | `geometry`, `visualization` and its backends |

Existing object methods and module-level functions remain supported. Core objects
combine data with convenience operations; their public import paths remain unchanged. Configuration covers library behavior,
connections, and visualization. Language-model providers, conversation history,
and retrieval settings are not part of this library.

Geometry and core result operations can be imported without installing optional
rendering packages. Install rendering dependencies only for the backends you use.

## Repository layout

Library code lives in `src/PySap2000/`. The repository root contains package
configuration, documentation, release tools, and tests. Install the project with
`uv sync` or `python -m pip install -e .` before running tests or using it from a
checkout. Imports such as `from PySap2000 import Application` remain unchanged.

```text
src/PySap2000/     Library modules and bundled visualization assets
  logger.py       Logging configuration and text/JSON formatting
  application.py  SAP2000 connection and model lifecycle
  structure_core/ Engineering objects
  results/        Analysis results
  ...             Other engineering modules
tests_pure/       Offline tests, including optional workstation examples
tests_unit/       Offline contracts and regression tests
tests_live/       Explicitly enabled, isolated SAP2000 tests
tools/            Development and maintenance tools
```

## Quick start

Start SAP2000 and open a saved model with the `W14X30` section defined
before running the example. The example creates joints `1` and `2` and
frame `1`; those names should be available in the model.

```python
from PySap2000 import Application
from PySap2000.structure_core import Point, Frame
from PySap2000.global_parameters import Units, UnitSystem

# Attach to a running SAP2000 instance
with Application() as app:
    # Set units
    Units.set_present_units(app.model, UnitSystem.KN_M_C)

    # Create joints
    app.create_object(Point(no=1, x=0, y=0, z=0))
    app.create_object(Point(no=2, x=10, y=0, z=0))

    # Create frame
    app.create_object(Frame(no=1, start_point=1, end_point=2, section="W14X30"))

    # Save changes to the already-open model, then analyze enabled cases.
    app.save_model()
    app.calculate()
```

## Core packages

| Package | Purpose |
|---------|---------|
| `structure_core` | Core objects: Point, Frame, Area, Cable, Link, Material |
| `point` | Joint properties: restraints, constraints, springs, mass, local axes |
| `frame` | Frame properties: section, releases, modifiers, local axes |
| `area` | Area properties: thickness, meshing, offsets, springs |
| `cable` | Cable properties: section, modifiers, output stations |
| `link` | Link properties: section, local axes |
| `section` | Section definitions: frame, area, cable, link |
| `loading` | Load patterns, load cases, combinations, mass source |
| `loads` | Applied loads: joint, frame, area, cable |
| `results` | Results: displacements, forces, reactions, stresses |
| `analyze` | Analysis control: run analysis, solver options |
| `design` | Design: steel design, design codes |
| `constraints` | Constraints: rigid links, equal DOF |
| `database_tables` | Interactive tables: read, edit, import/export |
| `global_parameters` | Globals: units, model settings, project info |
| `group` | Groups |
| `selection` | Selection |
| `statistics` | Frame/cable quantities, analysis and design result statistics |
| `bulk` | Group load/result reads, assignment reads and verified batch edits |
| `comparison` | Detached snapshots, scoped fingerprints and explicit analysis receipts |
| `inspection` | Read-only spatial, property, loading and analysis diagnostics |

## Read-only model inspection

Use `ModelInspector` from Python without a server, solver run, unit switch or
selection change. Run related checks together to share one set of coordinates
and connectivity. Results contain data only, not live COM objects.

```python
from PySap2000 import Application
from PySap2000.inspection import Check, ModelInspector

with Application() as app:
    result = ModelInspector(app.model).inspect(
        [Check.COINCIDENT_POINTS, Check.SHORT_FRAMES, Check.ISOLATED_POINTS],
        tolerance_mm=1.0, min_frame_length_mm=10.0,
    )
    for check in result.checks:
        assessment = result.checks[check]
        if not assessment.complete:
            print(check.value, "incomplete or not applicable", assessment.gaps)
        for item in assessment.findings:
            print(check.value, item.object_names, item.evidence)
```

The default scope is the whole model. For local checks, construct the inspector
with `scope="selection"` or `scope="group", group="Roof"`.
`inspect()` runs all 14 spatial and connectivity checks. `inspect([])` resolves
only the direct `targets`. Pass `PROPERTY_CHECKS` or `LOAD_CHECKS` from
`PySap2000.inspection` for definitions and run status, `DEFINITION_CHECKS`
for both, or `inspect(Check)` for all 28 checks. Material evidence uses MPa,
kN/m³ and kg/m³. Local checks follow the actual assignment chain; direct
non-use, load references and analysis status require the whole model.
Only supported static and buckling cases are scanned for pattern references.
Unsupported definitions produce gaps, not evidence of non-use. Self-weight in
multiple patterns alone does not establish double counting.
Each call starts fresh; do not change the model or
units during a call. `find_coincident_points()`, `find_short_frames()`,
`find_overlapping_frames()` and `find_isolated_points()` each return one
`Assessment`. Thresholds are illustrative, not design criteria.

- Coordinates and distances are in mm, polygon area vectors in mm². Short
  frames have positive chord length **below** the minimum; zero lengths are
  separate. Crossing candidates include T-junctions without a shared endpoint
  name. Geometry uses 3D object chords, not a solver mesh or a stability test.
- Primary targets are points, frames and areas. Local point checks include
  vertices of targeted objects. Pair searches stay local; isolation, detached
  restraints and components use the full supported graph, including cables and
  links. Incomplete connectivity (including unsupported solids/tendons) blocks
  these graph conclusions. Empty or unresolved scopes raise, never expand to all.
- `assessed_count` counts observations, not pairs. No observations or any gap
  makes the assessment incomplete. `result.partial` summarizes coverage, not
  safety. Each point-pair and frame-pair search has a separate `pair_budget`
  (default 100,000 candidates); exhaustion is a gap, never a clean result.
- `inspection.reads` exposes strict native evidence in **present units** for
  connectivity, assignments, sections, materials, restraints, releases,
  case loads, combination members, self-weight, run flags and analysis status.
  For example `reads.read_connectivity(model, "area", name)` retains repeated
  vertices and `reads.read_assignment(model, "frame", name)` retains blank
  section names. These are different from a failed COM call or invalid array.
  Raw read failures raise `COMError`; `inspect()` records individual failures
  as `Gap` entries with `operation`, `object_name` and `native_return_code`.
- Breaking change: selection/group membership, frame section assignment and
  releases, point restraints, run flags and case status now raise `COMError`
  on failed or malformed reads even when `config.strict_mode` is off.
  A successful empty collection remains empty. Host-specific rule IDs,
  severity, report formatting and repair decisions belong outside the SDK.

- `inspection.members.read_frames(model)` reads each shared endpoint once per
  operation. `read_frame_section(model, name)` returns nullable dimensions and
  properties; opt into kg/m with `calculate_weight=True`. This diagnostic
  projection deliberately leaves nonprismatic and Section Designer mass unknown.
- `loading.get_combo_case_items()` preserves the mode number and scale factor
  separately. Incomplete legacy column layouts, failed area mesh/thickness reads
  and invalid case load arrays now raise rather than synthesizing defaults.
  `LoadCase.get_by_name` requires an existing case. Use `get_name_list` for
  optional lookups instead of treating a failed COM call as a missing case.

## Dynamic cases and saved results

Use the exact case and joint names in the active model. The following example
assumes a saved analysis with a time history named `TH-X`, a spectrum case
named `RS-X` and an existing point object named `TIP`.

```python
from PySap2000 import Application
from PySap2000.loading import get_time_history_definition, get_response_spectrum_definition
from PySap2000.results import get_joint_displ, result_options_scope, result_read_scope

with Application() as app:
    model = app.model
    history = get_time_history_definition(model, "TH-X")
    spectrum = get_response_spectrum_definition(model, "RS-X")
    with result_read_scope(model, load_cases=["TH-X"]):
        with result_options_scope(model, modal_history=2, direct_history=2):
            rows = get_joint_displ(model, "TIP")
```

Use `get_time_history_step(model, name)` for the grid alone. The definition
describes the requested output grid. Check returned rows separately for saved
times and verify analysis completion. Output modes 1, 2 and 3 mean envelopes,
step by step and last step. Keep display units fixed during a read.
See [engineering evidence](https://github.com/HeisenbergJY1/PySap2000/blob/v3.2.0/ENGINEERING_EVIDENCE.md) for scope restoration,
generated points and the units of excitation scale factors.

## Result statistics and comparison

The statistics and snapshot functions below do not launch a solver or run design.
`capture_snapshot` needs a connected model. The separate, opt-in
`run_analysis_with_evidence` **does** run analysis.

- `statistics.analysis`: `equilibrium_residuals`, `translation_extrema`,
  `relative_translation`, `summarize_modes` and `summarize_buckling` take existing
  result rows. Keep units consistent, check the origin, axes, output type, case
  completion and coverage. Statistics describe the supplied rows, not a pass.
- `statistics.design`: `summarize_steel_ratios` returns a histogram, invalid count
  and the original governing row. `filter_steel_ratios` accepts inclusive
  `minimum` / `maximum` bounds. `count_concrete_results` counts beam, column and
  joint records separately. No design calculation or threshold verdict is implied.
- `comparison.capture_snapshot` records points, frames and areas in memory.
  `comparison.build_snapshot` accepts additional normalized inventories and a
  record reader. `comparison.compare_snapshots` performs an offline comparison,
  retaining ambiguity and coverage warnings. See [usage and limits](https://github.com/HeisenbergJY1/PySap2000/blob/v3.0.0/ENGINEERING_EVIDENCE.md).

## Operation contracts

- `Application` owns connections it starts and releases them on exit. An attached
  SAP2000 instance remains open. Use the connection on its creating thread.
- `create_object_list()` returns the first failure code; zero means no item
  failed. `create_objects()` returns a `BatchResult` with per-object statuses,
  counts and `to_dict()`. It stops on a returned error by default; use
  `stop_on_error=False` to continue. Object, point, and section name lookups
  are shared within each creation batch; the next batch reads fresh name lists.
  Failed name-list reads raise errors and are never cached as verified empty
  sets. Failed native creates invalidate those names, so a retry can detect objects
  left by a partial native write. Exceptions propagate after cleanup. A batch
  is not a transaction: completed edits remain in the model.
- `get_object_list(Type, None)` queries all objects; an empty list queries none.
- `with app.temporary_units(UnitSystem.KN_M_C):` explicitly changes the display
  units and restores the previous setting, including after exceptions. It is
  not needed for mass queries. `ModelExtractor` infers the conversion to metres
  from model units unless an explicit `unit_scale` is supplied.
- `calculate()` respects existing enabled cases. `app.calculate("DEAD")` and
  `run_analysis(model, "DEAD")` select the same case as `["DEAD"]`, not `D`,
  `E` and `A`. Save first. Explicit selection and restoration both require
  matching flag readbacks. `verify=False` only skips the completion check.
- `Application(model_file="main.sdb")` checks the filename. Supply an absolute
  path to distinguish identically named models in different directories.
- `PointResults.get_displacement()` and `get_reaction()` require exactly one
  result row. Missing or multiple results raise `ResultError`. Use plural queries
  for several cases, modes or time steps. They preserve the current output
  selection when no case/combo is provided and restore temporary selections.
- Primary joint displacement, joint reaction and frame force rows include
  `metadata` describing model display units and local component axes. The legacy
  `ux`/`fx` aliases refer to local components; they do not transform to global axes.
- `config.to_dict()` preserves all settings. `update_from_dict()` validates the
  complete update before applying it. Unknown legacy keys are ignored.
- Importing the library does not install console or file logging. Call
  `setup_logger()` explicitly, or configure Python logging in the host app.
  Required engineering reads raise on failed and malformed responses with
  either `strict_mode` setting. `config.strict_mode=True` also raises on failed
  return codes in wrappers that otherwise report the status to the caller.

Behavior changes in this optimization round: failed batches no longer return
success; single-point queries no longer fabricate zero results or choose the
first of several rows; analysis no longer silently enables every case; geometry
scaling no longer assumes millimetres. Existing public names remain available.

### MCP and Agent integration

For queries, prefer `Point`, `Frame`, `Area`, `Cable`, `Link` and `FrameSection`
`get_basic(model, name)` methods. They return the requested core data without
calculating lengths or masses. Only report the fields that were read, not every
constructor default. Full getters keep their existing defaults.

```python
from PySap2000 import get_operation_contract
from PySap2000.structure_core import Frame

contract = get_operation_contract(Frame.get_basic)
assert contract is not None and contract.read_only and not contract.calculations
frame = Frame.get_basic(app.model, "1")
assert not frame.is_loaded("release_i")
print(frame.to_dict(loaded_only=True))  # omits unread defaults
frames = Frame.get_all(app.model, include_length=False)
```

`read_only` describes effects on SAP2000, not on Python objects. `calculations`
lists possible extra work, even if a flag can disable it. An unclassified callable
returns `None`; never treat this as authorization. The host controls which tools
are exposed and must serialize model access.

Required name lists, basic object reads, frame/point bulk reads and mass inputs
raise on failed or malformed responses even with `config.strict_mode=False`.
Empty selections and verified empty lists are valid. For raw display tables use
`DatabaseTables.get_table_for_display(model, key, required=True)` to require a
validated response; the default optional mode may return `None`. Inspect
`COMError.details` for `operation`, object/table context and the native code
when available. A missing native code is not a reported SAP2000 status.

For an **authorized write**, `app.create_object_result(obj)` executes the write
once. Use its `status` (`created`, `skipped`, `failed`), `requested_name`,
`actual_name`, `operation` and `native_return_code` or forward `to_dict()`.
Use the assigned name, not the request, for subsequent references. A verified
skip is successful but does not confirm a write. Legacy `create_object()` still
returns an integer; its `-1` alone cannot distinguish a skip from a failure.
Custom `_create` hooks must return `CreateSkip.ALREADY_EXISTS` for a verified
skip. A plain `-1` is a failure.

Use `verify=True` on `create_object_result` or `create_objects` for Cartesian
points, frames and areas. The SDK checks the creation namespace and reads
back the assigned name, coordinates or ordered connectivity, and any explicit
section. Areas may start at a different vertex but must preserve winding.
Inspect `verification_status`, `actual_points` and `connectivity_attempted`.
When both endpoints are named, `bind_connectivity=True` permits one edit of
a newly created frame if SAP2000 reused other joints. Verification and editing
are opt-in. A mismatch can leave a new object in the model.

Creation errors that propagate carry `exc.creation_result` for the attempted
item and `exc.batch_result` for interrupted batches. Check `completed_steps`,
`write_completed`, `failed_indices` (zero-based), `partial_success` and
`interrupted` before retrying. A missing acknowledgment is not proof that
nothing changed. Reconcile with the model instead of blindly replaying a batch.

### Verified edits and field provenance

`Point`, `Frame`, `Area`, `Cable`, `Link`, `Material` and `FrameSection` expose
`loaded_fields`, `is_loaded(name)` and `to_dict()` (loaded fields by default).
These describe which fields were populated, not whether a local edit has been
saved or a snapshot is still current. Constructor defaults are not evidence.

For authorized edits use `app.update_object_result`, `app.rename_object_result`
and `app.delete_object_result`. They verify by default. A `skipped` result is not
an edit. Check `status`, `verified`, `completed_steps`, `failed_step` and
`actual_name` or forward `to_dict()`. A later step can fail after earlier ones
succeeded (`partial`); an ambiguous write or failed readback may raise with
`exc.operation_result` (`unknown`). Re-read before deciding what to do next.
These operations do not roll back. Integer-returning methods are not receipts.

```python
# Inside an authorized session, with an existing isotropic material S.
from PySap2000.global_parameters import Units, UnitSystem
from PySap2000.structure_core import Material

Units.set_present_units(app.model, UnitSystem.N_M_C)
steel = Material.get_by_name(app.model, "S")
steel.m = 8000.0  # kg/m^3 in N-m-C
result = app.update_object_result(steel, fields=["m"])
print(result.to_dict())
```

For materials, supply a subset of `e`, `u`, `a`, `w` or `m`, never both density
options. Explicit fields can set zero where valid. With an object read from the
model, omitting `fields` infers edits against that read. Keep its units fixed.
Material setters check the requested values even when the native code is zero.
For frames, areas and cables the supported patch is `section`; links support
`property_name`, `fd_property_name` and `local_axis_angle`.

### Bulk reads, writes and quantities

```python
import PySap2000.bulk as bulk
from PySap2000.statistics import FrameMass, SteelUsage, ConcreteUsage, MaterialUsage

# Existing, analyzed model with frame 12, joint TIP and case DEAD.
rows = bulk.read_results(app.model, frames="12", points="TIP", load_cases="DEAD")
print(len(rows.frame_forces), len(rows.point_displacements))
print(FrameMass.calculate(app.model).total)       # all frame materials, kg
print(SteelUsage.calculate(app.model).total)      # STEEL only, kg
print(ConcreteUsage.calculate(app.model).volume_m3)
print(MaterialUsage.calculate(app.model, group_by="material").by_material)
```

**Migration:** use `FrameMass` rather than `SteelUsage` for all-material totals.
The frame material override takes precedence. `MaterialUsage` reports gross
volume and mass, not separate composite constituents. Rebar, cold-formed steel
and tendons are distinct native types. Group totals may overlap.

`bulk.read_point_loads`, `read_frame_loads`, `read_area_loads` and `read_results`
query a native group (`ALL` by default). Names filter returned rows locally;
`max_rows` rejects oversized responses, not the initial allocation. With
`read_point_restraints(model, source="table")` missing joints are read natively.
`read_frame_releases` and `read_frame_modifiers` preserve per-frame detail rather
than inferring defaults. Bound their fan-out with `max_objects`.

`bulk.read_joint_reactions` uses one group query and returns point-element
local components with case and step metadata. The raw group row limit applies
before filtering by joint name. `bulk.read_frame_releases` takes an optional
`on_error(name, error)` callback to report a failed frame read and continue.
The default propagates the first error.

`bulk.set_frame_sections(model, {"12": "S2"})` and
`bulk.set_point_restraints(model, {"TIP": [True] * 6})` are **writes**. The
mapping is validated first and each assignment checked before advancing.
On `COMError`, inspect `exc.batch_result` for verified, failed and remaining
objects. See [synthetic call counts and timings](https://github.com/HeisenbergJY1/PySap2000/blob/v3.0.0/ENGINEERING_EVIDENCE.md#bulk-benchmark).

### Verified load assignments

Use `PySap2000.bulk` to assign one load per named object in a single pattern.
Values use the current SAP2000 display units. Keep them fixed throughout the batch.

| Target | Bulk function | Value for each object |
| --- | --- | --- |
| Point | `set_point_load_forces` | Six force and moment components |
| Point | `set_point_load_displacements` | Six displacement and rotation components |
| Frame | `set_frame_load_points` | Magnitude at `dist` |
| Frame | `set_frame_load_distributed` | Uniform magnitude or `(start, end)` pair |
| Area | `set_area_load_uniform` | Magnitude along `direction` |
| Area | `set_area_load_surface_pressure` | Pressure on `face` with optional joint `pattern_name` |
| Area | `set_area_load_uniform_to_frame` | Magnitude with `dist_type` |

With an unlocked model containing frames `12` and `13` and load pattern `DEAD`,
the following example appends a triangular load and a uniform load.

```python
from PySap2000 import bulk

report = bulk.set_frame_load_distributed(
    model, {"12": (10.0, 0.0), "13": 5.0}, "DEAD",
    dist1=0.25, dist2=0.75, rel_dist=True, max_objects=2,
)
print(report.completed_objects)
```

Each batch checks the requested objects and load pattern before writing.
For each object the SDK reads that load family before and after the write,
including repeated rows. By default it expects one more row. With
`replace=True` it expects a single row for that pattern and preserves other
patterns. Frame checks use relative or absolute stations as requested.

The first native failure or readback mismatch stops the batch. Inspect
`COMError.batch_result` before taking further action. A failed pre-read leaves
that object in `remaining_objects`. A `failed_object` may already have changed.
There is no rollback or automatic retry. Existing single-object setters in
`PySap2000.loads` retain their defaults and accept `verify=True` for these checks.

### Scoped analysis evidence

`comparison.capture_fingerprint` samples geometry, assignments, referenced frame
sections and their materials by default. Use `frames` to limit the sample and
`sections` to include proposed properties. Normal result reads do not hash the model.

```python
from PySap2000.comparison import run_analysis_with_evidence, check_result_evidence

# Explicit solver run on a saved model. Store the JSON-compatible receipt in the host.
receipt = run_analysis_with_evidence(app.model, "DEAD", frames="12",
    domains=["geometry", "assignments", "sections", "materials", "loads", "load_cases"])
# Later, with the same saved model open; this check does not run analysis.
report = check_result_evidence(app.model, receipt)
print(report["status"], report["changed_domains"], report["unfinished"])
```

The optional `load_cases` domain includes selected static and buckling load
entries and Eigen/Ritz modal definitions. `loading.get_modal_definition`
returns the mode limits, initial case, ordered vectors and subtype-specific
settings. Unsupported case types raise `UnsupportedCaseDefinition` from
`PySap2000.inspection.reads` when this domain is requested.

`unchanged_in_scope` is **not** proof of global freshness or engineering acceptance.
Read the needed results again. See [exact coverage and limits](https://github.com/HeisenbergJY1/PySap2000/blob/v3.0.0/ENGINEERING_EVIDENCE.md#scoped-input-evidence).

### Verification

The default test command runs `tests_pure` and `tests_unit`. Unit tests block
real COM connection entry points. Tests for optional workstation scripts and
rendering packages skip when their dependencies are absent.

The `smoke` marker covers public package imports, native argument-count checks
against a portable SAP2000 26 type-library snapshot, strict wrapper tests, and
38 result readers with valid, empty, failed and truncated responses. Static
signature checks do not prove argument semantics or behavior in every version.

`pytest tests_live --sap2000-live` explicitly starts a separate, hidden SAP2000
instance and closes only that instance. It checks geometry/load round trips, result
options, edits, shell results, and a cantilever with reaction equilibrium and
analytical displacement checks. Temporary models use pytest's temporary
directory. Without the flag, the live tests skip. Set `PYSAP2000_EXE` to choose
the SAP2000 executable; set `PYSAP2000_RECORD_DIR` to save raw return values.
These tests have been run on SAP2000 26.3.0; other supported versions still need
version-specific integration checks.

The legacy `tests/` suite has been removed. Use the offline suites or the
explicitly enabled, isolated live suite above.

Native-contract corrections include these intentional behavior changes:

- Template helpers initialize the new model's units separately. `new_wall` uses
  total width/height and converts them to native subdivision dimensions.
- `DatabaseTables.get_table_output_options` and `set_table_output_options` use
  the 18 actual result-display settings. The old object-category arguments were
  not valid SAP2000 options and are no longer accepted.
- `get_step_label(model, case, step_num)` queries one step and returns a one-item
  list on success. `get_joint_resp_spec(..., named_set=...)` exposes actual
  spectrum axes, damping and ordinate data.
- Area point edits operate on preselected edges or objects; named-point calls
  that the native API cannot represent now raise `ValueError`. Extrusion accepts
  explicit `names` and `section` keywords; radial extrusion supports native
  global axes and rejects unsupported axis directions.
- Cable temperature/strain readers use the verified native column order; cable
  force queries use the line-element `FrameForce` API. Truncated result arrays
  raise `ResultError` instead of silently creating zero-valued results. Absent
  step-type strings returned as `None` by COM are normalized to empty strings.
- Extrusion failures raise `COMError` with `details["created_names"]`, including
  objects already returned by SAP2000. A failed edit may have changed geometry;
  callers can inspect these names before deciding whether to retry.

## More examples

Run the model snippets below inside an active `with Application() as app:`
context with units set explicitly. They assume the referenced joints,
frames, sections, and `DEAD` load pattern/case already exist. Apply
restraints and loads before saving and analyzing the model; retrieve
results and run design after analysis succeeds.

### Unified visualization

```python
from PySap2000 import Application
from PySap2000.visualization import extract_scene, visualize

with Application() as app:
    scene = extract_scene(app.model)

    # PyVista desktop display
    visualize(scene, backend="pyvista", solid=True)

    # Or pass the SAP model directly
    visualize(app.model, backend="pyvista")
```

PyVista reuses matching frame profiles within each mesh build and merges
the collected frame or area meshes in one operation. The profile cache
ends with that build, so a later build reads the current scene definitions.

Scene extraction accepts missing connectivity tables for geometry categories
verified to contain no objects. Missing data for nonempty categories, or
categories whose emptiness cannot be verified, remains a diagnostic issue
in `scene.metadata.issues` and marks the scene incomplete.

### Convert display values without changing the model

`UnitConversion` accepts all 16 display systems. Use `from_units(app.get_units())`
when reading a live model and keep the same display units throughout the read.
The following example runs offline.

```python
from PySap2000.global_parameters import (
    ENGINEERING_UNITS, SI_UNITS, Quantity, UnitConversion, UnitSystem,
)

units = UnitConversion.from_units(UnitSystem.KN_M_C)
length_mm = units.convert(3.5, Quantity.LENGTH)                  # 3500 mm
native_length = units.to_native(length_mm, Quantity.LENGTH)     # 3.5 m
stress_mpa = units.convert(250000, Quantity.STRESS, "MPa")     # 250 MPa
load = units.convert(5, Quantity.PRESSURE)                      # 5 kN/m^2
force_n = units.convert(12, Quantity.FORCE, SI_UNITS[Quantity.FORCE])
assert force_n == 12000
assert ENGINEERING_UNITS[Quantity.MOMENT] == "kN*m"
```

Both directions default to `ENGINEERING_UNITS`. The read-only profiles map
each quantity to a case-sensitive unit label. Pass an explicit label to choose
a different unit for one value. Incompatible labels, booleans and nonfinite
values raise `ValueError`. Existing readers and writers retain their unit
conventions. Skip conversion for values already expressed in the desired unit,
including the computed mass per length on a frame section.

Use `TEMPERATURE_INCREMENT` for temperature loads. Only `TEMPERATURE`
applies the Fahrenheit offset. `GEOMETRY_ANGLE` takes native degrees and
`ROTATION` takes native radians. `MASS_DENSITY` and `WEIGHT_DENSITY` use
separate dimensions and do not assume a gravitational acceleration.

### Efficient frame reads and weights

`Frame.get_basic(model, name)` reads endpoints and section assignment in two COM
calls. `Frame.get_by_name(model, name)` keeps the full read by default; its
keyword-only `include_details` and `calculate_weight` flags can skip that work
independently. `Frame.get_all(model, include_length=False)` skips the coordinate
lookup and length calculation. `FrameSection.get_basic(model, name)` and
`FrameSection.get_all(model, calculate_weight=False)` skip density and unit reads.

Section dimensions and `area` stay in display units. `FrameSection.weight_per_meter`
is mass in kg/m; `Frame.weight`, `SteelUsage` and `CableUsage` report kg. These
paths read the current units and convert in Python with `UnitConversion` for all
16 `UnitSystem` values. They never call `SetPresentUnits`, even temporarily.
Keep display units fixed during the read. Uncalculated mass is `None`, **not**
`0.0`; test with `is None`. A nonprismatic section has no single kg/m value;
frame quantities integrate the linear section area along each occupied segment.
The reference span uses fixed lengths first, scales overlong fixed segments,
and distributes the remaining length by relative weights. Longitudinal offsets
use the corresponding end areas. A frame material overwrite governs every
segment and the material type filter. Unresolved mixed materials without a
member overwrite, nested sections and incomplete definitions raise an error.
`Frame.get_all(model, include_material_overwrite=True)` also returns the optional
`material_overwrite` on each frame in the same assignment-table read.
Use `PySap2000.statistics.frame_quantity` with native lengths, areas and mass
density plus a matching UnitConversion to reuse the kernel with API coordinates.

```python
from PySap2000.section import FrameSection
from PySap2000.structure_core import Frame

basic = Frame.get_basic(app.model, "1")
section = FrameSection.get_basic(app.model, basic.section)
assert section.weight_per_meter is None
kg_per_m = FrameSection.get_by_name(app.model, basic.section).weight_per_meter
details = Frame.get_by_name(app.model, "1", calculate_weight=False)
weights_kg = Frame.calculate_weights_batch(app.model, frames=[basic])
all_weights_kg = Frame.calculate_weights_batch(app.model, frames=None)
no_weights = Frame.calculate_weights_batch(app.model, frames=[])  # {}
```

Batch weights use the same validated model data as steel usage statistics and
share section/material reads. Results are masses in kilograms keyed by frame
name. `None` selects all frames; an empty list selects none. Supplied objects'
`.weight` fields update only after the whole calculation succeeds.
Missing or invalid required data raises a contextual error. Full frame reads
and batch weights continue to support GENERAL and SD (Section Designer)
sections.

Batch weights use the native exported connectivity table's `Length`
values, including SAP2000's export precision. For example, SAP2000 26.3
exports a length of `sqrt(2)` as `1.41421` in N-m-C units. The library
adds no further rounding. A direct `Frame._calculate_length()` instead
uses endpoint coordinates at their returned precision; table-based masses
can therefore differ slightly from masses based on coordinate lengths.

### Restraints and loads

```python
from PySap2000.point import set_point_restraint
from PySap2000.loads import set_point_load_force

# Fixed support
set_point_restraint(app.model, "1", [True]*6)

# Joint load: global (Fx, Fy, Fz, Mx, My, Mz)
set_point_load_force(
    app.model, "2", "DEAD",
    forces=(0.0, 0.0, -10.0, 0.0, 0.0, 0.0),
)
```

### Retrieve results

```python
from PySap2000.results import PointResults, FrameResults, result_output_selection

# Joint displacement
point_results = PointResults(app.model)
disp = point_results.get_displacement("2", load_case="DEAD")
print(f"Local-3 displacement: {disp.u3}")

# Frame forces
frame_results = FrameResults(app.model)
with result_output_selection(app.model, load_cases=["DEAD"]):
    forces = frame_results.forces("1")
```

### Batched result reads

`result_read_scope` selects output and restores the previous selection once for
several queries. Equivalent nested selections reuse that setup. Result values
are read afresh; methods keep their usual return types and row-count checks.
Use `nl_static_option=1`, `2` or `3` for envelopes, step-by-step output
or the last step. `preserve_output=True` restores both selection and the
nonlinear static option even without explicit overrides. A failed snapshot
leaves these settings untouched. If a read and restoration both fail, inspect
`restore_failures` on the original exception.

This example assumes point `1`, frame `BEAM`, and analyzed case `DEAD` exist.

```python
from PySap2000.results import PointResults, FrameResults, result_read_scope

with result_read_scope(app.model, load_cases=["DEAD"]):
    displacement = PointResults(app.model).get_displacement("1")
    forces = FrameResults(app.model).forces("BEAM")
```

Keep display units fixed throughout an explicit `result_read_scope`: unit
metadata is captured lazily and reused until the owning scope exits. Set units
before entering, and keep direct COM writes and model edits outside it.
Standalone `result_output_selection` remains compatible with unit changes
between queries: each query reads units afresh. When nested inside
`result_read_scope`, it shares that scope's fixed-unit contract. Each reader
retains its own coordinate-system and source metadata. With neither case nor
combo list, the current output selection is used; supplying either replaces
both selections, and empty lists select none.

### Steel design

```python
from PySap2000.design import (
    ItemType, SteelDesignCode, set_steel_code, start_steel_design,
    get_steel_summary_results,
)

set_steel_code(app.model, SteelDesignCode.CHINESE_2010)
start_steel_design(app.model)
results = get_steel_summary_results(app.model, "ALL", ItemType.GROUP)
```

### Interactive tables

```python
from PySap2000.database_tables import DatabaseTables

# Read a table
data = DatabaseTables.get_table_for_display(app.model, "Joint Coordinates")
for row in data.to_dict_list():
    print(row)

# Edit a table
result = DatabaseTables.edit_table(app.model, "Joint Coordinates", {
    0: {"XorR": "100"}
})
```

### Iterate selected table columns

`TableData.iter_rows(columns=None)` yields tuples, while `iter_dicts()`
yields one independent dictionary at a time. Pass `columns` to select
fields in the requested order; omit it for all fields. Unknown or duplicate
columns are rejected when the iterator is consumed. These iterate over the
table already in memory; they do not stream rows from SAP2000.

```python
from PySap2000.database_tables import DatabaseTables

data = DatabaseTables.get_table_for_display(app.model, "Joint Coordinates")
for joint, x in data.iter_rows(columns=["Joint", "XorR"]):
    print(joint, x)

for row in data.iter_dicts(columns=["Joint", "XorR"]):
    print(row["Joint"], row["XorR"])
```

`to_dict_list()` remains available when a complete list is needed.
`to_dataframe()` builds its pandas DataFrame from row tuples without an
intermediate dictionary list; pandas is optional. Keep the table shape
unchanged while consuming either iterator.

### Scoped table reads

Dynamic table metadata is read fresh by default. Use
`DatabaseTables.read_scope(model)` to reuse available-table metadata and
successful key resolutions during one read operation. Table rows are still
read afresh, and missing keys remain retryable. Nested scopes for the same
model share metadata. Active scopes temporarily hold a reference to the model;
reuse expires and that reference is released when the owning scope exits.
The next independent operation starts fresh.

```python
from PySap2000.database_tables import DatabaseTables

with DatabaseTables.read_scope(app.model):
    joints = DatabaseTables.get_table_for_display(app.model, "Joint Coordinates")
    frames = DatabaseTables.get_table_for_display(app.model, "Connectivity - Frame")
```

After writing directly through `app.model` inside a read scope, call
`DatabaseTables.clear_table_cache(app.model)` before the next table read.
It invalidates metadata in active scopes too. Library native-write hooks
automatically invalidate active table metadata.

## Configuration

```python
from PySap2000.config import config

# Strict mode: raise on COM failures
config.strict_mode = True

# Logging
from PySap2000.logger import setup_logger
setup_logger(level="DEBUG", log_file="pysap2000.log")
```

For tools that read logs, use one JSON object per line. The logger stays in a
single module; configuration and handlers are shared by all library modules.

```python
from PySap2000.logger import get_logger, setup_logger

setup_logger(level="INFO", log_file="logs/pysap2000.jsonl", log_format="json")
log = get_logger("workflow")
log.info("Analysis requested", extra={"event": "analysis_requested", "request_id": "run-42"})
```

JSON records contain UTC time, level, logger name, and message. Custom `extra`
fields are retained. COM failures add the operation/context, return code,
malformed-response flag, and strict-mode flag; exception logs preserve traceback
information. The default output remains text, and importing the library does not
configure console or file handlers.

Nonempty `Application.create_objects()` calls that return normally emit
`event="batch_create_completed"`. JSON output includes
`operation="create_objects"`, `created_count`, `skipped_count`,
`failed_count`, `attempted`, and `elapsed_seconds`. Counts describe the
attempted items, including returned failure codes.

A calling application must supply logs to its diagnostic or AI tools; logs are
not uploaded or read by an agent automatically. Log records help locate failures,
but callers must still inspect return values and exceptions. Avoid putting
credentials or complete model data into custom log fields.

Environment variables:

```bash
set PYSAP_STRICT_MODE=true
set PYSAP_LOG_LEVEL=DEBUG
```

## License

MIT License


## Reliability upgrade in 3.0.0

This release contains intentional compatibility
changes; review these before upgrading existing automation:

- Failed COM responses no longer expose stale payloads through `com_data`.
  Required reads of assignments, project data, editable tables, results and
  design summaries raise on failure even with `config.strict_mode=False`.
  An empty list requires a successful reply with a verified zero count.
  SAP2000 can return code 1 when no output case is selected. Handle the
  `COMError` and inspect the selection before interpreting results.
- The Chinese 2010 response spectrum now uses `characteristic_period` for
  native `Tg` in seconds. Replace the old `design_group` argument with the
  actual period. Periodic time histories still return `(times, values, cycles)`.
- `get_table_for_editing_csv_string` takes the native `group_name` argument.
  `divide_area` takes native `mesh_type` and `point_on_edge_from_point`.
  The unsupported `constrain_points` and `delete_original` arguments were
  removed. `merge_area` also drops `delete_original`. Merge and join read
  object names before and after the edit to identify the surviving name.
  After an uncertain edit, inspect the model before considering another write.
- `LinkSection.get_by_name` raises `SectionError` for unsupported detail types.
  The implemented types are linear, damper, gap and hook. A list of all
  properties fails if any requested detail cannot be read.
- Database `ApplyResult` includes `return_code`. `success` also requires zero
  fatal errors and zero error messages; warning-only imports may succeed.
- All six design summary readers reject missing columns, wrong value types and
  nonfinite numbers. A steel summary containing an error does not pass a check.
- Point restraints require six booleans; point force loads require six finite
  numbers. Short force arrays are no longer padded and long arrays are not truncated.
  Material, section, extrusion and writable-table inputs receive additional checks.
- Shell strain transverse components use their native average columns. The
  existing in-plane fields describe the top face; `*_bot` fields expose the bottom.
  Assembled joint mass exposes `mass_source`, and `elm` contains the point element.
  Its unavailable `obj` and legacy joint-spectrum displacement fields are `None`.
- Cable force rows preserve case-step and unit metadata. Unavailable sag/length
  are `None`; an empty maximum-tension query raises `ResultError`.
- Concrete design group selection is explicitly unsupported by SAP2000's native
  interface. Compatibility function names remain but raise `NotImplementedError`.
- Library native-write hooks invalidate active table metadata, including on
  model reset/open, analysis, object/property writes, table application and
  disconnection. Active operation scopes temporarily hold the model and expire
  on exit. Call `DatabaseTables.clear_table_cache(model)` after changes made
  directly through COM inside a scope.
- Batch exceptions keep their original type and include `batch_result` with
  completed and failed items. They still do not roll back model changes.
- Table data classes and enums now live in `database_tables.data_classes`;
  existing imports from `database_tables` and `database_tables.tables` remain valid.
- `Application()` honors configured connection defaults; `new_model()` honors
  configured default units. Explicit arguments take precedence.
- `Application.get_results()` now dispatches `displacement`, `reaction`,
  `frame_force`, `base_reaction` and `modal_period`. Object queries default to the
  `ALL` group; pass `name` and `item_type` to change the scope.
- `connection_timeout` and `operation_timeout` remain reserved compatibility
  settings. They do not cancel synchronous COM calls; changing them through
  `update_from_dict()` emits a deprecation warning.

The native signature check now fails on unrecognized direct calls within known
interfaces. All fields exposed by the 38 array-result readers have explicit
native mappings or documented unavailable values. This does not validate dynamic
calls, every SAP2000 feature, or every installed SAP2000 version.

Local real-model validation uses SAP2000 26.3.0. The isolated live suite includes
native table editing, a nonlinear cable with axial-force equilibrium, and a steel
design summary, in addition to the existing geometry, load, shell and cantilever
checks. CI is configured for Python 3.9–3.12 and clean wheel installation;
remote CI results and other SAP2000 versions require their own verification.


## Rhino model display (SpanCoreLink foundation)

The optional Rhino module runs inside Rhino Python 3.9. It never starts Rhino.
It consumes `Scene3D` snapshots; drawing and redraw callbacks do not read SAP2000.
Importing the display API does not initialize COM and does not require NumPy or
PyVista. SpanCoreLink continues to own commands, panels, project connections,
and controlled edits back to SAP2000.

```python
from PySap2000.visualization import extract_scene
from PySap2000.visualization.rhino import (
    DisplayOptions, preview_scene, import_scene, clear_preview,
)

# Use an active Application context `app`; run display calls on Rhino's UI thread.
scene = extract_scene(app.model)
preview = preview_scene(scene, options=DisplayOptions(labels=True))
preview.highlight([("frame", "1")])
preview.set_options(groups={"Roof"}, color_by="section", mesh_wires=False)
preview.hide()
preview.show()
# Reuse the same document/slot without adding document objects.
updated_scene = extract_scene(app.model)
preview.update(updated_scene)
print(preview.status, preview.issues, preview.stats)

# Explicitly create editable, undoable Rhino document objects.
result = import_scene(scene, create_solid=True)
print(result["stats"], result["issues"])
clear_preview()
```

- A preview slot belongs to one Rhino document. Closing a preview or document
  releases its conduit, meshes, geometry and event handlers.
- `SceneMetadata.model_id` identifies the source, independently of its display
  name. `extract_scene(model, source_id=...)` allows a persistent application-owned
  ID; otherwise saved SAP2000 files use their full path and unsaved models use a
  process/session identity. Standalone scenes receive a unique ID. Preserve that
  ID when refreshing or serializing a source.
- Identities include the object category: `("frame", "1")` and `("cable", "1")`
  are different objects. Imported Rhino objects carry source/category/name tags.
  `result["objects"]` maps identities to **all** created parts.
- Import refresh replaces only library-owned objects from the same source and
  root layer. Failed objects keep their previous geometry. Incomplete extraction
  and filtered/group-scoped imports do not remove objects merely absent from the new subset.
  `clear_imported()` explicitly clears owned geometry and preserves user objects.
- Scene dimensions are converted to Rhino document units; changing the document
  units requires refreshing the preview/import. Symbol size is specified in metres.
  Profile width/height are mapped to the actual SAP2000 local axes. Unknown or
  incomplete sections fall back to an axis line with an issue, not an invented solid.
- Restraints use the node's actual local basis. Red, green and blue correspond to
  local directions 1, 2 and 3. A capped line marks a translation restraint and an
  arc marks a rotation restraint. Numbering is off by default. Set `labels=True`
  and `label_identities` to limit labels to particular objects.
- Solid members follow the analysis axis, without insertion offsets or end
  offsets. Areas display their reference surface and cables display their
  endpoint chord. Unknown cable dimensions and unsupported hollow tapered
  sections fall back to the axis with a diagnostic.
- `preview.issues` reports extraction or display problems with a code, severity
  and action. `preview.stats` reports preparation time, compilation time and
  geometry reuse. `DisplayOptions(strict=True)` rejects an update when required
  geometry cannot be prepared or compiled, leaving the preceding preview intact.
- `extract_scene(..., kinds={"point"})` reads the selected categories and records
  their coverage. Import refresh only removes stale geometry from covered kinds.
- `RhinoBuilder.build_model()`, JSON import and category helpers remain compatibility
  entrypoints and delegate to the scene importer. The legacy point and area
  functions also use the shared importer. They convert SAP2000 units into Rhino
  document units by default. An explicit `unit_scale` retains the old multiplier
  from SAP2000 present-unit coordinates to Rhino document coordinates.
- `visualize(scene, backend="rhino")` now previews the scene. Use `import_scene()`
  for persistent document geometry. Existing legacy JSON only contains its original
  Model3D content and does not acquire nodes, areas or restraints automatically.
- Loads, analysis results, click picking, constraint springs/end releases and
  SpanCoreLink panels/synchronization are outside this foundation release.

Offline checks run with `uv run pytest`.
