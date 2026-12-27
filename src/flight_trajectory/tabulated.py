"""
Tabulated trajectories: a flown or published path given as a table.

Not every trajectory is simulated: a flight test publishes its path (time,
altitude, Mach number or speed, and often the measured free-stream pressure
and temperature) as a table. A TabulatedTrajectory interpolates such a table
in time and returns the same history columns as a simulated ``Result``, so a
caller can use either. Between rows the altitude, Mach number (or speed) and
temperature are interpolated linearly and the pressure linearly in its
logarithm (pressure falls about exponentially with altitude). Where the table
gives no pressure and temperature (outside the span of the rows that have
them) they come from the atmosphere model at the interpolated altitude. The
gas and viscosity models are those of ``free_stream``.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from gas_models.constants import R_AIR

from flight_trajectory.atmosphere import AtmosphereModel
from flight_trajectory.freestream import GAS, TRANSPORT, free_stream

# --------------------------------------------------
# constants
# --------------------------------------------------

# table columns: the time and the altitude are required, then one of Mach
# number and speed; pressure and temperature are optional (blank cells allowed)
REQUIRED_COLUMNS = ("time_s", "altitude_m")
SPEED_COLUMNS = ("mach", "speed_m_s")
OPTIONAL_COLUMNS = ("pressure_pa", "temperature_k")

# units of the history columns of a tabulated trajectory
TABULATED_UNITS = {
    "time_s": "s",
    "altitude_m": "m",
    "speed_m_s": "m/s",
    "density_kg_m3": "kg/m^3",
    "pressure_pa": "Pa",
    "temperature_k": "K",
    "sound_speed_m_s": "m/s",
    "mach": "-",
    "viscosity_pa_s": "Pa s",
    "unit_reynolds_1_m": "1/m",
    "dynamic_pressure_pa": "Pa",
}


# --------------------------------------------------
# tabulated trajectory
# --------------------------------------------------
@dataclass(frozen=True, slots=True)
class TabulatedTrajectory:
    """
    A trajectory given as a table of time, altitude and Mach number or speed.

    Attributes:
        time: Times of the rows [s], strictly increasing.
        altitude: Geometric altitude [m].
        mach: Mach number, or None when the table gives the speed.
        speed: Speed [m/s], or None when the table gives the Mach number.
        pressure: Free-stream pressure [Pa] (NaN where not given).
        temperature: Free-stream temperature [K] (NaN where not given).
        atmosphere: Atmosphere model for the rows without pressure and temperature.
        source: Where the table comes from (file path or label).
    """

    time: np.ndarray
    altitude: np.ndarray
    mach: np.ndarray | None
    speed: np.ndarray | None
    pressure: np.ndarray
    temperature: np.ndarray
    atmosphere: AtmosphereModel
    source: str = ""

    def __post_init__(self) -> None:
        # validate the table
        if self.time.ndim != 1 or self.time.size < 2:
            raise ValueError("a tabulated trajectory needs at least two rows")
        if np.any(np.diff(self.time) <= 0.0):
            raise ValueError("time must be strictly increasing")
        if (self.mach is None) == (self.speed is None):
            raise ValueError("give exactly one of mach and speed")
        for name in ("altitude", "pressure", "temperature"):
            if getattr(self, name).shape != self.time.shape:
                raise ValueError(f"{name} must have one value per row")
        # check: measured pressure and temperature come in pairs
        if np.any(np.isnan(self.pressure) != np.isnan(self.temperature)):
            raise ValueError("pressure and temperature must be given in the same rows")

    @property
    def t_start(self) -> float:
        """First time of the table [s]."""
        return float(self.time[0])

    @property
    def t_end(self) -> float:
        """Last time of the table [s]."""
        return float(self.time[-1])

    def history(self, times: np.ndarray) -> dict[str, np.ndarray]:
        """
        Time history at the given times, with the column names of ``Result.history``.

        Args:
            times: Times inside [t_start, t_end] [s].

        Returns:
            Columns time_s, altitude_m, speed_m_s, density_kg_m3, pressure_pa,
            temperature_k, sound_speed_m_s, mach, viscosity_pa_s,
            unit_reynolds_1_m, dynamic_pressure_pa (units in TABULATED_UNITS).

        Raises:
            ValueError: If a time lies outside the table.
        """

        # validate the times
        t = np.atleast_1d(np.asarray(times, dtype=float))
        if np.any(t < self.time[0]) or np.any(t > self.time[-1]):
            raise ValueError(f"times must lie inside the table [{self.t_start}, {self.t_end}] s")

        # altitude, and the atmosphere there (used where the table has no p, T)
        altitude = np.interp(t, self.time, self.altitude)
        atm = free_stream(self.atmosphere, altitude, np.zeros_like(altitude))
        pressure = np.asarray(atm.pressure, dtype=float).copy()
        temperature = np.asarray(atm.temperature, dtype=float).copy()

        # measured pressure (log-linear) and temperature (linear) inside their span
        measured = ~np.isnan(self.pressure)
        if np.count_nonzero(measured) >= 2:
            t_measured = self.time[measured]
            inside = (t >= t_measured[0]) & (t <= t_measured[-1])
            log_pressure = np.interp(t[inside], t_measured, np.log(self.pressure[measured]))
            pressure[inside] = np.exp(log_pressure)
            temperature[inside] = np.interp(t[inside], t_measured, self.temperature[measured])

        # gas properties of the free-stream models (point by point, as free_stream)
        sound_speed = np.array([GAS.sound_speed(value) for value in temperature])
        viscosity = np.array([TRANSPORT.mu(value) for value in temperature])
        density = pressure / (R_AIR * temperature)

        # Mach number and speed: one is tabulated, the other follows
        if self.mach is not None:
            mach = np.interp(t, self.time, self.mach)
            speed = mach * sound_speed
        else:
            speed = np.interp(t, self.time, self.speed)
            mach = speed / sound_speed

        # derived columns
        unit_reynolds = density * speed / viscosity
        dynamic_pressure = 0.5 * density * speed**2

        columns = {
            "time_s": t,
            "altitude_m": altitude,
            "speed_m_s": speed,
            "density_kg_m3": density,
            "pressure_pa": pressure,
            "temperature_k": temperature,
            "sound_speed_m_s": sound_speed,
            "mach": mach,
            "viscosity_pa_s": viscosity,
            "unit_reynolds_1_m": unit_reynolds,
            "dynamic_pressure_pa": dynamic_pressure,
        }
        return columns


# --------------------------------------------------
# reading a table
# --------------------------------------------------
def read_tabulated(path: str | Path, atmosphere: AtmosphereModel) -> TabulatedTrajectory:
    """
    Read a tabulated trajectory from a CSV file.

    The file has a header row with the column names of REQUIRED_COLUMNS, one
    of SPEED_COLUMNS, and optionally OPTIONAL_COLUMNS; lines starting with
    ``#`` are comments (e.g. the source of the data). Blank cells of the
    optional columns mean "not given".

    Args:
        path: CSV file.
        atmosphere: Atmosphere model for the rows without pressure and temperature.

    Returns:
        The TabulatedTrajectory.

    Raises:
        ValueError: If a required column is missing or a value is not a number.
    """

    # read the rows, skipping comment lines
    path = Path(path)
    with path.open(newline="") as handle:
        lines = [line for line in handle if not line.lstrip().startswith("#")]
    rows = list(csv.DictReader(lines))
    if not rows:
        raise ValueError(f"{path}: no data rows")

    # check the columns
    header = set(rows[0].keys())
    missing = [name for name in REQUIRED_COLUMNS if name not in header]
    if missing:
        raise ValueError(f"{path}: missing columns {missing}")
    speed_columns = [name for name in SPEED_COLUMNS if name in header]
    if len(speed_columns) != 1:
        raise ValueError(f"{path}: give exactly one of the columns {SPEED_COLUMNS}")

    # convert each column to floats, blank cells to NaN
    def column(name: str) -> np.ndarray:
        """Float values of one column (NaN for blank cells or a missing column)."""
        values = np.full(len(rows), np.nan)
        if name in header:
            for i, row in enumerate(rows):
                text = (row[name] or "").strip()
                if text:
                    try:
                        values[i] = float(text)
                    except ValueError as error:
                        raise ValueError(f"{path}: {name} = {text!r} is not a number") from error
        return values

    # required columns must be complete
    time = column("time_s")
    altitude = column("altitude_m")
    speed_values = column(speed_columns[0])
    for name, values in (
        ("time_s", time),
        ("altitude_m", altitude),
        (speed_columns[0], speed_values),
    ):
        if np.any(np.isnan(values)):
            raise ValueError(f"{path}: column {name} has blank cells")

    # one of Mach number and speed
    if speed_columns[0] == "mach":
        mach = speed_values
        speed = None
    else:
        mach = None
        speed = speed_values

    trajectory = TabulatedTrajectory(
        time=time,
        altitude=altitude,
        mach=mach,
        speed=speed,
        pressure=column("pressure_pa"),
        temperature=column("temperature_k"),
        atmosphere=atmosphere,
        source=str(path),
    )
    return trajectory
