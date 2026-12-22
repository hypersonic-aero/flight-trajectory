"""
``flight-trajectory plot``: figures of one result file, or of several overlaid.

matplotlib is an optional dependency (``flight-trajectory[plot]``): it is
imported here only when the command runs, so the rest of the CLI works without it.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

from pathlib import Path
from typing import Annotated, Literal

import typer

from flight_trajectory.cli.cmd_extract import AT_HELP
from flight_trajectory.cli.errors import EXPECTED_ERRORS, fail, fail_on
from flight_trajectory.results import DEFAULT_RESULT

# the one line when matplotlib is missing
NO_MATPLOTLIB = "plot needs matplotlib: pip install flight-trajectory[plot]"


# --------------------------------------------------
# command
# --------------------------------------------------
def plot(
    result: Annotated[
        list[Path] | None,
        typer.Option(
            "--result",
            "-r",
            help=f"Result file (default: {DEFAULT_RESULT}). Repeatable: several are overlaid.",
        ),
    ] = None,
    at: Annotated[list[str] | None, typer.Option("--at", help="Mark a point. " + AT_HELP)] = None,
    only: Annotated[
        str | None,
        typer.Option(
            "--only",
            help="Comma-separated figures: hv, profile, history, loads, re1_mach, groundtrack.",
        ),
    ] = None,
    outdir: Annotated[
        Path | None,
        typer.Option(
            "--outdir",
            "-o",
            help="Folder of the figures (default: the first result file's folder).",
        ),
    ] = None,
    fmt: Annotated[
        Literal["png", "pdf"], typer.Option("--format", help="File format of the figures.")
    ] = "png",
) -> None:
    """Plot result files: H-V map, profile, history, loads, Re1-Mach and ground track (<stem>_<name>.png)."""

    # default empty lists for optional arguments
    results = result or [Path(DEFAULT_RESULT)]
    specs = at or []

    # check: the result files
    for path in results:
        if not path.is_file():
            fail(f"result file {path} not found")

    # the figures asked for
    names = None
    if only is not None:
        names = [name.strip() for name in only.split(",") if name.strip()]

    # import: matplotlib is optional
    try:
        from flight_trajectory import plotting
    except ImportError as error:
        if error.name is None or not error.name.startswith("matplotlib"):
            raise
        fail(NO_MATPLOTLIB)

    # plot
    try:
        written = plotting.plot_results(results, specs, names, outdir, fmt)
    except EXPECTED_ERRORS as error:
        fail_on(error)

    # report
    for path in written:
        typer.echo(f"Wrote {path}")
