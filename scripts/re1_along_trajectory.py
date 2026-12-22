"""
Unit Reynolds number along a flight trajectory: CIRA86 against USSA76.

Reads a digitized trajectory, computes the unit Reynolds number
Re1 = rho V / mu along it with flight-trajectory's free stream (US76 and CIRA86
of atmosphere-models, air with Sutherland's viscosity of gas-models), for CIRA86
at the equator, 40N and 40S in January and July, and writes
docs/models/figures/re1_<case>.png: Re1 (top row) and the difference of CIRA86
to USSA76 in percent (bottom row), up to 86 km.

The trajectory is a Tecplot point file: a TITLE and a VARIABLES line, then a
ZONE of rows t [s], altitude [km], Mach number, velocity [km/s]. Only the first
zone is read (a file may hold confidence bands as further zones). The digitized
trajectories are not part of this repository.

Usage:
    python scripts/re1_along_trajectory.py hifire1 <path>/trajectory_digitized_hifire_1_no_confidence_band.dat
    python scripts/re1_along_trajectory.py stort <path>/trajectory_digitized_stort_no_confidence_band.dat
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

from flight_trajectory.atmosphere import ReferenceAtmosphere
from flight_trajectory.freestream import free_stream
from flight_trajectory.plotting import FULL_WIDTH, LEGEND_STYLE, LINE_WIDTH, ROW_HEIGHT, STYLE

# --------------------------------------------------
# cases
# --------------------------------------------------


@dataclass(frozen=True, slots=True)
class Case:
    """
    Plot settings of one trajectory.

    Attributes:
        title: Name of the flight experiment.
        re1_limits: Range of the Re1 axis [1/m].
        difference_limits: Range of the difference axis [%].
    """

    title: str
    re1_limits: tuple[float, float]
    difference_limits: tuple[float, float]


# the trajectories: HIFiRE-1 (Kimmel 2007) and STORT (Gulhan 2023)
CASES = {
    "hifire1": Case("HIFiRE-1", (1.0e2, 1.0e8), (-30.0, 30.0)),
    "stort": Case("STORT", (1.0e5, 1.0e8), (-10.0, 25.0)),
}

# latitudes [deg] of the three columns, their titles, and their names in the printout
LATITUDES = [0.0, 40.0, -40.0]
TITLES = ["Equator", r"$40^\circ$N", r"$40^\circ$S"]
NAMES = ["equator", "40N", "40S"]

# months compared: January and July
MONTHS = {1: "January", 7: "July"}

# highest altitude compared [m]: the range of the USSA76 layer model
ALTITUDE_TOP = 86000.0

# figures go to docs/models/figures (scripts/ is one level below the repo root)
FIGURES_DIR = Path(__file__).resolve().parent.parent / "docs" / "models" / "figures"


# --------------------------------------------------
# helpers
# --------------------------------------------------
def read_trajectory(path: Path) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """
    Time, altitude and velocity of the first zone of a Tecplot point file.

    Args:
        path: The digitized trajectory (t [s], altitude [km], Mach, velocity [km/s]).

    Returns:
        (time [s], altitude [m], velocity [m/s]) as arrays.

    Raises:
        ValueError: If the file has no ZONE with data rows.
    """

    # rows of the first zone; the lines before it (TITLE, VARIABLES) are headers
    rows = []
    zones_seen = 0
    for line in path.read_text().splitlines():
        stripped = line.strip()
        if stripped.upper().startswith("ZONE"):
            zones_seen += 1
            if zones_seen > 1:
                break
        elif zones_seen == 1 and stripped:
            rows.append([float(value) for value in stripped.split()])

    # check
    if not rows:
        raise ValueError(f"no data rows in the first ZONE of {path}")

    # columns in SI units
    data = np.array(rows)
    time = data[:, 0]
    altitude = data[:, 1] * 1000.0
    velocity = data[:, 3] * 1000.0

    return time, altitude, velocity


def unit_reynolds(
    atmosphere: ReferenceAtmosphere, altitude: np.ndarray, velocity: np.ndarray
) -> np.ndarray:
    """
    Unit Reynolds number along the trajectory, NaN above ALTITUDE_TOP.

    Args:
        atmosphere: US76 or CIRA86.
        altitude: Geometric altitude [m].
        velocity: Speed relative to the atmosphere [m/s].

    Returns:
        Re1 = rho V / mu [1/m] at each point.
    """

    # the points up to the top of the comparison, one free-stream call for all
    re1 = np.full(altitude.shape, np.nan)
    inside = altitude <= ALTITUDE_TOP
    conditions = free_stream(atmosphere, altitude[inside], velocity[inside])
    re1[inside] = conditions.unit_reynolds

    return re1


# --------------------------------------------------
# main
# --------------------------------------------------
def main() -> None:
    """Plot Re1 along one trajectory for USSA76 and CIRA86, print the largest differences."""

    # arguments: the case and the trajectory file
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("case", choices=sorted(CASES), help="trajectory: hifire1 or stort")
    parser.add_argument("trajectory", type=Path, help="digitized trajectory (Tecplot point file)")
    args = parser.parse_args()
    case = CASES[args.case]

    # trajectory and the USSA76 reference
    time, altitude, velocity = read_trajectory(args.trajectory)
    re1_ussa = unit_reynolds(ReferenceAtmosphere("ussa76"), altitude, velocity)
    print(f"{case.title}: Re1 (USSA76) {np.nanmin(re1_ussa):.3g} to {np.nanmax(re1_ussa):.3g} 1/m")

    with plt.rc_context(STYLE):
        # two rows of axes (Re1, difference to USSA76), one column per latitude
        fig, axes = plt.subplots(
            2, 3, figsize=(FULL_WIDTH, 2.0 * ROW_HEIGHT), sharex=True, sharey="row"
        )

        for column, latitude in enumerate(LATITUDES):
            ax_re1 = axes[0, column]
            ax_diff = axes[1, column]

            # CIRA86 in each month: data series in the default color cycle
            for month, month_name in MONTHS.items():
                atmosphere = ReferenceAtmosphere("cira86", latitude=latitude, month=month)
                re1_cira = unit_reynolds(atmosphere, altitude, velocity)
                difference_percent = 100.0 * (re1_cira - re1_ussa) / re1_ussa
                ax_re1.plot(time, re1_cira, linewidth=LINE_WIDTH, label=f"CIRA86 {month_name}")
                ax_diff.plot(time, difference_percent, linewidth=LINE_WIDTH, label=month_name)
                print(
                    f"  {NAMES[column]:>7s} {month_name:<8s}: CIRA86 - USSA76 from "
                    f"{np.nanmin(difference_percent):+.1f} to {np.nanmax(difference_percent):+.1f} %"
                )

            # USSA76 as the reference curve
            ax_re1.plot(time, re1_ussa, "r--", linewidth=1.2, label="USSA76")

            # Re1 axes, logarithmic
            ax_re1.set_title(TITLES[column])
            ax_re1.set_yscale("log")
            ax_re1.set_ylim(*case.re1_limits)
            ax_re1.grid(True)

            # difference axes: CIRA86 against USSA76
            ax_diff.set_xlabel(r"$t$ [s]")
            ax_diff.set_ylim(*case.difference_limits)
            ax_diff.grid(True)

        # labels on the first column
        axes[0, 0].set_ylabel(r"$\mathrm{Re}_1$ [1/m]")
        axes[1, 0].set_ylabel(r"$\Delta\mathrm{Re}_1/\mathrm{Re}_{1,\mathrm{USSA76}}$ [%]")

        # one legend above the axes, for both rows (January and July have the
        # same colors in the difference row), so that it covers no data
        fig.tight_layout()
        handles, labels = axes[0, 0].get_legend_handles_labels()
        fig.legend(
            handles, labels, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=3, **LEGEND_STYLE
        )

        # save
        FIGURES_DIR.mkdir(parents=True, exist_ok=True)
        output = FIGURES_DIR / f"re1_{args.case}.png"
        fig.savefig(output, dpi=150, bbox_inches="tight")
        plt.close(fig)
    print(f"saved: {output}")


if __name__ == "__main__":
    main()
