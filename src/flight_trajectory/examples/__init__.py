"""
Example cases that ship with the package.

Each example is a folder ``examples/<name>/`` with every file the case needs;
its config is ``trajectory.toml`` (the name ``run`` reads by default), and the
first line of that file is a comment with the description. The folders are
the registry: a new example needs only a new folder.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

import shutil
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path

# config file of every example
CONFIG_NAME = "trajectory.toml"


# --------------------------------------------------
# public API
# --------------------------------------------------
def list_examples() -> dict[str, str]:
    """
    The examples and their descriptions.

    Returns:
        {name: description}, sorted by name; the description is the first line
        of the example's config without the leading "#".
    """

    # every folder with a config is an example (__pycache__ and __init__.py are not)
    entries = {entry.name: entry for entry in _root().iterdir()}
    catalog = {}
    for name in sorted(entries):
        folder = entries[name]
        config = folder / CONFIG_NAME
        if folder.is_dir() and config.is_file():
            first_line = config.read_text().splitlines()[0]
            catalog[name] = first_line.lstrip("#").strip()

    return catalog


def copy_example(name: str, target: str | Path, force: bool = False) -> list[Path]:
    """
    Copy an example's files into a folder.

    Nothing is written if any of the files exists already, unless force is set.

    Args:
        name: Example name (a key of ``list_examples()``).
        target: Folder to copy into (created if missing).
        force: Overwrite existing files.

    Returns:
        The files written.

    Raises:
        ValueError: Unknown example.
        FileExistsError: A file exists and force is not set; names every such file.
    """

    # check: known example
    catalog = list_examples()
    if name not in catalog:
        raise ValueError(f"unknown example '{name}'; available: {', '.join(catalog)}")

    # check: nothing is overwritten without force, before anything is written
    target = Path(target)
    sources = [entry for entry in (_root() / name).iterdir() if entry.is_file()]
    existing = [str(target / entry.name) for entry in sources if (target / entry.name).exists()]
    if existing and not force:
        raise FileExistsError(f"{', '.join(existing)} exists")

    # copy
    target.mkdir(parents=True, exist_ok=True)
    written = []
    for entry in sources:
        destination = target / entry.name
        with entry.open("rb") as source_stream, open(destination, "wb") as target_stream:
            shutil.copyfileobj(source_stream, target_stream)
        written.append(destination)

    return written


# --------------------------------------------------
# helpers
# --------------------------------------------------
def _root() -> Traversable:
    """Folder of the examples inside the installed package."""
    root = files(__name__)
    return root
