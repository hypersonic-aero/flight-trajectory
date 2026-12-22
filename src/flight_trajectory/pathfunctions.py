"""
Path functions: quantities computed along the trajectory.

A path function is a callable ``f(t, state, conditions) -> float`` with the
time [s], a ``PointState`` with the named state, and the ``Conditions`` at that
point (free stream, aerodynamic coefficients and accelerations). Each one can be

- recorded in the time history (``record``),
- integrated along the trajectory (``integrate``): the integral of f dt is carried
  as an extra state of the ODE, so it is exact to the integrator tolerance,
- stopped on: a terminal event when f (``stop_above``/``stop_below``) or its
  integral (``integral_stop_above``/``integral_stop_below``) crosses a threshold.

Path functions are registered from Python. The TOML case file can reference
only the built-in ones in ``BUILTIN``: dynamic pressure, deceleration in g0,
and Mach number. Their values are columns of the time history already, so a
built-in path function is integrated or stopped on, never recorded. Heating
models (stagnation-point heating, from flow-theory) are meant to plug in here.

A recorded path function writes the column ``<name>``, an integrated one the
column ``<name>_integral``. Neither may equal a column of the time history or
another path function's column: ``Trajectory`` refuses such a set with a
``ValueError`` (a column must never be overwritten).
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from flight_trajectory.constants import STANDARD_GRAVITY
from flight_trajectory.freestream import Conditions


# --------------------------------------------------
# named state at one point
# --------------------------------------------------
@dataclass(frozen=True, slots=True)
class PointState:
    """
    State at one point, by name. Angles in rad, lengths in m, speed in m/s.

    On the flat Earth, radius, longitude, latitude and heading are NaN; on the
    spherical Earth, downrange is NaN (the time history computes it afterwards).
    """

    radius: float
    longitude: float
    latitude: float
    speed: float
    flight_path_angle: float
    heading: float
    altitude: float
    downrange: float


# signature of a path function: f(t, state, conditions) -> value
PathFunctionCallable = Callable[[float, PointState, Conditions], float]


# --------------------------------------------------
# path function
# --------------------------------------------------
@dataclass(slots=True)
class PathFunction:
    """
    A quantity f(t, state, conditions) evaluated along the trajectory.

    Attributes:
        name: Column name in the time history (the integral is ``<name>_integral``).
        func: The callable f(t, state, conditions) -> float.
        unit: Unit of f, for the documentation of the output.
        record: Write f to the time history.
        integrate: Carry the integral of f dt as an extra state.
        stop_above: Stop when f rises through this value.
        stop_below: Stop when f falls through this value.
        integral_stop_above: Stop when the integral rises through this value.
        integral_stop_below: Stop when the integral falls through this value.
        integral_scale: Magnitude of the integral, for the absolute tolerance.
    """

    name: str
    func: PathFunctionCallable
    unit: str = "-"
    record: bool = True
    integrate: bool = False
    stop_above: float | None = None
    stop_below: float | None = None
    integral_stop_above: float | None = None
    integral_stop_below: float | None = None
    integral_scale: float = 1.0

    def __post_init__(self) -> None:
        # an integral threshold needs the integral
        if self.integral_stop_above is not None or self.integral_stop_below is not None:
            self.integrate = True

    def describe(self) -> dict:
        """Settings for the provenance."""
        return {
            "name": self.name,
            "unit": self.unit,
            "record": self.record,
            "integrate": self.integrate,
            "stop_above": self.stop_above,
            "stop_below": self.stop_below,
            "integral_stop_above": self.integral_stop_above,
            "integral_stop_below": self.integral_stop_below,
        }


# --------------------------------------------------
# built-in path functions
# --------------------------------------------------
def dynamic_pressure(t: float, state: PointState, conditions: Conditions) -> float:
    """Dynamic pressure q = rho V^2 / 2 [Pa]."""
    value = conditions.dynamic_pressure
    return value


def deceleration_g(t: float, state: PointState, conditions: Conditions) -> float:
    """Deceleration by drag in units of g0, D/(m g0) [-] (g0 = 9.80665 m/s^2, noaa_1976)."""
    value = conditions.drag_acceleration / STANDARD_GRAVITY
    return value


def mach_number(t: float, state: PointState, conditions: Conditions) -> float:
    """Free-stream Mach number [-] (0 in vacuum, where it is undefined)."""

    # the Mach number is NaN in vacuum: report 0 there
    if math.isnan(conditions.mach):
        value = 0.0
    else:
        value = conditions.mach

    return value


# name -> (function, unit, the time history column that holds the same value);
# the case schema (case.PathFunctionConfig) lists the same names
BUILTIN = {
    "dynamic_pressure": (dynamic_pressure, "Pa", "dynamic_pressure_pa"),
    "deceleration_g": (deceleration_g, "-", "deceleration_g"),
    "mach": (mach_number, "-", "mach"),
}


def history_column(name: str) -> str:
    """
    The time history column that holds the value of a built-in path function.

    Args:
        name: Key of ``BUILTIN``.

    Returns:
        The column name (``dynamic_pressure_pa``, ``deceleration_g``, ``mach``).
    """
    _func, _unit, column = BUILTIN[name]
    return column


def path_function_columns(path_function: PathFunction) -> list[str]:
    """
    The time history columns a path function writes.

    Args:
        path_function: The path function.

    Returns:
        ``<name>`` if it is recorded, then ``<name>_integral`` if it is integrated.
    """

    # recorded value, then the integral, in the order of the history
    columns = []
    if path_function.record:
        columns.append(path_function.name)
    if path_function.integrate:
        columns.append(f"{path_function.name}_integral")

    return columns


def builtin(name: str, **settings: Any) -> PathFunction:
    """
    A built-in path function by name, with the settings of ``PathFunction``.

    Its value is a column of the time history already (``BUILTIN`` names it), so
    ``record`` is off unless the settings switch it on; a recorded ``mach`` or
    ``deceleration_g`` then collides with its history column and ``Trajectory``
    refuses it.

    Args:
        name: Key of ``BUILTIN``.
        **settings: Fields of ``PathFunction`` besides name, func and unit.

    Returns:
        The path function.

    Raises:
        ValueError: The name is not a built-in path function.
    """

    # check
    if name not in BUILTIN:
        raise ValueError(f"unknown built-in path function '{name}', use one of {list(BUILTIN)}")

    # look up and build; the value is in the history already, so not recorded by default
    func, unit, _column = BUILTIN[name]
    settings.setdefault("record", False)
    path_function = PathFunction(name=name, func=func, unit=unit, **settings)

    return path_function
