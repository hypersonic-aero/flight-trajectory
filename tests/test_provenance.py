"""
The source hash in the provenance: which files it covers, what changes it, and
that it enters the provenance hash.
"""

import shutil
import tomllib
from pathlib import Path

import pytest

import flight_trajectory
from flight_trajectory import output
from flight_trajectory.examples import copy_example
from flight_trajectory.output import SOURCE_PATTERNS, run_case, source_sha256

# the package folder this test runs against, and the repository root above src/
PACKAGE_DIR = Path(flight_trajectory.__file__).resolve().parent
PYPROJECT = PACKAGE_DIR.parent.parent / "pyproject.toml"


# --------------------------------------------------
# helpers
# --------------------------------------------------
def copy_package(target: Path) -> Path:
    """A copy of the package's source files as a wheel holds them, without caches."""
    destination = target / "flight_trajectory"
    shutil.copytree(PACKAGE_DIR, destination, ignore=shutil.ignore_patterns("__pycache__"))
    return destination


# --------------------------------------------------
# the hash
# --------------------------------------------------
def test_patterns_follow_pyproject() -> None:
    """SOURCE_PATTERNS are every .py file and the package-data patterns of pyproject.toml."""
    if not PYPROJECT.is_file():
        pytest.skip("not run from a source tree")
    with open(PYPROJECT, "rb") as stream:
        package_data = tomllib.load(stream)["tool"]["setuptools"]["package-data"][
            "flight_trajectory"
        ]
    assert SOURCE_PATTERNS[0] == "**/*.py"
    assert list(SOURCE_PATTERNS[1:]) == package_data


def test_hash_ignores_caches_and_other_files(tmp_path: Path) -> None:
    """A copy hashes the same, also with byte code, editor and system files around."""
    copy = copy_package(tmp_path)
    reference = source_sha256(PACKAGE_DIR)
    assert source_sha256(copy) == reference

    # files a work tree may hold but a wheel does not
    (copy / "__pycache__").mkdir(exist_ok=True)
    (copy / "__pycache__" / "case.cpython-311.pyc").write_bytes(b"\x00\x01")
    (copy / ".DS_Store").write_bytes(b"\x00")
    (copy / "notes.txt").write_text("scratch\n")
    (copy / "templates" / "trajectory.toml~").write_text("backup\n")
    assert source_sha256(copy) == reference


def test_hash_changes_with_the_source(tmp_path: Path) -> None:
    """An edited byte, a renamed file and a new example file each change the hash."""
    copy = copy_package(tmp_path)
    reference = source_sha256(copy)

    # edit one byte of a module, then restore it
    module = copy / "constants.py"
    text = module.read_bytes()
    module.write_bytes(text + b" ")
    assert source_sha256(copy) != reference
    module.write_bytes(text)
    assert source_sha256(copy) == reference

    # rename a module: same bytes, other path
    module.rename(copy / "constants_renamed.py")
    assert source_sha256(copy) != reference
    (copy / "constants_renamed.py").rename(module)

    # package data counts too
    (copy / "examples" / "kepler-arc" / "table.csv").write_text("1,2\n")
    assert source_sha256(copy) != reference


def test_hash_covers_template_and_examples(tmp_path: Path) -> None:
    """The template and the example cases are part of the hash."""
    copy = copy_package(tmp_path)
    reference = source_sha256(copy)
    for relative in ("templates/trajectory.toml", "examples/kepler-arc/trajectory.toml"):
        path = copy / relative
        text = path.read_text()
        path.write_text(text + "\n")
        assert source_sha256(copy) != reference
        path.write_text(text)
    assert source_sha256(copy) == reference


# --------------------------------------------------
# the provenance
# --------------------------------------------------
def test_provenance_carries_the_source_hash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The provenance has source_sha256 of the running package, and it enters provenance_hash."""
    copy_example("kepler-arc", tmp_path)
    case_path = tmp_path / "trajectory.toml"
    first = run_case(case_path).provenance
    assert first["source_sha256"] == source_sha256()
    assert len(first["source_sha256"]) == 64

    # git state and version stay as they are
    assert set(first["git"]) == {"commit", "dirty", "from"}
    assert first["version"] == flight_trajectory.__version__

    # another source hash, all else equal: another provenance hash
    monkeypatch.setattr(output, "source_sha256", lambda: "0" * 64)
    second = run_case(case_path).provenance
    assert second["source_sha256"] == "0" * 64
    assert second["provenance_hash"] != first["provenance_hash"]
    for key in first:
        if key not in ("source_sha256", "provenance_hash", "run"):
            assert second[key] == first[key], key
