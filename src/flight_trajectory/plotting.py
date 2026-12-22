"""
Figures of result files (``flight-trajectory plot``).

The only module that imports matplotlib, an optional dependency
(``flight-trajectory[plot]``). Each figure is a function of the runs in
``FIGURES``; ``plot_results`` reads the result files, draws the figures asked
for and saves them as ``<stem>_<name>.png`` (or ``.pdf``).

Style: serif Computer Modern with mathtext (no LaTeX), full width 6.5 in or
half width 3.25 in, about 3 in per row of axes; one run in blue, several in
matplotlib's default color cycle, solid, linewidth 1.5; grid on; lines of
constant dynamic pressure thin and gray; points given with ``--at`` as filled
circles, labeled with symbol and unit ("$M = 10$", "$H = 30$ km") or the
event's name ("apogee", "peak $q$").
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
from matplotlib.axes import Axes
from matplotlib.figure import Figure

from flight_trajectory.atmosphere import AtmosphereModel
from flight_trajectory.case import build_atmosphere
from flight_trajectory.constants import STANDARD_GRAVITY
from flight_trajectory.output import find_points, parse_point, rerun
from flight_trajectory.results import read_result

# package logger (debug output; the CLI's --verbose switches it on)
logger = logging.getLogger(__name__)

# --------------------------------------------------
# style
# --------------------------------------------------
# rcParams of every figure, applied with plt.rc_context so that importing this
# module changes nothing for other matplotlib users. cmr10 has no minus sign:
# axes.formatter.use_mathtext makes the tick labels use the math one.
STYLE = {
    "font.family": "serif",
    "font.serif": ["cmr10"],
    "mathtext.fontset": "cm",
    "axes.formatter.use_mathtext": True,
    "font.size": 12,
}

# figure sizes [in]: full and half page width, height per row of axes
FULL_WIDTH = 6.5
HALF_WIDTH = 3.25
ROW_HEIGHT = 3.0
# the four stacked axes of "history" share t and have no x labels between them:
# 2.25 in each keeps the figure on one page (9 in)
STACKED_ROW_HEIGHT = 2.25

# data lines: solid, 1.5; the color is "C<k>" of the default cycle (C0 is blue for one run)
LINE_WIDTH = 1.5

# lines of constant dynamic pressure on the H-V map [kPa]: thin, gray, behind the data
Q_LEVELS_KPA = (0.1, 1.0, 10.0, 100.0, 1000.0)
Q_LINE_STYLE = {"color": "0.65", "linewidth": 0.6, "zorder": 0.5}
Q_LABEL_COLOR = "0.45"

# legend: white, slightly transparent, no outline
LEGEND_STYLE = {"fontsize": 10, "framealpha": 0.8, "edgecolor": "none", "facecolor": "white"}

# markers: points of --at (filled circles with a label), peaks of the loads
POINT_MARKER = {"marker": "o", "markersize": 5, "linestyle": "none", "zorder": 3}
PEAK_MARKER = {"marker": "v", "markersize": 6, "linestyle": "none", "zorder": 3}
ANNOTATION_FONT_SIZE = 8

# labels of --at points: quantity -> (symbol, unit of the label, divisor from the
# spec's SI value to that unit); the quantities are those of output.POINT_QUANTITIES
POINT_LABELS = {
    "mach": ("M", "", 1),
    "altitude": ("H", "km", 1000),
    "speed": ("V", "km/s", 1000),
    "time": ("t", "s", 1),
}
# labels of event points by event name; any other event shows its name with
# spaces for underscores
EVENT_LABELS = {
    "start": "start",
    "end": "end",
    "apogee": "apogee",
    "peak_dynamic_pressure": "peak $q$",
    "peak_deceleration": "peak deceleration",
}

# ground track: drawn only above this largest |crossrange| [m]; latitude and
# longitude instead of downrange and crossrange above this downrange [m]
GROUNDTRACK_MIN_CROSSRANGE = 1.0e3
GROUNDTRACK_LATLON_DOWNRANGE = 2000.0e3

# resolution of PNG files
DPI = 150


# --------------------------------------------------
# runs to plot
# --------------------------------------------------
@dataclass(slots=True)
class PlotRun:
    """
    One result file, ready to plot.

    Attributes:
        label: Legend label: [meta] name of the case, else the file's stem.
        color: Line color ("C<k>").
        history: Column name -> values (SI, angles in degrees).
        summary: The result's summary (peaks).
        atmosphere: The run's atmosphere model (lines of constant q).
        points: (spec, state) of the points to mark; state is column name -> value.
    """

    label: str
    color: str
    history: dict[str, np.ndarray]
    summary: dict
    atmosphere: AtmosphereModel
    points: list[tuple[str, dict[str, float]]]


def load_runs(paths: list[Path], specs: list[str]) -> list[PlotRun]:
    """
    Read result files; with specs, integrate each case again for the exact points.

    Args:
        paths: The result files.
        specs: Points to mark, as quantity=value (as for ``extract``).

    Returns:
        The runs, colored C0, C1, ... in the order of the files.

    Raises:
        OSError: A file cannot be read.
        ValueError: A file is not a result file, its case was changed, or a
            point is malformed or not reached.
    """
    runs = []
    for k, path in enumerate(paths):
        # read
        result_file = read_result(path)
        case = result_file.case()

        # points: their state from the dense output of the repeated integration
        points = []
        if specs:
            result = rerun(result_file)
            for point in find_points(result, specs):
                row = result.history([point.time])
                state = {name: float(values[0]) for name, values in row.items()}
                points.append((point.spec, state))

        # the run: label, color, history and the atmosphere of its case
        run = PlotRun(
            label=result_file.label(),
            color=f"C{k % 10}",
            history=result_file.history,
            summary=result_file.summary,
            atmosphere=build_atmosphere(case.planet.atmosphere),
            points=points,
        )
        runs.append(run)
    return runs


# --------------------------------------------------
# helpers shared by the figures
# --------------------------------------------------
def point_label(spec: str) -> str:
    """
    Label of an --at point: symbol, value and unit, or the event's name.

    The value is the spec's number in the label's unit, computed in decimal
    arithmetic so that it reads as given, without trailing zeros
    (altitude=30000 gives "$H = 30$ km", speed=3250 gives "$V = 3.25$ km/s").

    Args:
        spec: The point as quantity=value (as for ``extract``).

    Returns:
        The label (mathtext).

    Raises:
        ValueError: The spec is malformed (``output.parse_point``).
    """

    # validate, then take the value as written
    name, value = parse_point(spec)
    text = spec.split("=", 1)[1].strip()

    # events by name; quantities as symbol = number [unit]
    if name == "event":
        label = EVENT_LABELS.get(value, value.replace("_", " "))
    else:
        symbol, unit, divisor = POINT_LABELS[name]
        number = Decimal(text) / Decimal(divisor)
        number_text = format(number.normalize(), "f")
        if unit:
            label = f"${symbol} = {number_text}$ {unit}"
        else:
            label = f"${symbol} = {number_text}$"

    return label


def _plot_lines(
    ax: Axes, runs: list[PlotRun], x_column: str, y_column: str, x_scale: float, y_scale: float
) -> None:
    """One line per run: history column y over x, each multiplied by its scale (to plotting units)."""
    for run in runs:
        x = run.history[x_column] * x_scale
        y = run.history[y_column] * y_scale
        ax.plot(x, y, color=run.color, linestyle="-", linewidth=LINE_WIDTH, label=run.label)


def _mark_points(
    ax: Axes,
    runs: list[PlotRun],
    x_column: str,
    y_column: str,
    x_scale: float,
    y_scale: float,
    label: bool = True,
) -> None:
    """Filled circles at the points of each run, labeled with ``point_label``."""
    for run in runs:
        for spec, state in run.points:
            x = state[x_column] * x_scale
            y = state[y_column] * y_scale
            ax.plot([x], [y], color=run.color, **POINT_MARKER)
            if label:
                ax.annotate(
                    point_label(spec),
                    (x, y),
                    xytext=(4, 4),
                    textcoords="offset points",
                    fontsize=ANNOTATION_FONT_SIZE,
                    color=run.color,
                )


def _finish(axes: list[Axes], runs: list[PlotRun]) -> None:
    """Grid on every axes; a legend on the first one when runs are overlaid."""
    for ax in axes:
        ax.grid(True)
    if len(runs) > 1:
        axes[0].legend(**LEGEND_STYLE)


def _constant_q_lines(ax: Axes, atmosphere: AtmosphereModel) -> None:
    """
    Lines of constant dynamic pressure q = rho(H) V^2 / 2 on an H-V map, labeled in kPa.

    V(H) = sqrt(2 q / rho(H)) with a run's own atmosphere model, from the
    ground (or the model's bottom) to the top of the axes (or of the model).
    The axes limits must be set before: the lines do not change them.
    """

    # heights inside the axes and the atmosphere model
    speed_max_km = ax.get_xlim()[1]
    height_max = min(ax.get_ylim()[1] * 1e3, getattr(atmosphere, "top", np.inf))
    height_min = max(getattr(atmosphere, "bottom", 0.0), 0.0)
    heights = np.linspace(height_min, height_max, 1000)
    density = np.asarray(atmosphere(heights).density, dtype=float)

    # no lines where there is no air (vacuum)
    has_air = density > 0.0
    heights = heights[has_air]
    density = density[has_air]

    for q_kpa in Q_LEVELS_KPA:
        # V(H) for this q, the part inside the axes
        speed_km = np.sqrt(2.0 * q_kpa * 1e3 / density) / 1e3
        inside = speed_km <= speed_max_km
        if not np.any(inside):
            continue
        line_speed = speed_km[inside]
        line_height = heights[inside] / 1e3

        # where the line leaves through the right edge: end it on the edge,
        # interpolated between the last grid point inside and the first outside
        n_inside = int(np.count_nonzero(inside))
        if n_inside < speed_km.size:
            fraction = (speed_max_km - speed_km[n_inside - 1]) / (
                speed_km[n_inside] - speed_km[n_inside - 1]
            )
            edge_height = (
                heights[n_inside - 1] + fraction * (heights[n_inside] - heights[n_inside - 1])
            ) / 1e3
            line_speed = np.append(line_speed, speed_max_km)
            line_height = np.append(line_height, edge_height)
        ax.plot(line_speed, line_height, **Q_LINE_STYLE)

        # label just outside the axes where the line leaves them, so it never
        # covers the data: right of the right edge, or above the top edge
        end_speed = line_speed[-1]
        end_height = line_height[-1]
        if end_speed > 0.98 * speed_max_km:
            position = (speed_max_km, end_height)
            offset = (3, 0)
            h_align = "left"
            v_align = "center"
        else:
            position = (end_speed, ax.get_ylim()[1])
            offset = (0, 2)
            h_align = "center"
            v_align = "bottom"
        ax.annotate(
            f"{q_kpa:g} kPa",
            position,
            xytext=offset,
            textcoords="offset points",
            ha=h_align,
            va=v_align,
            fontsize=ANNOTATION_FONT_SIZE,
            color=Q_LABEL_COLOR,
            annotation_clip=False,
        )


# --------------------------------------------------
# figures
# --------------------------------------------------
def figure_hv(runs: list[PlotRun]) -> Figure:
    """
    H [km] over V [km/s], with lines of constant dynamic pressure of the first run's atmosphere (the first with air).

    Args:
        runs: The runs to draw.

    Returns:
        The figure.
    """
    fig, ax = plt.subplots(figsize=(FULL_WIDTH, ROW_HEIGHT))

    # the runs, then the axes limits fixed from them (from 0)
    _plot_lines(ax, runs, "speed_m_s", "altitude_m", 1e-3, 1e-3)
    ax.set_xlim(left=0.0)
    ax.set_ylim(bottom=0.0)
    ax.set_xlim(ax.get_xlim())
    ax.set_ylim(ax.get_ylim())

    # constant q behind the runs, with the atmosphere of the first run that has air
    atmosphere = None
    for run in runs:
        if float(np.asarray(run.atmosphere(np.array([0.0])).density)[0]) > 0.0:
            atmosphere = run.atmosphere
            break
    if atmosphere is not None:
        _constant_q_lines(ax, atmosphere)
    _mark_points(ax, runs, "speed_m_s", "altitude_m", 1e-3, 1e-3)

    ax.set_xlabel(r"$V$ [km/s]")
    ax.set_ylabel(r"$H$ [km]")
    _finish([ax], runs)
    return fig


def figure_profile(runs: list[PlotRun]) -> Figure:
    """
    H [km] over downrange [km].

    Args:
        runs: The runs to draw.

    Returns:
        The figure.
    """
    fig, ax = plt.subplots(figsize=(FULL_WIDTH, ROW_HEIGHT))
    _plot_lines(ax, runs, "downrange_m", "altitude_m", 1e-3, 1e-3)
    _mark_points(ax, runs, "downrange_m", "altitude_m", 1e-3, 1e-3)
    ax.set_xlabel("downrange [km]")
    ax.set_ylabel(r"$H$ [km]")
    _finish([ax], runs)
    return fig


def figure_history(runs: list[PlotRun]) -> Figure:
    """
    H, V, Gamma and Mach over t, four stacked axes sharing t.

    Args:
        runs: The runs to draw.

    Returns:
        The figure.
    """

    # (history column, factor to the plotting unit, axis label), top to bottom
    panels = (
        ("altitude_m", 1e-3, r"$H$ [km]"),
        ("speed_m_s", 1e-3, r"$V$ [km/s]"),
        ("flight_path_angle_deg", 1.0, r"$\Gamma$ [deg]"),
        ("mach", 1.0, r"$M$"),
    )
    fig, axes = plt.subplots(
        len(panels), 1, sharex=True, figsize=(FULL_WIDTH, STACKED_ROW_HEIGHT * len(panels))
    )

    # one panel per quantity; the points labeled in the top panel only
    for k, (column, scale, label) in enumerate(panels):
        ax = axes[k]
        _plot_lines(ax, runs, "time_s", column, 1.0, scale)
        _mark_points(ax, runs, "time_s", column, 1.0, scale, label=(k == 0))
        ax.set_ylabel(label)
    axes[-1].set_xlabel(r"$t$ [s]")

    _finish(list(axes), runs)
    return fig


def figure_loads(runs: list[PlotRun]) -> Figure:
    """
    Dynamic pressure [kPa] and deceleration [g] over t, peaks marked.

    Args:
        runs: The runs to draw.

    Returns:
        The figure.
    """

    # (history column, factor, axis label, peak label in the summary, factor of the
    # peak value, unit of its annotation); the deceleration peak is in m/s^2
    panels = (
        ("dynamic_pressure_pa", 1e-3, r"$q$ [kPa]", "peak_dynamic_pressure", 1e-3, "kPa"),
        (
            "deceleration_g",
            1.0,
            "deceleration [g]",
            "peak_deceleration",
            1.0 / STANDARD_GRAVITY,
            "g",
        ),
    )
    fig, axes = plt.subplots(
        len(panels), 1, sharex=True, figsize=(FULL_WIDTH, ROW_HEIGHT * len(panels))
    )

    for k, (column, scale, label, peak_name, peak_scale, unit) in enumerate(panels):
        ax = axes[k]
        _plot_lines(ax, runs, "time_s", column, 1.0, scale)
        _mark_points(ax, runs, "time_s", column, 1.0, scale, label=(k == 0))

        # peaks: a triangle and the value
        for run in runs:
            peak = run.summary["peaks"].get(peak_name)
            if peak is None:
                continue
            value = peak["value"] * peak_scale
            ax.plot([peak["time"]], [value], color=run.color, **PEAK_MARKER)
            ax.annotate(
                f"{value:.3g} {unit}",
                (peak["time"], value),
                xytext=(6, -2),
                textcoords="offset points",
                va="top",
                fontsize=ANNOTATION_FONT_SIZE,
                color=run.color,
            )
        ax.set_ylabel(label)
    axes[-1].set_xlabel(r"$t$ [s]")

    _finish(list(axes), runs)
    return fig


def figure_re1_mach(runs: list[PlotRun]) -> Figure | None:
    """
    Unit Reynolds number [1/m] (log) over Mach, half width.

    Args:
        runs: The runs to draw.

    Returns:
        The figure; None when no run has a Mach number (all in vacuum).
    """

    # check: is there a Mach number anywhere (NaN in vacuum)
    has_mach = any(np.any(np.isfinite(run.history["mach"])) for run in runs)
    if not has_mach:
        # debug output for devs
        logger.debug("no Re1-Mach figure: no run has a Mach number (vacuum)")
        fig = None
    else:
        fig, ax = plt.subplots(figsize=(HALF_WIDTH, ROW_HEIGHT))
        _plot_lines(ax, runs, "mach", "unit_reynolds_1_m", 1.0, 1.0)
        _mark_points(ax, runs, "mach", "unit_reynolds_1_m", 1.0, 1.0)
        ax.set_yscale("log")
        ax.set_xlabel(r"$M$")
        ax.set_ylabel(r"$\mathrm{Re}_1$ [1/m]")
        _finish([ax], runs)

    return fig


def figure_groundtrack(runs: list[PlotRun]) -> Figure | None:
    """
    Crossrange over downrange [km], or latitude over longitude [deg] beyond 2000 km downrange.

    Args:
        runs: The runs to draw.

    Returns:
        The figure; None when no run has 1 km of crossrange.
    """

    # largest |crossrange| and downrange of all runs (NaN-safe)
    crossrange = max(
        float(np.nanmax(np.abs(run.history["crossrange_m"]), initial=0.0)) for run in runs
    )
    downrange = max(float(np.nanmax(run.history["downrange_m"], initial=0.0)) for run in runs)

    # check: is there a ground track to show
    if crossrange <= GROUNDTRACK_MIN_CROSSRANGE:
        # debug output for devs
        logger.debug(
            "no ground track: largest |crossrange| %.1f m is below %g m",
            crossrange,
            GROUNDTRACK_MIN_CROSSRANGE,
        )
        fig = None
    else:
        fig, ax = plt.subplots(figsize=(FULL_WIDTH, ROW_HEIGHT))

        # long ranges on the globe: latitude over longitude; short ones: crossrange over downrange
        if downrange > GROUNDTRACK_LATLON_DOWNRANGE:
            columns, scale = ("longitude_deg", "latitude_deg"), 1.0
            ax.set_xlabel(r"$\theta$ [deg]")
            ax.set_ylabel(r"$\phi$ [deg]")
        else:
            columns, scale = ("downrange_m", "crossrange_m"), 1e-3
            ax.set_xlabel("downrange [km]")
            ax.set_ylabel("crossrange [km]")
        _plot_lines(ax, runs, columns[0], columns[1], scale, scale)
        _mark_points(ax, runs, columns[0], columns[1], scale, scale)
        _finish([ax], runs)

    return fig


# name -> figure function; the order is the order of --only's help and of the files
FIGURES: dict[str, Callable[[list[PlotRun]], Figure | None]] = {
    "hv": figure_hv,
    "profile": figure_profile,
    "history": figure_history,
    "loads": figure_loads,
    "re1_mach": figure_re1_mach,
    "groundtrack": figure_groundtrack,
}


# --------------------------------------------------
# public API
# --------------------------------------------------
def plot_results(
    paths: list[Path],
    specs: list[str] | None = None,
    names: list[str] | None = None,
    outdir: Path | None = None,
    fmt: str = "png",
) -> list[Path]:
    """
    Draw the figures of one or more result files (overlaid) and save them.

    Args:
        paths: The result files; the first one names the files (``<stem>_<name>.<fmt>``).
        specs: Points to mark on every figure, as quantity=value.
        names: Figures to draw (keys of ``FIGURES``); default: all.
        outdir: Folder of the figures (created); default: the first result file's folder.
        fmt: "png" (at 150 dpi) or "pdf".

    Returns:
        The files written (the ground track is left out without crossrange).

    Raises:
        OSError: A result file cannot be read or a figure not written.
        ValueError: An unknown figure name or format, or as ``load_runs``.
    """

    # default empty lists for optional arguments
    specs = specs or []
    selected = names or list(FIGURES)

    # validate inputs
    unknown = [name for name in selected if name not in FIGURES]
    if unknown:
        raise ValueError(f"unknown figure {', '.join(unknown)}: use {', '.join(FIGURES)}")
    if fmt not in ("png", "pdf"):
        raise ValueError(f"unknown format {fmt}: use png or pdf")

    # convert to Path objects; the folder of the figures
    paths = [Path(path) for path in paths]
    if outdir is None:
        target = paths[0].parent
    else:
        target = Path(outdir)
    target.mkdir(parents=True, exist_ok=True)

    # read the runs
    runs = load_runs(paths, specs)

    # draw and save, each figure in the style of the module
    written = []
    with plt.rc_context(STYLE):
        for name in selected:
            fig = FIGURES[name](runs)
            if fig is None:
                continue
            path = target / f"{paths[0].stem}_{name}.{fmt}"
            fig.savefig(path, dpi=DPI, bbox_inches="tight")
            plt.close(fig)
            written.append(path)

    # debug output for devs
    logger.debug("wrote %d figures to %s", len(written), target)

    return written
