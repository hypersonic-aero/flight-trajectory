"""
``flight-trajectory extract``: flow-state condition folders at points of a finished run.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from flight_trajectory.cli.errors import EXPECTED_ERRORS, fail, fail_on
from flight_trajectory.output import extract as extract_points
from flight_trajectory.results import DEFAULT_RESULT

# help of --at, shared with plot
AT_HELP = (
    "Point as quantity=value: time, altitude, speed, mach or event "
    "(start, end, apogee, peak_dynamic_pressure, peak_deceleration). Repeatable."
)


# --------------------------------------------------
# command
# --------------------------------------------------
def extract(
    at: Annotated[list[str], typer.Option("--at", help=AT_HELP)],
    result: Annotated[
        Path,
        typer.Option(
            "--result", "-r", help=f"Result file written by 'run' (default: {DEFAULT_RESULT})."
        ),
    ] = Path(DEFAULT_RESULT),
    outdir: Annotated[
        Path | None,
        typer.Option(
            "--outdir",
            "-o",
            help="Folder of the condition folders (default: the result file's folder).",
        ),
    ] = None,
    force: Annotated[
        bool, typer.Option("--force", help="Overwrite condition folders that exist.")
    ] = False,
) -> None:
    """Write a flow-state condition folder per point of a finished run (its case is integrated again)."""

    # check: the result file
    if not result.is_file():
        fail(f"result file {result} not found")

    # extract: a folder that exists is refused, writing nothing
    try:
        paths = extract_points(result, at, outdir, force)
    except FileExistsError as error:
        fail(f"{error}; use --force to overwrite")
    except EXPECTED_ERRORS as error:
        fail_on(error, result)

    # check: something was written (points in vacuum get no condition file)
    if not paths:
        fail("no condition file written: every point is in vacuum")

    # report
    for path in paths:
        typer.echo(f"Wrote {path}")
