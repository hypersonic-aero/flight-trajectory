"""
Tabulated trajectories: interpolation, measured versus atmosphere values, and input errors.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

import numpy as np
import pytest
from flow_state import solve

from flight_trajectory.atmosphere import ReferenceAtmosphere
from flight_trajectory.tabulated import read_tabulated

# a table with Mach number, two reconstructed rows without p and T, then measured rows
TABLE = """# test table
time_s,altitude_m,mach,pressure_pa,temperature_k
0.0,100.0,0.0,,
10.0,12000.0,3.0,,
20.0,16750.0,5.07,9851.9,201.0
21.5,18860.0,5.30,6878.1,201.4
"""


@pytest.fixture
def table_file(tmp_path):
    """The table above as a CSV file."""
    path = tmp_path / "table.csv"
    path.write_text(TABLE)
    return path


def test_rows_are_reproduced(table_file) -> None:
    """At a measured row the history returns its pressure, temperature and Mach number."""
    trajectory = read_tabulated(table_file, ReferenceAtmosphere("ussa76"))
    history = trajectory.history(np.array([21.5]))
    assert history["pressure_pa"][0] == pytest.approx(6878.1)
    assert history["temperature_k"][0] == pytest.approx(201.4)
    assert history["mach"][0] == pytest.approx(5.30)


def test_pressure_is_log_linear(table_file) -> None:
    """Between measured rows the pressure is interpolated in its logarithm."""
    trajectory = read_tabulated(table_file, ReferenceAtmosphere("ussa76"))
    history = trajectory.history(np.array([20.75]))
    expected = np.sqrt(9851.9 * 6878.1)
    assert history["pressure_pa"][0] == pytest.approx(expected, rel=1e-12)


def test_atmosphere_outside_measured_span(table_file) -> None:
    """Before the measured rows p, T, rho and mu equal flow-state's at the same altitude."""
    trajectory = read_tabulated(table_file, ReferenceAtmosphere("ussa76"))
    history = trajectory.history(np.array([10.0]))
    reference = solve(altitude=12000.0, mach=3.0)
    assert history["pressure_pa"][0] == pytest.approx(reference.pres, rel=1e-9)
    assert history["temperature_k"][0] == pytest.approx(reference.temp, rel=1e-9)
    assert history["speed_m_s"][0] == pytest.approx(reference.uvel, rel=1e-9)
    assert history["unit_reynolds_1_m"][0] == pytest.approx(reference.re1, rel=1e-9)


def test_speed_column(tmp_path) -> None:
    """A table with speed instead of Mach number gives M = V / a."""
    path = tmp_path / "speed.csv"
    path.write_text("time_s,altitude_m,speed_m_s\n0,30000,2000\n10,29000,1900\n")
    trajectory = read_tabulated(path, ReferenceAtmosphere("ussa76"))
    history = trajectory.history(np.array([5.0]))
    assert history["speed_m_s"][0] == pytest.approx(1950.0)
    assert history["mach"][0] == pytest.approx(1950.0 / history["sound_speed_m_s"][0])


@pytest.mark.parametrize(
    "text, message",
    [
        ("time_s,mach\n0,1\n1,2\n", "missing columns"),
        ("time_s,altitude_m\n0,1\n1,2\n", "exactly one of"),
        ("time_s,altitude_m,mach\n0,1,2\n0,1,2\n", "strictly increasing"),
        ("time_s,altitude_m,mach,pressure_pa,temperature_k\n0,1,2,5,\n1,1,2,,\n", "same rows"),
        ("time_s,altitude_m,mach\n0,1,x\n1,1,2\n", "not a number"),
    ],
)
def test_input_errors(tmp_path, text: str, message: str) -> None:
    """Missing columns, both or neither speed column, unsorted times, unpaired p/T, bad numbers."""
    path = tmp_path / "bad.csv"
    path.write_text(text)
    with pytest.raises(ValueError, match=message):
        read_tabulated(path, ReferenceAtmosphere("ussa76"))


def test_time_outside_table(table_file) -> None:
    """Times outside the table raise."""
    trajectory = read_tabulated(table_file, ReferenceAtmosphere("ussa76"))
    with pytest.raises(ValueError, match="inside the table"):
        trajectory.history(np.array([30.0]))
