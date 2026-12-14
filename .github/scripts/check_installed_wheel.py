"""Run with the clean wheel environment, outside the source checkout."""
from argparse import ArgumentParser
import importlib
from importlib.metadata import distribution
from pathlib import Path
import sys
from zipfile import ZipFile

parser = ArgumentParser(description=__doc__)
parser.add_argument("--wheel", required=True, type=Path)
args = parser.parse_args()
with ZipFile(args.wheel) as archive:
    # pip adds bytecode to the installed RECORD. Inspect the archive itself
    # when checking whether build artifacts were accidentally distributed.
    archive_paths = archive.namelist()
for path in archive_paths:
    assert "__pycache__" not in Path(path).parts and Path(path).suffix not in {".pyc", ".pyo"}, path
    assert not any(part in {"tests", "tests_live", "tests_pure", "tests_unit", "examples", "langchain_agent", "web_agent"} for part in Path(path).parts), path

package = importlib.import_module("PySap2000")
assert Path(package.__file__).resolve().is_relative_to(Path(sys.prefix).resolve())
dist = distribution("pysap2000")
modules = sorted({str(path).replace("/", ".").removesuffix(".__init__.py") for path in dist.files if str(path).startswith("PySap2000/") and str(path).endswith("/__init__.py")})
for name in modules:
    importlib.import_module(name)
package_root = Path(package.__file__).resolve().parent
assert (package_root / "py.typed").is_file()
assert not (package_root / "visualization" / "web").exists()
print(f"Installed wheel {dist.version}: {len(modules)} packages imported from {sys.prefix}")
