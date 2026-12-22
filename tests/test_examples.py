"""
The example cases: each one is listed, copies, runs through the CLI, and
matches its reference with the tolerances of its verification case.

- allen-eggers: verification case 1 (lecture notes Part I, Allen-Eggers solution).
- equilibrium-glide: verification case 2 (lecture notes Part I, equilibrium glide).
- kepler-arc: verification case 3 (closed-form vacuum arc, TODO(ref)).
"""

from pathlib import Path

import numpy as np
import pytest
from typer.testing import CliRunner

from flight_trajectory.analytic import (
    allen_eggers_peak,
    allen_eggers_velocity,
    equilibrium_glide_altitude,
    glide_range,
    kepler_arc,
)
from flight_trajectory.case import read_case
from flight_trajectory.cli import app
from flight_trajectory.examples import list_examples
from flight_trajectory.output import RunOutput, run_case

runner = CliRunner()
# the examples with a reference test below; every example folder is run by test_example_runs
NAMES = ["allen-eggers", "equilibrium-glide", "kepler-arc"]


def copy_and_run(name: str, folder: Path, monkeypatch: pytest.MonkeyPatch) -> RunOutput:
    """Copy an example into folder with the CLI (it copies into the current folder), and run it with the library."""
    folder.mkdir()
    monkeypatch.chdir(folder)
    result = runner.invoke(app, ["examples", name], catch_exceptions=False)
    assert result.exit_code == 0, result.output
    run_output = run_case(folder / "trajectory.toml")
    return run_output


def test_examples_listed() -> None:
    """examples lists the three cases with the description line of their config."""
    result = runner.invoke(app, ["examples"])
    assert result.exit_code == 0
    assert list(list_examples()) == NAMES
    for name, description in list_examples().items():
        assert f"{name}  " in result.output
        assert description in result.output
        assert "verification case" in description


@pytest.mark.parametrize("name", list(list_examples()))
def test_example_runs(name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """examples <name> copies the case, refuses a second copy, and run reads it by default."""
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["examples", name])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "trajectory.toml").exists()

    # a second copy is refused, unless --force
    result = runner.invoke(app, ["examples", name])
    assert result.exit_code == 1
    assert result.output.startswith("error: ")
    result = runner.invoke(app, ["examples", name, "--force"])
    assert result.exit_code == 0

    # run reads trajectory.toml and writes trajectory.json next to it, nothing else
    result = runner.invoke(app, ["run"])
    assert result.exit_code == 0, result.output
    assert sorted(path.name for path in tmp_path.iterdir()) == [
        "trajectory.json",
        "trajectory.toml",
    ]


def test_unknown_example(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """An unknown name is one error line, and nothing is written."""
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["examples", "nope"])
    assert result.exit_code == 1
    assert result.output.startswith("error: unknown example 'nope'")
    assert not any(tmp_path.iterdir())


def test_example_allen_eggers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """V(H) and the peak deceleration against the Allen-Eggers solution (case 1 tolerances)."""
    out = copy_and_run("allen-eggers", tmp_path / "case", monkeypatch)
    case = read_case(tmp_path / "case" / "trajectory.toml")
    result = out.result

    # parameters of the case
    v_e = case.initial.speed
    gam = np.radians(case.initial.flight_path_angle)
    b = case.vehicle.aero.ballistic_coefficient
    rho_sl = case.planet.atmosphere.density_sea_level
    h_s = case.planet.atmosphere.scale_height

    # V(H) along the path
    hist = result.history(np.linspace(result.t_start, result.t_end, 400))
    v_ref = allen_eggers_velocity(hist["altitude_m"], v_e, gam, b, rho_sl, h_s)
    assert np.max(np.abs(hist["speed_m_s"] / v_ref - 1.0)) < 1e-7

    # peak deceleration
    ref = allen_eggers_peak(v_e, gam, b, rho_sl, h_s)
    peak = result.peaks["peak_deceleration"]
    assert abs(peak["value"] / ref.deceleration - 1.0) < 1e-7
    assert abs(result.quantity("speed", peak["time"]) / ref.speed - 1.0) < 1e-6
    assert abs(result.quantity("altitude", peak["time"]) - ref.altitude) < 1.0


def test_example_equilibrium_glide(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Altitude and range of the glide between 5 and 2 km/s (case 2 tolerances)."""
    out = copy_and_run("equilibrium-glide", tmp_path / "case", monkeypatch)
    result = out.result
    model = result.model
    planet, aero = model.planet, model.vehicle.aero
    mu, radius = planet.gravitational_parameter, planet.radius

    def h_eq(v: float) -> float:
        """Equilibrium-glide altitude at speed v."""
        return equilibrium_glide_altitude(
            v,
            model.atmosphere,
            model.vehicle.mass,
            aero.lift_coefficient,
            aero.reference_area,
            mu,
            radius,
        )

    # the start is on the equilibrium glide
    assert abs(result.initial.altitude - h_eq(result.initial.speed)) < 1e-6

    # window
    (t_i,) = result.crossings("speed", 5000.0)
    (t_f,) = result.crossings("speed", 2000.0)
    hist = result.history(np.linspace(t_i, t_f, 200))

    # altitude-velocity relation
    deviation = hist["altitude_m"] - np.array([h_eq(v) for v in hist["speed_m_s"]])
    assert np.max(np.abs(deviation)) < 200.0

    # range against notes eq glide_range
    lift_to_drag = aero.lift_coefficient / aero.drag_coefficient
    circular = np.sqrt(mu / radius)
    x_sim = hist["downrange_m"][-1] - hist["downrange_m"][0]
    x_notes = glide_range(lift_to_drag, radius, circular, 5000.0, 2000.0)
    assert abs(x_sim / x_notes - 1.0) < 0.05


def test_example_kepler_arc(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Range angle, apogee and times against the closed-form arc (case 3 tolerances)."""
    out = copy_and_run("kepler-arc", tmp_path / "case", monkeypatch)
    result = out.result
    planet = result.model.planet
    ref = kepler_arc(
        planet.radius,
        result.initial.speed,
        result.initial.flight_path_angle,
        planet.gravitational_parameter,
    )

    # integrated arc
    assert result.termination == "ground_impact"
    end = result.history([result.t_end])
    (t_apogee,) = result.events["apogee"]

    # compare
    assert abs(end["downrange_m"][0] / planet.radius - ref.range_angle) < 1e-9
    assert abs(end["crossrange_m"][0]) < 1e-3
    assert abs(result.quantity("altitude", t_apogee) - (ref.apogee_radius - planet.radius)) < 1e-3
    assert abs(result.t_end - ref.time_of_flight) < 1e-6
    assert abs(t_apogee - ref.time_to_apogee) < 1e-6
