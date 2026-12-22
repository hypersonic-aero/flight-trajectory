"""
``flight-trajectory run``: integrate a case and write its result file.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from flight_trajectory.case import DEFAULT_CONFIG
from flight_trajectory.cli.errors import EXPECTED_ERRORS, fail, fail_on
from flight_trajectory.output import run_case


# --------------------------------------------------
# command
# --------------------------------------------------
def run(
    config: Annotated[
        Path,
        typer.Option("--config", "-c", help=f"Case file (default: {DEFAULT_CONFIG})."),
    ] = Path(DEFAULT_CONFIG),
    outdir: Annotated[
        Path | None,
        typer.Option(
            "--outdir",
            "-o",
            help="Folder of <stem>.json and <stem>.dat (default: the case file's folder).",
        ),
    ] = None,
) -> None:
    """Integrate a case and write its result file <stem>.json (and <stem>.dat if asked for)."""

    # check: the config file
    if not config.is_file():
        fail(f"config file {config} not found")

    # run: the outputs go next to the case file unless -o names a folder (relative to the current folder)
    try:
        out = run_case(config, outdir)
    except EXPECTED_ERRORS as error:
        fail_on(error, config)

    # report
    summary = out.result.summary()
    typer.echo(f"Wrote {out.result_path}")
    if out.dat_path is not None:
        typer.echo(f"Wrote {out.dat_path}")
    typer.echo(f"  termination: {summary['termination']} at t = {summary['t_end']:.3f} s")
    for name, peak in summary["peaks"].items():
        typer.echo(f"  {name}: {peak['value']:.6g} at t = {peak['time']:.3f} s")
