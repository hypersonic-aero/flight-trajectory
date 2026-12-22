"""
The git entry of the provenance: git's commit only for flight-trajectory's own
work tree, the version string everywhere else (an installed wheel, also inside
another git repository, and without git).
"""

import shutil
import subprocess
from pathlib import Path

import pytest

import flight_trajectory
from flight_trajectory.output import git_state

# the package folder this test runs against
PACKAGE_DIR = Path(flight_trajectory.__file__).resolve().parent

# a development version with a commit, as setuptools-scm writes it
DEV_VERSION = "0.2.1.dev3+g1a2b3c4"

# skip the tests that build repositories when git is not installed
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git not installed")


# --------------------------------------------------
# helpers
# --------------------------------------------------
@pytest.fixture(autouse=True)
def isolated_git(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep git inside tmp_path: no repository above it, no GIT_DIR from outside."""
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.resolve().parent))
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE"):
        monkeypatch.delenv(name, raising=False)


def git(folder: Path, *args: str) -> str:
    """Run git in a folder, with a fixed identity and no signing, and return its output."""
    command = [
        "git",
        "-C",
        str(folder),
        "-c",
        "user.name=test",
        "-c",
        "user.email=test@example.invalid",
        "-c",
        "commit.gpgsign=false",
        "-c",
        "init.defaultBranch=main",
        *args,
    ]
    completed = subprocess.run(command, capture_output=True, text=True, check=True)
    output = completed.stdout.strip()
    return output


def make_repository(root: Path, project_name: str) -> None:
    """A git repository at root with a pyproject.toml and one commit of everything in it."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "pyproject.toml").write_text(f'[project]\nname = "{project_name}"\n')
    git(root, "init", "-q")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "first")


def copy_package(target: Path) -> Path:
    """A copy of the package folder at target/flight_trajectory, without caches."""
    destination = target / "flight_trajectory"
    shutil.copytree(PACKAGE_DIR, destination, ignore=shutil.ignore_patterns("__pycache__"))
    return destination


def own_work_tree(tmp_path: Path) -> Path:
    """A committed flight-trajectory work tree; returns its package folder."""
    root = tmp_path / "flight-trajectory"
    package = copy_package(root / "src")
    make_repository(root, "flight-trajectory")
    return package


def site_packages(venv: Path) -> Path:
    """The site-packages folder of a virtual environment's layout (not a real venv)."""
    folder = venv / "lib" / "python3.11" / "site-packages"
    folder.mkdir(parents=True)
    return folder


# --------------------------------------------------
# flight-trajectory's own work tree: from git
# --------------------------------------------------
@needs_git
def test_own_work_tree_clean(tmp_path: Path) -> None:
    """A clean work tree: HEAD's commit, not dirty, from git."""
    package = own_work_tree(tmp_path)
    head = git(package, "rev-parse", "HEAD")

    state = git_state(package, DEV_VERSION)
    assert state == {"commit": head, "dirty": False, "from": "git"}


@needs_git
def test_own_work_tree_dirty(tmp_path: Path) -> None:
    """An edited or an untracked file makes the work tree dirty."""
    package = own_work_tree(tmp_path)
    head = git(package, "rev-parse", "HEAD")

    # edit a tracked file
    module = package / "constants.py"
    original = module.read_text()
    module.write_text(original + "\n# edited\n")
    state = git_state(package, DEV_VERSION)
    assert state == {"commit": head, "dirty": True, "from": "git"}

    # restore it and add an untracked file instead
    module.write_text(original)
    assert git_state(package, DEV_VERSION)["dirty"] is False
    (package.parent.parent / "notes.txt").write_text("scratch\n")
    assert git_state(package, DEV_VERSION)["dirty"] is True


@needs_git
def test_own_work_tree_through_a_symlink(tmp_path: Path) -> None:
    """A package folder reached through a symlink is still the work tree's own."""
    package = own_work_tree(tmp_path)
    link = tmp_path / "link"
    link.symlink_to(package.parent.parent)

    state = git_state(link / "src" / "flight_trajectory", DEV_VERSION)
    assert state["from"] == "git"


@needs_git
def test_own_work_tree_without_commit(tmp_path: Path) -> None:
    """A fresh repository without a commit has no HEAD: from the version string."""
    root = tmp_path / "flight-trajectory"
    package = copy_package(root / "src")
    (root / "pyproject.toml").write_text('[project]\nname = "flight-trajectory"\n')
    git(root, "init", "-q")

    state = git_state(package, DEV_VERSION)
    assert state == {"commit": "1a2b3c4", "dirty": False, "from": "version"}


# --------------------------------------------------
# installed inside another git repository: from the version string
# --------------------------------------------------
@needs_git
def test_installed_in_a_foreign_repository(tmp_path: Path) -> None:
    """A user's project with a .venv: its commit never enters the provenance."""
    root = tmp_path / "my-project"
    package = copy_package(site_packages(root / ".venv"))
    make_repository(root, "my-project")
    foreign_head = git(root, "rev-parse", "HEAD")

    # the project is dirty as well; neither its commit nor its state counts
    (root / "analysis.py").write_text("print('work in progress')\n")
    state = git_state(package, DEV_VERSION)
    assert state == {"commit": "1a2b3c4", "dirty": False, "from": "version"}
    assert state["commit"] != foreign_head


@needs_git
def test_installed_in_a_clone_of_flight_trajectory(tmp_path: Path) -> None:
    """A non-editable install in a venv inside a flight-trajectory clone: the venv's copy is not src/."""
    package = own_work_tree(tmp_path)
    root = package.parent.parent
    installed = copy_package(site_packages(root / ".venv"))

    state = git_state(installed, "0.2.0")
    assert state == {"commit": None, "dirty": False, "from": "version"}


@needs_git
def test_src_layout_of_another_project(tmp_path: Path) -> None:
    """src/flight_trajectory in a repository whose project is not flight-trajectory: not ours."""
    root = tmp_path / "vendored"
    package = copy_package(root / "src")
    make_repository(root, "something-else")

    state = git_state(package, DEV_VERSION)
    assert state["from"] == "version"


# --------------------------------------------------
# an installed wheel outside any repository, and no git
# --------------------------------------------------
def test_wheel_outside_any_repository(tmp_path: Path) -> None:
    """A release wheel carries no commit; a development wheel carries its version's."""
    package = copy_package(site_packages(tmp_path / "venv"))

    release = git_state(package, "0.2.0")
    assert release == {"commit": None, "dirty": False, "from": "version"}
    development = git_state(package, "0.2.1.dev3+g1a2b3c4.d20261220")
    assert development == {"commit": "1a2b3c4", "dirty": True, "from": "version"}


@needs_git
def test_git_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Without git on PATH even the own work tree falls back to the version string."""
    package = own_work_tree(tmp_path)
    empty = tmp_path / "empty-bin"
    empty.mkdir()
    monkeypatch.setenv("PATH", str(empty))

    state = git_state(package, DEV_VERSION)
    assert state == {"commit": "1a2b3c4", "dirty": False, "from": "version"}


# --------------------------------------------------
# the version string
# --------------------------------------------------
@pytest.mark.parametrize(
    ("version_string", "commit", "dirty"),
    [
        ("0.2.0", None, False),
        ("0.2.0+d20261220", None, True),
        ("0.2.1.dev3+g1a2b3c4", "1a2b3c4", False),
        ("0.2.1.dev3+g1a2b3c4.d20261220", "1a2b3c4", True),
        ("0+unknown", None, False),
    ],
)
def test_version_string(
    tmp_path: Path, version_string: str, commit: str | None, dirty: bool
) -> None:
    """Commit from +g<hash>, dirty from .d<date>; a release has neither."""
    state = git_state(tmp_path, version_string)
    assert state == {"commit": commit, "dirty": dirty, "from": "version"}
