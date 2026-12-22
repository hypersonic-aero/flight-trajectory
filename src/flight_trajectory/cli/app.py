"""
The Typer app: global options and command registration.

Commands: ``init`` (write a documented case file), ``run`` (integrate it),
``examples`` (list or copy an example case), ``extract`` (condition folders
at points of a finished run) and ``plot`` (figures of result files).
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

from typing import Annotated

import typer

from flight_trajectory.cli.callbacks import verbose_callback, version_callback
from flight_trajectory.cli.cmd_examples import examples
from flight_trajectory.cli.cmd_extract import extract
from flight_trajectory.cli.cmd_init import init
from flight_trajectory.cli.cmd_plot import plot
from flight_trajectory.cli.cmd_run import run

# --------------------------------------------------
# app
# --------------------------------------------------
app = typer.Typer(
    help="Trajectory utilities for atmospheric and flight mechanics workflows: "
    "3-DOF point-mass trajectories over a spherical, rotating Earth.",
    no_args_is_help=True,
)


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            "-V",
            callback=version_callback,
            is_eager=True,
            help="Print the version and exit.",
        ),
    ] = False,
    verbose: Annotated[
        bool,
        typer.Option("--verbose", "-v", callback=verbose_callback, help="Debug output on stderr."),
    ] = False,
) -> None:
    """3-DOF point-mass trajectories: init a case, run it, extract flow-state conditions, plot it."""


# --------------------------------------------------
# commands, in the order of the help
# --------------------------------------------------
app.command()(init)
app.command()(run)
app.command()(examples)
app.command()(extract)
app.command()(plot)
