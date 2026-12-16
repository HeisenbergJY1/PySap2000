# PySap2000 3.1.0 release procedure

This SDK release is paired with `sap2000-mcp-server==3.1.0`. Publish the SDK
first so the MCP repository can pin its exact wheel and SHA-256 in CI. The SDK
release is `pysap2000==3.1.0` and GitHub release `v3.1.0` in
`HeisenbergJY1/PySap2000`. `CHANGELOG.md` supplies the public release notes.

## Release inputs

- Freeze the reviewed source, tests, read-audit ledger and release documents
  in a release commit on `main`.
- Build from a clean checkout of that commit with Python 3.12. Build the source
  distribution first and the wheel from that source distribution.
- Keep the exact artifacts, SHA-256 list and verification report together.
  Record the full commit ID in the report. Changing release inputs requires
  rebuilding and rechecking the artifacts.
- Supported runtimes are Windows with Python 3.9–3.12. SAP2000 26.3.0 is the locally
  verified version; v24 and later are compatibility targets, not a tested matrix.

## Required local checks

1. Run `python tools/audit_reads.py --check`, the default offline pytest suite
   and `git diff --check` on the frozen source.
2. Build with `python -m build --outdir <artifact-directory>` and run
   `python -m twine check --strict <artifact-directory>/*`.
3. Check the wheel's source files against the frozen checkout, its version,
   `Requires-Python`, license and typing marker. Check that local reports,
   developer trees and bytecode were not packaged.
4. Install the wheel into fresh Python 3.9 and 3.12 environments; run `pip check` and
   `.github/scripts/check_installed_wheel.py --wheel <wheel-path>` from outside
   the source checkout. Run the offline suite against that installed wheel.
5. When SAP2000 is available, run `pytest tests_live --sap2000-live` with the installed wheel. These tests
   create and close their own SAP2000 instance and use temporary models.
   Never attach them to an existing user model. Record skips as skips.

Optional Rhino runtime tests require `--rhino-live`. They are not part of the
core SAP2000 verification claim. Benchmarks use synthetic workloads, not live
COM timing. Scoped fingerprints certify only their listed fields.

## Publication

Publish only the checked artifacts; do not rebuild during upload. Before making
the release public, push the release source and run the Windows offline workflow
on that exact commit. Local verification does not count as hosted CI.

Tag that commit `v3.1.0`, upload the wheel and source archive to PyPI, and
create the GitHub release with its prerelease flag disabled. Attach both Python
archives, the SHA-256 list and the verification report. Mark it as the latest
stable GitHub release. Credentials belong in the publishing tool's
credential store or environment, not in the repository.

After upload, verify the public artifact hashes, exact-version installation and
GitHub release flag. Record publication separately from local preparation.
The tag, source commit and uploaded archives must refer to the same release.
Then update the MCP repository's pinned SDK URL and digest, run its hosted CI,
and publish the matching MCP 3.1.0 package and `mcp-v3.1.0` GitHub release.
