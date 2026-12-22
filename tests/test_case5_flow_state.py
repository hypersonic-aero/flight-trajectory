"""
Verification case 5: free-stream conditions and the flow-state interface.

1. The free-stream conditions along a trajectory (US76, 0 to 300 km) equal
   flow-state's ``solve(altitude=H, uvel=V)`` at the same points to
   round-off (relative 1e-13): pressure, temperature, speed of sound, Mach
   number, viscosity. The density is compared below 80 km only: above 80 km
   ``solve()`` returns rho = p/(R T) with the sea-level molecular weight,
   while US76 (and the drag in flight-trajectory) uses the report's density;
   they differ by 3e-4 at 85 km and 60 percent at 300 km (reported to
   flow-state). The unit Reynolds number follows the density.
2. An extracted condition file runs through ``flow-state run`` as it is (in its
   folder, without arguments) and reproduces the trajectory's Mach number, p
   and T (relative 1e-14, the round trip of a decimal float); its [meta] table
   arrives in the flow-state provenance.
"""

import json
import subprocess
from pathlib import Path

import flow_state
import numpy as np
import pytest

from flight_trajectory.output import RunOutput, extract, run_case

CASE = """
[meta]
name = "case5 sounding rocket"

[vehicle]
mass = 100.0
reference_area = 0.1
nose_radius = 0.0025
[vehicle.aero]
ballistic_coefficient = 2000.0

[initial]
altitude = 30000.0
speed = 2200.0
flight_path_angle = 85.0
heading = 0.0
latitude = -31.0
longitude = 136.5

[planet]
model = "spherical-rotating"
[planet.atmosphere]
model = "ussa76"

[output]
sample_interval = 10.0
"""

# the points extracted from the run
POINTS = ["mach=5", "event=apogee", "event=peak_dynamic_pressure", "altitude=30000"]


@pytest.fixture(scope="module")
def run(tmp_path_factory: pytest.TempPathFactory) -> RunOutput:
    """A sounding-rocket-like arc through 0-250 km, run from TOML."""
    base = tmp_path_factory.mktemp("case5")
    path = base / "case.toml"
    path.write_text(CASE)
    return run_case(path, base / "run")


@pytest.fixture(scope="module")
def condition_files(run: RunOutput) -> list[Path]:
    """The condition files of POINTS, written next to the result file."""
    return extract(run.result_path, POINTS)


def test_free_stream_matches_flow_state(run: RunOutput) -> None:
    """Conditions along the trajectory against flow_state.solve(altitude, uvel)."""
    result = run.result
    hist = result.history(np.linspace(result.t_start, result.t_end, 60))
    assert hist["altitude_m"].max() > 200e3
    for i in range(hist["time_s"].size):
        h, v = hist["altitude_m"][i], hist["speed_m_s"][i]
        ref = flow_state.solve(altitude=h, uvel=v)
        for ours, theirs in (
            ("pressure_pa", ref.pres),
            ("temperature_k", ref.temp),
            ("sound_speed_m_s", ref.a),
            ("mach", ref.mach),
            ("viscosity_pa_s", ref.mu),
        ):
            assert hist[ours][i] == pytest.approx(theirs, rel=1e-13, abs=0.0)
        if h < 80e3:
            assert hist["density_kg_m3"][i] == pytest.approx(ref.dens, rel=1e-13, abs=0.0)
            assert hist["unit_reynolds_1_m"][i] == pytest.approx(ref.re1, rel=1e-13, abs=0.0)


def test_condition_files_through_flow_state(
    run: RunOutput, condition_files: list[Path], flow_state_exe: str
) -> None:
    """Each extracted condition file runs through `flow-state run` in its folder and reproduces M, p, T."""
    # 7 points: Mach 5 and 30 km are each crossed more than once; apogee is inside US76
    assert len(condition_files) == 7
    history_times = json.loads(run.result_path.read_text())["history"]["time_s"]
    for path in condition_files:
        # flow-state reads flow_config.toml of the current folder by default
        proc = subprocess.run(
            [flow_state_exe, "run", "-q"], cwd=path.parent, capture_output=True, text=True
        )
        assert proc.returncode == 0, proc.stderr
        state = json.loads((path.parent / "flow_conditions.json").read_text())
        meta = state["provenance"]["meta"]

        # the trajectory at the point's time
        t = meta["time"]
        row = run.result.history([t])
        assert state["mach"][0] == pytest.approx(row["mach"][0], rel=1e-14)
        assert state["pres"][0] == pytest.approx(row["pressure_pa"][0], rel=1e-14)
        assert state["temp"][0] == pytest.approx(row["temperature_k"][0], rel=1e-14)

        # meta arrives in the provenance; its row is the nearest row of the result's history
        assert meta["provenance_hash"] == run.provenance["provenance_hash"]
        assert meta["atmosphere_model"] == "ussa76"
        assert meta["nose_radius"] == 0.0025
        assert meta["history_file"] == run.result_path.name
        assert history_times[meta["history_row"]] == meta["history_row_time"]
        assert abs(meta["history_row_time"] - t) <= 5.0 + 1e-9
        assert "altitude" not in state["provenance"]["inputs"]
