# AGENTS.md

This file provides guidance to Codex (Codex.ai/code) when working with code in this repository.

## Project Overview

PySap2000 is a Python wrapper for SAP2000 structural analysis software, using comtypes to interface with SAP2000's COM API. The library provides a Pythonic API inspired by the dlubal.api design pattern.

**Critical Requirements:**
- Windows only (SAP2000 COM interface limitation)
- SAP2000 must be running before connecting
- Python 3.9–3.12 (`>=3.9,<3.13`); use Python 3.12 for development and MCP

## Development Commands

### Testing
```bash
# Run offline tests (default; SAP2000 is not required)
pytest

# Run offline smoke tests
pytest -m smoke

# Run a specific offline test file
pytest tests_unit/test_native_api_contracts.py

# Run offline tests with verbose output
pytest tests_unit -v

# Run isolated real tests (new SAP2000 instance, temporary models)
pytest tests_live --sap2000-live
```

**Important:** `tests_pure/` and `tests_unit/` run offline and block live COM connections. `tests_live/` requires the explicit `--sap2000-live` option and creates and closes a separate SAP2000 instance with temporary models; never use the existing model for these tests.

### Installation
```bash
# Development install
pip install -e .

# With optional dependencies
uv sync
pip install -e .[all]
```

## Repository Layout

- `src/PySap2000/` contains all library modules, `py.typed`, and visualization assets.
- `tests_pure/`, `tests_unit/`, and `tests_live/` remain at the repository root.
- Install the checkout with `uv sync` or `python -m pip install -e .` before testing.
- Tests must import the installed package; do not restore parent-directory `sys.path` hacks.
- Public imports remain `PySap2000.*`; paths below are relative to `src/PySap2000/`.

## Architecture

### Core Design Pattern

The library follows a **data class + function** pattern inspired by dlubal.api:

1. **Core objects** (`structure_core/`) are data classes with CRUD and convenience methods: `Point`, `Frame`, `Area`, `Cable`, `Link`, `Material`
2. **Extended functionality** is provided through module-level functions in dedicated packages
3. **Application class** provides unified CRUD interface with context manager support

### Key Components

**Application (`application.py`)**
- Connection manager using context manager pattern
- Unified `create_object()`, `delete_object()` interface
- Handles COM connection lifecycle and cleanup
- Two modes: attach to running instance (default) or start new instance

**COM Helper (`com_helper.py`)**
- `com_ret()`: Extract return codes from COM calls, auto-logs failures
- `com_data()`: Extract data from COM return tuples
- Integrates with `config.strict_mode` to optionally raise exceptions on COM failures

**Structure Core (`structure_core/`)**
- `Point`: Node objects with coordinates
- `Frame`: Beam/column elements
- `Area`: Shell/plate elements
- `Cable`: Cable elements
- `Link`: Connection elements
- `Material`: Material definitions

**Functional Modules** (operate on core objects):
- `point/`: Restraints, springs, masses, local axes
- `frame/`: Sections, releases, hinges, modifiers
- `area/`: Thickness, mesh, offsets, springs
- `cable/`: Sections, modifiers, output stations
- `link/`: Sections, local axes
- `section/`: Section property definitions
- `loading/`: Load patterns, cases, combinations, mass sources
- `loads/`: Apply loads to elements (point, frame, area, cable)
- `results/`: Extract analysis results (displacements, forces, stresses)
- `design/`: Steel/concrete design per various codes
- `database_tables/`: Read/write SAP2000 interactive database tables
- `constraints/`: Rigid links, diaphragms, equal DOF constraints
- `global_parameters/`: Units, model settings, project info

### Configuration

**Config (`config.py`)**
- `config.strict_mode`: When True, COM failures raise exceptions instead of just logging warnings
- Environment variables: `PYSAP_STRICT_MODE`, `PYSAP_LOG_LEVEL`

**Logging (`logger.py`)**
- `setup_logger(level, log_file, log_format="text")`: Configure text or JSON logging
- `get_logger(name)`: Get module-specific logger
- JSON logs retain structured `extra` fields and exception tracebacks; COM failures include operation, return code, and strict-mode state.
- Nonempty `create_objects()` calls that return normally emit `batch_create_completed` with `operation`, `created_count`, `skipped_count`, `failed_count`, `attempted`, and `elapsed_seconds`.
- Keep logging in `logger.py` unless responsibilities require a real split; host applications own log setup and delivery to any AI tools.

## Common Patterns

Run model snippets inside an active `with Application() as app:` context
with units set explicitly. Create joints and frames under unused names, with
the referenced section already defined. Property, load, and result snippets
assume the referenced objects and `DEAD` load pattern/case exist. Save and
successfully analyze the model before querying results.

### Connecting to SAP2000
```python
from PySap2000 import Application
from PySap2000.global_parameters import Units, UnitSystem

# Connect to running instance (default)
with Application() as app:
    model = app.model
    Units.set_present_units(model, UnitSystem.KN_M_C)
    # work with model

# Attach to a specific running SAP2000 process (optional).
# with Application(process_id=1234) as app:
#     model = app.model

# Start a new instance using automatic executable discovery.
with Application(attach_to_instance=False) as app:
    model = app.model
    Units.set_present_units(model, UnitSystem.KN_M_C)
    # work with model
```

### Creating Objects
```python
from PySap2000.structure_core import Point, Frame

# Create nodes
app.create_object(Point(no=1, x=0, y=0, z=0))
app.create_object(Point(no=2, x=10, y=0, z=0))

# Create frame
app.create_object(Frame(no=1, start_point=1, end_point=2, section="W14X30"))
```

### Host and Agent Contracts

- Use `get_basic(model, name)` on Point, Frame, Area, Cable, Link or FrameSection
  for a core read without extra length/mass calculations. Only expose loaded
  fields. `get_operation_contract(callable)` from `PySap2000` describes model
  effects and possible calculations; `None` is unclassified, not permission.
- Required name lists, basic reads, point/frame bulk reads and quantity inputs
  fail on nonzero or malformed COM responses even outside strict mode. Preserve
  `COMError.details`; never replace a failed read with zero or an empty list.
  Request `DatabaseTables.get_table_for_display(..., required=True)` for required data.
- `app.create_object_result(obj)` performs a write. Forward `to_dict()` and use
  `status` and `actual_name`, not the requested name or a bare integer. A verified
  skip is not a write. Custom `_create` hooks must use `CreateSkip.ALREADY_EXISTS`;
  a plain -1 is a failure. `create_object` retains its legacy integer API.
- Batches are not transactions. On exceptions inspect `exc.creation_result` and
  `exc.batch_result` when present; check completed steps and partial success and
  reconcile against the model before retrying.

### Efficient Frame Operations

- `Frame.get_basic(model, name)` reads endpoints and section in two COM calls.
  `Frame.get_by_name(model, name, *, include_details=True, calculate_weight=True)`
  keeps full reads by default; either flag can disable its corresponding work.
- `FrameSection.get_by_name(model, name, calculate_weight=False)` from
  `PySap2000.section` skips kg/m calculation; the default remains `True`.
  `Frame.get_all(model, include_length=False)` avoids the joint table and length
  calculation. `FrameSection.get_all(model, calculate_weight=False)` skips mass.
- Do not switch units for mass. Section, frame, steel and cable quantities use
  the current display units and `UnitConversion` in Python (all 16 systems).
  Keep units fixed during a read. Section area stays in display units; computed
  section mass is kg/m. Uncalculated mass is `None`, not `0.0`. Nonprismatic
  sections have no uniform kg/m and are rejected by frame mass calculations.
- `Frame.calculate_weights_batch(model, frames=None)` returns masses in kg keyed
  by frame name, using the validated statistics data path. `None` means all
  frames and `[]` returns `{}`. Supplied `.weight` fields update only after every
  required read and calculation succeeds; failures raise contextual errors.
  Full frame reads and batch weights preserve support for GENERAL and
  SD (Section Designer) sections.
  Batch weights inherit native connectivity `Length` export precision:
  SAP2000 26.3 exports `sqrt(2)` as `1.41421` in N-m-C. The library adds
  no rounding; direct `Frame._calculate_length()` uses endpoint coordinate
  precision, so table-based and coordinate-based results can differ.
- `app.create_objects(...)` shares object/point/section name lookups within that
  batch. Each subsequent batch reads fresh name lists. Failed name-list reads
  raise errors and are never cached as verified empty sets. Failed native
  creates invalidate the snapshot so retries detect partially created objects.

### Table Read Scopes

`DatabaseTables.read_scope(model)` reuses available-table metadata and
successful key resolutions within one operation. Active scopes temporarily
hold a reference to the model; reuse expires and the reference is released
when the owning scope exits. Each independent operation starts fresh. Table
rows stay fresh even inside a scope, and missing keys remain retryable.
Library native-write hooks invalidate active table metadata. After direct
`app.model` writes inside a scope, call
`DatabaseTables.clear_table_cache(app.model)` before reading tables again;
this invalidates active scopes as well. SAP2000 display-table reads clear the
current object selection, so an outer read scope snapshots and restores the
exact typed selection once. A standalone `get_table_for_display()` call gets a
short scope automatically. If a selected object type cannot be restored through
the native API, the table call fails before changing selection.

For row consumers, use `TableData.iter_rows(columns=None)` for tuples or
`iter_dicts(columns=None)` for lazy dictionaries. Projections preserve the
requested order and reject unknown/duplicate fields when consumed. The
table is already in memory; do not change its shape during iteration.
`to_dict_list()` remains compatible, and `to_dataframe()` streams tuples
into pandas without constructing an intermediate dictionary list.

### Setting Properties (via functional modules)
```python
from PySap2000.point import set_point_restraint
from PySap2000.frame import set_frame_section

# Fixed support
set_point_restraint(app.model, "1", [True]*6)

# Assign section
set_frame_section(app.model, "1", "W14X30")
```

### Applying Loads
```python
from PySap2000.loads import set_point_load_force

# Global (Fx, Fy, Fz, Mx, My, Mz)
set_point_load_force(
    app.model, "2", "DEAD",
    forces=(0.0, 0.0, -10.0, 0.0, 0.0, 0.0),
)
```

### Running Analysis
```python
# Save the model, then run analysis.
app.save_model()
app.calculate()

# Or use analyze module
from PySap2000.analyze import run_analysis
run_analysis(app.model)
```

### Getting Results
```python
from PySap2000.results import PointResults, FrameResults, result_output_selection

point_results = PointResults(app.model)
disp = point_results.get_displacement("2", load_case="DEAD")

frame_results = FrameResults(app.model)
with result_output_selection(app.model, load_cases=["DEAD"]):
    forces = frame_results.forces("1")
```

### Batched Result Reads

Use `from PySap2000.results import result_read_scope` and wrap related queries
in `with result_read_scope(app.model, load_cases=["DEAD"]):`. Output selection
is set/restored once; equivalent nested selections reuse it. Existing readers
retain their return types and result values are read afresh. Keep display units
fixed inside an explicit `result_read_scope` because unit metadata is captured
once lazily; reuse ends when the owning scope exits. Set units before entering;
keep direct COM writes and model edits outside the scope. Standalone
`result_output_selection` reads units afresh for each query and allows units
to change between queries. When nested inside `result_read_scope`, it shares
that scope's fixed-unit contract.

## Important Notes

- **COM Connection Lifecycle**: Always use context manager (`with Application()`) to ensure proper cleanup. The `__exit__` method handles COM object release and garbage collection.

- **Batch Operations**: Use `database_tables` module for bulk operations - it's more efficient than individual COM calls for large datasets.

- **Error Handling**: COM failures are logged as warnings by default. Enable `config.strict_mode = True` to raise exceptions instead.

- **Units**: Always set units explicitly using `Units.set_present_units(model, UnitSystem.KN_M_C)` before creating objects.

- **Object Naming**: SAP2000 uses string names internally. Numeric IDs in Python objects (e.g., `Point(no=1)`) are converted to strings ("1") when passed to COM.


## Rhino display boundary

- Keep reusable Rhino drawing in `visualization/rhino/`; SpanCoreLink owns plugin UI and workflows.
- Prefer `preview_scene(Scene3D)` for transient display and `import_scene(Scene3D)` for editable document geometry.
- Never call SAP2000 COM from drawing callbacks. Extract a scene first.
- Preserve `SceneMetadata.model_id` across refreshes and qualify identity by object category.
- Do not delete unmanaged Rhino geometry. Partial/failed extraction must not be treated as an empty authoritative model.
- Optional `tests_live/test_rhino_runtime.py --rhino-live` uses an isolated headless Rhino runtime and temporary documents.
