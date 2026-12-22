"""
Path functions and the time history: no path function may overwrite a column.

The built-in path functions are history columns already (``dynamic_pressure_pa``,
``deceleration_g``, ``mach``), so the case file has no ``record`` key and a
built-in is never recorded. From Python, ``record`` stays; a path function whose
column (``<name>`` or ``<name>_integral``) equals a history column or another path
function's column is refused with a ``ValueError`` naming both.
"""

from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from pydantic import ValidationError

from flight_trajectory.atmosphere import ReferenceAtmosphere
from flight_trajectory.case import parse_case
from flight_trajectory.constants import STANDARD_GRAVITY
from flight_trajectory.eom import Planet
from flight_trajectory.examples import copy_example
from flight_trajectory.freestream import Conditions
from flight_trajectory.output import run_case
from flight_trajectory.pathfunctions import BUILTIN, PathFunction, PointState, builtin
from flight_trajectory.simulate import InitialState, Integrator, Trajectory, Vehicle

# a short glider: the base of the case-file tests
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

[integrator]
max_time = 200.0

[output]
sample_interval = 20.0
"""


# --------------------------------------------------
# helpers
# --------------------------------------------------
def one(t: float, state: PointState, conditions: Conditions) -> float:
    """f = 1: a path function whose value does not matter here."""
    value = 1.0
    return value


def make_trajectory(vehicle: Vehicle, path_functions: list[PathFunction]) -> Trajectory:
    """A spherical, non-rotating trajectory model with the given path functions (50 s at most)."""
    planet = Planet("spherical-nonrotating")
    atmosphere = ReferenceAtmosphere("ussa76")
    integrator = Integrator(max_time=50.0)
    trajectory = Trajectory(
        planet, atmosphere, vehicle, path_functions=path_functions, integrator=integrator
    )
    return trajectory


# --------------------------------------------------
# the case file
# --------------------------------------------------
@pytest.mark.parametrize("name", list(BUILTIN))
def test_case_record_key_refused(name: str) -> None:
    """record in [[path_functions]] is an error naming the key and the history column."""
    _func, _unit, column = BUILTIN[name]
    text = CASE + f'\n[[path_functions]]\nname = "{name}"\nrecord = false\n'
    with pytest.raises(ValidationError) as info:
        parse_case(text)
    errors = info.value.errors()
    assert len(errors) == 1
    assert errors[0]["loc"] == ("path_functions", 0)
    message = errors[0]["msg"]
    assert (
        f"record is not a [[path_functions]] key: the value of {name} is in the history as {column}"
        in message
    )


def test_case_builtins_leave_the_history_columns(tmp_path: Path) -> None:
    """All three built-ins in a case: no extra column, and mach and deceleration_g keep their own values."""

    # the case, with each built-in integrated or stopped on
    path_functions = (
        '\n[[path_functions]]\nname = "dynamic_pressure"\nintegrate = true\nintegral_scale = 1e8\n'
        '\n[[path_functions]]\nname = "deceleration_g"\nstop_above = 50.0\n'
        '\n[[path_functions]]\nname = "mach"\nintegrate = true\n'
    )
    case_path = tmp_path / "glider.toml"
    case_path.write_text(CASE + path_functions)
    out = run_case(case_path)
    history = out.result.history(out.result.fine_times())

    # columns: the fixed ones, then only the integrals
    assert [name for name in history if name in BUILTIN] == ["mach", "deceleration_g"]
    assert "dynamic_pressure" not in history
    assert list(history)[-2:] == ["dynamic_pressure_integral", "mach_integral"]

    # the fixed columns hold their own definitions
    np.testing.assert_array_equal(
        history["deceleration_g"], history["deceleration_m_s2"] / STANDARD_GRAVITY
    )
    np.testing.assert_array_equal(
        history["mach"], history["speed_m_s"] / history["sound_speed_m_s"]
    )


def test_case_mach_in_vacuum_stays_nan(tmp_path: Path) -> None:
    """The mach path function in vacuum (kepler-arc) leaves the history's Mach NaN; its integral is 0."""
    copy_example("kepler-arc", tmp_path)
    case_path = tmp_path / "trajectory.toml"
    text = case_path.read_text() + '\n[[path_functions]]\nname = "mach"\nintegrate = true\n'
    case_path.write_text(text)
    out = run_case(case_path)
    history = out.result.history(out.result.fine_times())
    assert np.all(np.isnan(history["mach"]))
    np.testing.assert_array_equal(history["mach_integral"], 0.0)


# --------------------------------------------------
# path functions registered from Python
# --------------------------------------------------
def test_python_recorded_path_function(ballistic_vehicle: Callable[..., Vehicle]) -> None:
    """A recorded path function from Python gets its column and unit, after the fixed columns."""
    pf = PathFunction("unity", one, unit="m", integrate=True)
    trajectory = make_trajectory(ballistic_vehicle(13000.0, 2.6), [pf])
    result = trajectory.run(InitialState(50e3, 5000.0, 0.0))
    history = result.history(result.fine_times())
    np.testing.assert_array_equal(history["unity"], 1.0)
    units = result.history_units()
    assert list(units)[-2:] == ["unity", "unity_integral"]
    assert units["unity"] == "m"
    assert units["unity_integral"] == "m s"


def test_builtin_not_recorded_by_default() -> None:
    """builtin() leaves record off: the value is a history column already."""
    for name in BUILTIN:
        assert builtin(name).record is False


@pytest.mark.parametrize("column", ["mach", "deceleration_g", "speed_m_s", "time_s"])
def test_python_column_named_like_history_column(
    ballistic_vehicle: Callable[..., Vehicle], column: str
) -> None:
    """A recorded path function named like a history column is refused, naming both."""
    pf = PathFunction(column, one)
    with pytest.raises(ValueError) as info:
        make_trajectory(ballistic_vehicle(), [pf])
    message = str(info.value)
    assert f"path function '{column}'" in message
    assert f"column '{column}'" in message
    assert "the time history" in message


def test_python_recorded_builtin_refused(ballistic_vehicle: Callable[..., Vehicle]) -> None:
    """builtin("mach", record=True) collides with the history's mach."""
    with pytest.raises(ValueError, match="path function 'mach' writes the column 'mach'"):
        make_trajectory(ballistic_vehicle(), [builtin("mach", record=True)])


def test_python_unrecorded_name_is_free(ballistic_vehicle: Callable[..., Vehicle]) -> None:
    """Not recorded, a path function may carry a column's name: it writes no column of that name."""
    pf = PathFunction("mach", one, record=False, integrate=True)
    trajectory = make_trajectory(ballistic_vehicle(), [pf])
    assert trajectory.integrated == [pf]


def test_python_integral_named_like_another_column(
    ballistic_vehicle: Callable[..., Vehicle],
) -> None:
    """The integral of one path function and the recorded column of another may not share a name."""
    integrated = PathFunction("load", one, record=False, integrate=True)
    recorded = PathFunction("load_integral", one)

    # either order: the later one is named, with the earlier one
    for first, second in ((integrated, recorded), (recorded, integrated)):
        with pytest.raises(ValueError) as info:
            make_trajectory(ballistic_vehicle(), [first, second])
        message = str(info.value)
        assert f"path function '{second.name}' writes the column 'load_integral'" in message
        assert f"a column of path function '{first.name}'" in message


def test_python_same_name_twice(ballistic_vehicle: Callable[..., Vehicle]) -> None:
    """Two path functions with one name are refused, naming it."""
    first = PathFunction("load", one)
    second = PathFunction("load", one, record=False, integrate=True)
    with pytest.raises(ValueError, match="'load' is registered twice"):
        make_trajectory(ballistic_vehicle(), [first, second])
