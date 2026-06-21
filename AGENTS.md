# AGENTS.md

This file provides guidance to Codex (Codex.ai/code) when working with code in this repository.

## Project Overview

PySap2000 is a Python wrapper for SAP2000 structural analysis software, using comtypes to interface with SAP2000's COM API. The library provides a Pythonic API inspired by the dlubal.api design pattern.

**Critical Requirements:**
- Windows only (SAP2000 COM interface limitation)
- SAP2000 must be running before connecting
- Python 3.7+

## Development Commands

### Testing
```bash
# Run all tests (requires SAP2000 running)
pytest tests/

# Run specific test file
pytest tests/test_frame.py

# Run by marker
pytest tests/ -m point
pytest tests/ -m frame

# Run by name pattern
pytest tests/ -k "test_create"

# Verbose output
pytest tests/ -v
```

**Important:** Tests require a running SAP2000 instance. The session-scoped `app` fixture connects once and is shared across all tests.

### Installation
```bash
# Development install
pip install -e .

# With optional dependencies
pip install -e .[dev]
pip install -e .[all]
```

## Architecture

### Core Design Pattern

The library follows a **data class + function** pattern inspired by dlubal.api:

1. **Core objects** (`structure_core/`) are pure data classes: `Point`, `Frame`, `Area`, `Cable`, `Link`, `Material`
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
- `setup_logger(level, log_file)`: Configure logging
- `get_logger(name)`: Get module-specific logger

## Common Patterns

### Connecting to SAP2000
```python
from PySap2000 import Application

# Connect to running instance (default)
with Application() as app:
    model = app.model
    # work with model

# Start new instance
with Application(attach_to_instance=False, program_path="C:\\...") as app:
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
from PySap2000.loads import PointLoad, FrameLoad

app.create_object(PointLoad(
    load_pattern="DEAD",
    points=["2"],
    fz=-10.0
))
```

### Running Analysis
```python
# Run analysis
app.calculate()

# Or use analyze module
from PySap2000.analyze import run_analysis
run_analysis(app.model)
```

### Getting Results
```python
from PySap2000.results import PointResults, FrameResults

point_results = PointResults(app.model)
disp = point_results.get_displacement("2", load_case="DEAD")

frame_results = FrameResults(app.model)
forces = frame_results.get_forces("1", load_case="DEAD")
```

## Important Notes

- **COM Connection Lifecycle**: Always use context manager (`with Application()`) to ensure proper cleanup. The `__exit__` method handles COM object release and garbage collection.

- **Batch Operations**: Use `database_tables` module for bulk operations - it's more efficient than individual COM calls for large datasets.

- **Error Handling**: COM failures are logged as warnings by default. Enable `config.strict_mode = True` to raise exceptions instead.

- **Units**: Always set units explicitly using `Units.set_present_units(model, UnitSystem.KN_M_C)` before creating objects.

- **Object Naming**: SAP2000 uses string names internally. Numeric IDs in Python objects (e.g., `Point(no=1)`) are converted to strings ("1") when passed to COM.

- **Test Dependencies**: The `ensure_base_points` fixture in `conftest.py` creates base points before all tests run, since multiple test files depend on them.
