# PySap2000

Python wrapper for SAP2000. It uses `comtypes` to call the COM API and exposes a Pythonic interface for working with SAP2000 models.

## Requirements

- Windows (SAP2000 COM is Windows-only)
- Python 3.9.x only (`>=3.9,<3.10`), matching the Rhino host runtime
- SAP2000 v24 or later

## Installation

Core package:

```bash
pip install pysap2000
```

Optional visualization dependencies:

```bash
pip install pysap2000[vis]

# Compatibility alias for all supported optional library dependencies
pip install pysap2000[all]
```

The former `agent` and `converters` extras are no longer provided. The base
installation requires only `comtypes`; visualization dependencies remain optional.

## Development with uv

This repository uses `uv` as the primary development workflow.

Install Python 3.9 and create the project environment:

```bash
uv python install 3.9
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
scripts/          Release tools
docs/             Documentation and local API reference material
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
| `statistics` | Steel usage statistics |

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
- Use `with app.temporary_units(UnitSystem.KN_M_C):` when a calculation needs
  temporary units. Nested scopes restore the previous setting, including after
  exceptions. `ModelExtractor` infers the conversion to metres from model units
  unless an explicit `unit_scale` is supplied.
- `calculate()` respects existing enabled cases. Pass `case_names=["DEAD"]` to
  temporarily select specific cases. The model must be saved first; completion
  is checked unless `verify=False`. Previous run flags are restored.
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
  `config.strict_mode=True` raises `COMError` on failed COM return codes; its
  `details` includes the return code and context. Malformed responses fail too.

Behavior changes in this optimization round: failed batches no longer return
success; single-point queries no longer fabricate zero results or choose the
first of several rows; analysis no longer silently enables every case; geometry
scaling no longer assumes millimetres. Existing public names remain available.

The default test command runs `tests_pure` and `tests_unit`. Unit tests block
real COM connection entry points. Tests for optional workstation scripts and
rendering packages skip when their dependencies are absent.

The `smoke` marker covers public package imports, native argument-count checks
against a portable SAP2000 26 type-library snapshot, strict wrapper tests, and
38 result readers with valid, empty, failed and truncated responses. Static
signature checks do not prove argument semantics or behavior in every version.

`pytest tests_live --sap2000-live` explicitly starts a separate, hidden SAP2000
instance and closes only that instance. It tests geometry/load round trips,
result options, edits, shell results, and a cantilever with reaction equilibrium
and analytical displacement checks. Temporary models use pytest's temporary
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

### Efficient frame reads and weights

`Frame.get_basic(model, name)` reads endpoints and section assignment in two COM
calls. `Frame.get_by_name(model, name)` keeps the full read by default; its
keyword-only `include_details` and `calculate_weight` flags can skip that work
independently. A basic read leaves detail and weight fields at their defaults.

For section reads, `FrameSection.get_by_name(model, name, calculate_weight=False)`
(from `PySap2000.section`) skips unit-weight calculation; the default is `True`.

```python
from PySap2000.structure_core import Frame

basic = Frame.get_basic(app.model, "1")
details = Frame.get_by_name(app.model, "1", calculate_weight=False)
weights_kg = Frame.calculate_weights_batch(app.model, frames=[basic])
all_weights_kg = Frame.calculate_weights_batch(app.model, frames=None)
no_weights = Frame.calculate_weights_batch(app.model, frames=[])  # {}
```

Batch weights use the same validated model data as steel usage statistics and
share section/material reads. Results are masses in kilograms keyed by frame
name. `None` selects all frames; an empty list selects none. Supplied objects'
`.weight` fields update only after all reads and unit restoration succeed.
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


## Reliability upgrade candidate: 3.0.0rc1

This is an unpublished release candidate. It contains intentional compatibility
changes; review these before upgrading existing automation:

- Failed COM responses no longer expose stale payloads through `com_data`.
  Strict mode propagates failures from object, load, property and design readers.
  Non-strict readers retain their documented empty/default response where possible.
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
checks. CI is configured for Python 3.9 and clean wheel installation;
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

Offline checks run with `uv run pytest`. Isolated RhinoCommon tests use
`pytest tests_live/test_rhino_runtime.py --rhino-live` with `rhinoinside` installed
in the test environment (not a library dependency). Set `RHINO_SYSTEM_DIR` when
Rhino is not in its default location. They create/dispose their own headless Rhino
instance and documents; they do not edit the user's active document. SAP2000 scene
direction tests use `pytest tests_live/test_rhino_scene_extraction.py --sap2000-live`.
