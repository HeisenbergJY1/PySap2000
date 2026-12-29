# Changelog

## 3.2.2

- Integrate nonprismatic frame mass and volume over assigned spans, with material overwrites taking precedence. Share the calculation between material statistics, frame weights and drawing data.
- Add optional bulk MatProp projection to Frame.get_all.

## 3.2.1

- Limit source archives to the SDK and required build and installation files. No runtime API changes.

## 3.2.0

- Add typed case definitions for response spectrum and four time-history case types, plus a lightweight output-grid query. Preserve current display units and ordered excitations.
- Add checked, temporary output options for histories, static steps, vibration and buckling ranges, and named cuts. Keep legacy getters and imports.
- Accept generated analysis points without a geometric object name when the point element is identified. Expose analysis point and section cut inventories.
- Handle verified trailing padding in restricted SAP2000 26.3 vibration modes. Keep malformed and incomplete results visible to callers.
- Document native reply arrays for custom excitation function setters. Their runtime return values remain unchanged.

## 3.1.0 — 2026-12-16

- Support Python 3.9 through 3.12 and use Python 3.12 as the development
  interpreter, matching both MCP server processes.
- Run CI on all four supported Python versions and preserve existing read-audit
  digests across Python 3.12's AST change.

PySap2000 and the MCP server are released together at 3.1.0. SAP2000 26.3.0
was verified with isolated temporary models on Python 3.12. Python 3.10 and
3.11 are covered by CI configuration; hosted CI results are recorded on the
release commit.

Install with `py -3.12 -m pip install "pysap2000==3.1.0"`. Python 3.9 remains
supported, including for Rhino hosts.

## 3.0.0 — 2026-12-15

Stable 3.0 SDK release for Windows with Python 3.9. Includes the changes from
3.0.0rc1 and the additions below. SAP2000 26.3.0 was verified with isolated
temporary models. Other SAP2000 versions remain compatibility targets.
The MCP server is released separately.

Install with `py -3.9 -m pip install "pysap2000==3.0.0"`.

- Add opt-in name, geometry and section verification to single and batch
  creation, with separate consent for binding a new frame to named joints.
- Support grouped joint reactions, per-frame release read errors and scoped
  nonlinear static output. Preserve restoration errors alongside query errors.
- Read Eigen and Ritz definitions and include them in the optional
  `load_cases` fingerprint domain.

- Add seven verified load assignment methods to `PySap2000.bulk` for points,
  frames and areas. Single-object load setters support opt-in `verify=True`.
  On failure, `COMError.batch_result` records confirmed and unattempted objects.

- Add opt-in conversion between SAP2000 display values and engineering or SI units
  through `Quantity`, `UnitConversion.convert` and `UnitConversion.to_native`.
- Correct the degree symbol in `Units.get_temp_unit` for Celsius and Fahrenheit.

## 3.0.0rc1 — 2026-12-14

Release candidate for the PySap2000 SDK. Intended for evaluation on Windows
with Python 3.9 (`>=3.9,<3.10`). SAP2000 26.3.0 has been exercised with isolated
temporary models. SAP2000 v24 and later remain compatibility targets; this
does not certify each version. The MCP server is released separately.

### Added

- Basic object reads, loaded-field provenance and explicit operation contracts
  for hosts that need to distinguish observed fields from constructor defaults.
- Structured creation, update, rename and deletion outcomes, including verified
  skips, assigned names, completed steps and partial or uncertain writes.
- Shared batch name lookups, grouped load/result reads and verified assignment
  writes through `PySap2000.bulk`.
- `FrameMass`, `ConcreteUsage` and `MaterialUsage`, alongside steel-only
  `SteelUsage`. Mass conversion supports all 16 display unit systems without
  changing SAP2000 display units.
- Read-only model inspection, analysis/design statistics and detached snapshot
  comparisons. Optional scoped fingerprints and analysis receipts describe
  their sampled inputs and retain explicit freshness limits.

### Changed and fixed

- Required engineering reads reject failed or malformed COM responses even
  outside strict mode, preserving contextual errors instead of inventing empty
  lists, zero values or successful checks.
- Analysis treats a scalar case name as one case, verifies requested run flags,
  and checks restoration. Result and table scopes restore temporary selection;
  related result reads can share output selection and fixed unit metadata.
- Material edits apply explicit fields and verify readback. Section assignment
  verification also checks auto-selection control, not only the current section.
- Native response layouts, editable-table outcomes, design summaries, object
  division/join outcomes and cached table metadata receive stricter validation.
- The package uses a `src` layout and ships `py.typed`. Optional visualization
  remains separate from the core `comtypes` dependency. Reusable Rhino display
  consumes extracted scenes; plugin UI and workflows belong in the host.

### Upgrade from 2.x

- Use Python 3.9 and install the stable release explicitly:
  `py -3.9 -m pip install "pysap2000==3.0.0"`.
- Catch required-read failures and inspect `COMError.details`. Empty data now
  requires a successful, validated response. Singular point-result queries
  require exactly one row; use plural queries for multiple cases or steps.
- Use `FrameMass` for all-material frame totals. `SteelUsage` includes native
  STEEL materials only. Uncalculated mass is `None`; section mass is kg/m and
  frame mass is kg. Keep display units fixed throughout a read operation.
- Point restraints require six booleans. Point force loads require six finite
  values through `forces=(Fx, Fy, Fz, Mx, My, Mz)`.
- Chinese 2010 response-spectrum input uses `characteristic_period` for native
  `Tg` in seconds, replacing the old `design_group` argument.
- Editable CSV table reads use native `group_name`. Area division uses native
  `mesh_type` and `point_on_edge_from_point`; unsupported `constrain_points`
  and `delete_original` arguments were removed. Area merge also removes
  `delete_original`. Unsupported concrete design group selection raises
  `NotImplementedError`.
- The former `agent` and `converters` extras are removed; `vis` and `all` remain.
  Public library imports remain `PySap2000.*`.
- Batches do not roll back. On exceptions inspect attached `creation_result`,
  `operation_result` or `batch_result`, then reconcile against the actual model
  before retrying. A receipt or unchanged scoped fingerprint does not certify
  global result freshness or engineering acceptance.

The README contains detailed API migration notes. `ENGINEERING_EVIDENCE.md`
records the verification scope, skipped tests and remaining limitations.
