"""
``flight-trajectory init``: write the documented case file with every key.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from flight_trajectory.case import DEFAULT_CONFIG, case_template
from flight_trajectory.cli.errors import EXPECTED_ERRORS, fail, fail_on


# --------------------------------------------------
# command
# --------------------------------------------------
def init(
    output: Annotated[
        Path,
        typer.Option("--output", "-o", help=f"Case file to write (default: {DEFAULT_CONFIG})."),
    ] = Path(DEFAULT_CONFIG),
    force: Annotated[
        bool, typer.Option("--force", help="Overwrite the file if it exists.")
    ] = False,
) -> None:
    """Write a case file with every key, documented; it runs as it is (a generic glider)."""

    # check: never overwrite without --force
    if output.exists() and not force:
        fail(f"{output} exists; use --force to overwrite")

    # write
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(case_template())
    except EXPECTED_ERRORS as error:
        fail_on(error)

    # report
    typer.echo(f"Wrote {output}")
