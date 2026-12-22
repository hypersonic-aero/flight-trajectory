"""
plot: every figure written, the overlay of two runs, the ground track left out
without crossrange, points marked, and the one-line error without matplotlib.
"""

import sys
from pathlib import Path

import matplotlib
import pytest
from typer.testing import CliRunner

from flight_trajectory import plotting
from flight_trajectory.case import case_template
from flight_trajectory.cli import app
from flight_trajectory.examples import copy_example
from flight_trajectory.output import RunOutput, run_case

# tests draw off-screen (switches pyplot's backend, also after pyplot is imported)
matplotlib.use("Agg")

runner = CliRunner()

# a glide on the non-rotating Earth without bank: no crossrange; no [meta] name
CASE = """
[vehicle]
mass = 1000.0
reference_area = 1.0
[vehicle.aero]
ballistic_coefficient = 13000.0
lift_to_drag = 2.6

[initial]
altitude = 50000.0
speed = 5000.0
flight_path_angle = 0.0
heading = 270.0
latitude = 34.0
longitude = -120.0

[planet]
model = "spherical-nonrotating"

[output]
sample_interval = 20.0
"""


@pytest.fixture(scope="module")
def glider(tmp_path_factory: pytest.TempPathFactory) -> RunOutput:
    """The init template: a banked glider over the rotating Earth (207 km crossrange)."""
    folder = tmp_path_factory.mktemp("template")
    path = folder / "trajectory.toml"
    path.write_text(case_template())
    return run_case(path)


@pytest.fixture(scope="module")
def straight(tmp_path_factory: pytest.TempPathFactory) -> RunOutput:
    """A glide without crossrange."""
    folder = tmp_path_factory.mktemp("straight")
    path = folder / "straight.toml"
    path.write_text(CASE)
    return run_case(path)


def test_every_figure(glider: RunOutput) -> None:
    """All six figures, named <stem>_<name>.png next to the result."""
    written = plotting.plot_results([glider.result_path])
    folder = glider.result_path.parent
    expected = [folder / f"trajectory_{name}.png" for name in plotting.FIGURES]
    assert written == expected
    for path in written:
        assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_groundtrack_left_out(straight: RunOutput, caplog: pytest.LogCaptureFixture) -> None:
    """Without 1 km of crossrange there is no ground track, and a debug message says why."""
    caplog.set_level("DEBUG", logger="flight_trajectory")
    written = plotting.plot_results([straight.result_path], names=["groundtrack", "hv"])
    assert [path.name for path in written] == ["straight_hv.png"]
    assert "no ground track" in caplog.text


def test_overlay(glider: RunOutput, straight: RunOutput, tmp_path: Path) -> None:
    """Two runs overlaid: one line each in C0 and C1, labeled by [meta] name, else the stem."""
    runs = plotting.load_runs([glider.result_path, straight.result_path], [])
    assert [run.label for run in runs] == ["example glider", "straight"]
    fig = plotting.figure_profile(runs)
    ax = fig.axes[0]
    lines = [line for line in ax.get_lines() if not line.get_label().startswith("_")]
    assert [line.get_label() for line in lines] == ["example glider", "straight"]
    assert [line.get_color() for line in lines] == ["C0", "C1"]
    assert [text.get_text() for text in ax.get_legend().get_texts()] == [
        "example glider",
        "straight",
    ]

    # the overlay's files are named after the first result; the ground track of the template is drawn
    written = plotting.plot_results(
        [glider.result_path, straight.result_path], outdir=tmp_path, fmt="pdf"
    )
    assert [path.name for path in written] == [
        f"trajectory_{name}.pdf" for name in plotting.FIGURES
    ]


def test_points_marked(glider: RunOutput) -> None:
    """--at marks each point with a filled circle labeled with symbol and value."""
    runs = plotting.load_runs([glider.result_path], ["mach=8"])
    assert [spec for spec, _ in runs[0].points] == ["mach=8"]
    fig = plotting.figure_hv(runs)
    ax = fig.axes[0]
    markers = [line for line in ax.get_lines() if line.get_marker() == "o"]
    assert len(markers) == 1
    assert markers[0].get_xdata()[0] == pytest.approx(runs[0].points[0][1]["speed_m_s"] / 1e3)
    assert "$M = 8$" in [text.get_text() for text in ax.texts]
    assert "mach=8" not in [text.get_text() for text in ax.texts]
    # the constant-q lines are labeled in kPa
    assert "10 kPa" in [text.get_text() for text in ax.texts]


@pytest.mark.parametrize(
    ("spec", "label"),
    [
        ("mach=10", "$M = 10$"),
        ("mach=10.0", "$M = 10$"),
        ("mach=8.5", "$M = 8.5$"),
        ("altitude=30000", "$H = 30$ km"),
        ("altitude=30500.0", "$H = 30.5$ km"),
        ("altitude=3e4", "$H = 30$ km"),
        ("speed=3000", "$V = 3$ km/s"),
        ("speed=3250", "$V = 3.25$ km/s"),
        ("time=500", "$t = 500$ s"),
        ("time=12.50", "$t = 12.5$ s"),
        ("event=apogee", "apogee"),
        ("event=start", "start"),
        ("event=end", "end"),
        ("event=peak_dynamic_pressure", "peak $q$"),
        ("event=peak_deceleration", "peak deceleration"),
        ("event=deceleration_g_above_10", "deceleration g above 10"),
    ],
)
def test_point_label(spec: str, label: str) -> None:
    """Point labels: symbol, the number as given in the label's unit, no trailing zeros; events by name."""
    assert plotting.point_label(spec) == label


def test_point_labels_on_every_figure(glider: RunOutput) -> None:
    """The labels on the stacked figures (top axes) and the H-V map, for a quantity and an event."""
    specs = ["altitude=30000", "event=peak_dynamic_pressure"]
    runs = plotting.load_runs([glider.result_path], specs)
    for figure in (plotting.figure_hv, plotting.figure_history, plotting.figure_loads):
        fig = figure(runs)
        texts = [text.get_text() for text in fig.axes[0].texts]
        assert "$H = 30$ km" in texts
        assert "peak $q$" in texts
        assert not any("=" in text and "$" not in text for text in texts)
        matplotlib.pyplot.close(fig)


def test_cli_plot(glider: RunOutput, tmp_path: Path) -> None:
    """plot -r ... --only ... -o DIR writes the figures asked for; an unknown name is one error line."""
    result = runner.invoke(
        app,
        [
            "plot",
            "-r",
            str(glider.result_path),
            "--only",
            "hv,loads",
            "--at",
            "mach=10",
            "-o",
            str(tmp_path),
        ],
    )
    assert result.exit_code == 0, result.output
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "trajectory_hv.png",
        "trajectory_loads.png",
    ]

    result = runner.invoke(app, ["plot", "-r", str(glider.result_path), "--only", "nope"])
    assert result.exit_code == 1
    assert result.output.startswith("error: unknown figure nope")


def test_cli_plot_default_result(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """plot without -r reads trajectory.json; a missing one is one error line."""
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["plot"])
    assert result.exit_code == 1
    assert result.output == "error: result file trajectory.json not found\n"


def test_cli_plot_without_matplotlib(glider: RunOutput, monkeypatch: pytest.MonkeyPatch) -> None:
    """Without matplotlib, plot ends with one error line and exit code 1."""
    # hide matplotlib and the plotting module, so the command imports them again
    monkeypatch.setitem(sys.modules, "matplotlib", None)
    monkeypatch.setitem(sys.modules, "matplotlib.pyplot", None)
    monkeypatch.delitem(sys.modules, "flight_trajectory.plotting")
    monkeypatch.delattr("flight_trajectory.plotting")
    result = runner.invoke(app, ["plot", "-r", str(glider.result_path)])
    assert result.exit_code == 1
    assert result.output == "error: plot needs matplotlib: pip install flight-trajectory[plot]\n"


def test_vacuum_run(tmp_path: Path, straight: RunOutput) -> None:
    """A run in vacuum has no Re1-Mach figure; overlaid first, the q lines come from the run with air."""
    copy_example("kepler-arc", tmp_path)
    vacuum = run_case(tmp_path / "trajectory.toml")
    written = plotting.plot_results([vacuum.result_path], names=["re1_mach", "hv"])
    assert [path.name for path in written] == ["trajectory_hv.png"]

    # overlay: the kepler arc first, the glide in US76 second
    runs = plotting.load_runs([vacuum.result_path, straight.result_path], [])
    fig = plotting.figure_hv(runs)
    assert "10 kPa" in [text.get_text() for text in fig.axes[0].texts]
