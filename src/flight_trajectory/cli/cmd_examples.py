"""
``flight-trajectory examples``: list the example cases, or copy one into the current folder.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from flight_trajectory.cli.errors import EXPECTED_ERRORS, fail, fail_on
from flight_trajectory.examples import copy_example, list_examples


# --------------------------------------------------
# command
# --------------------------------------------------
def examples(
    name: Annotated[
        str | None,
        typer.Argument(help="Example to copy into the current folder; without it, list them."),
    ] = None,
    force: Annotated[bool, typer.Option("--force", help="Overwrite files that exist.")] = False,
) -> None:
    """List the examples, or copy one into the current folder (then: flight-trajectory run)."""

    # list: name and description
    catalog = list_examples()
    if name is None:
        width = max(len(key) for key in catalog)
        for key, description in catalog.items():
            typer.echo(f"{key:<{width}}  {description}")
        return

    # copy: refuses, writing nothing, if a file exists (unless --force)
    try:
        written = copy_example(name, Path("."), force)
    except FileExistsError as error:
        fail(f"{error}; use --force to overwrite")
    except EXPECTED_ERRORS as error:
        fail_on(error)

    # report
    for path in written:
        typer.echo(f"Wrote {path.name}")
