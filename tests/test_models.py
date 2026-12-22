"""Unit tests: case validation, aero models, bank schedule, atmospheres, events."""

from collections.abc import Callable

import numpy as np
import pytest
from pydantic import ValidationError

from flight_trajectory.aero import AeroModel, ConstantAero, TableAero
from flight_trajectory.atmosphere import ExponentialAtmosphere, ReferenceAtmosphere, Vacuum
from flight_trajectory.case import build_trajectory, parse_case
from flight_trajectory.control import BankSchedule
from flight_trajectory.eom import Planet
from flight_trajectory.pathfunctions import builtin
from flight_trajectory.simulate import Events, InitialState, Integrator, Trajectory, Vehicle

BASE = """
[vehicle]
mass = 1000.0
reference_area = 2.0
[vehicle.aero]
{aero}

[initial]
altitude = 40000.0
speed = 3000.0
flight_path_angle = -5.0
"""


def test_case_constant_from_ballistic() -> None:
    """B and L/D give C_D = m/(B A) and C_L = (L/D) C_D."""
    case = parse_case(BASE.format(aero="ballistic_coefficient = 500.0\nlift_to_drag = 2.0"))
    model, _ = build_trajectory(case)
    cl, cd = model.vehicle.aero(5.0, 0.0)
    assert cd == pytest.approx(1000.0 / (500.0 * 2.0))
    assert cl == pytest.approx(2.0 * cd)


def test_case_rejects_mixed_aero() -> None:
    """Coefficients and ballistic coefficient together are an error."""
    with pytest.raises(ValidationError):
        parse_case(BASE.format(aero="ballistic_coefficient = 500.0\ndrag_coefficient = 1.0"))


def test_case_rejects_unknown_key() -> None:
    """Unknown keys are errors."""
    with pytest.raises(ValidationError):
        parse_case(BASE.format(aero="drag_coefficient = 1.0\nlift_coeficient = 0.2"))


def test_case_table_shape() -> None:
    """Table coefficients must have shape (len(mach), len(alpha))."""
    aero = 'model = "table"\nmach = [2.0, 10.0]\nalpha = [0.0, 10.0]\n'
    good = (
        aero
        + "lift_coefficient = [[0.0, 0.4], [0.0, 0.3]]\ndrag_coefficient = [[0.1, 0.2], [0.08, 0.15]]"
    )
    parse_case(BASE.format(aero=good))
    bad = aero + "lift_coefficient = [[0.0, 0.4]]\ndrag_coefficient = [[0.1, 0.2], [0.08, 0.15]]"
    with pytest.raises(ValidationError):
        parse_case(BASE.format(aero=bad))


def test_table_aero_bilinear_and_clamped() -> None:
    """Bilinear interpolation inside the table, edge values outside."""
    aero = TableAero(
        [2.0, 10.0],
        np.radians([0.0, 10.0]),
        [[0.0, 0.4], [0.0, 0.2]],
        [[0.1, 0.3], [0.1, 0.2]],
        1.0,
    )
    assert isinstance(aero, AeroModel)
    cl, cd = aero(6.0, np.radians(5.0))
    assert cl == pytest.approx(0.25 * (0.0 + 0.4 + 0.0 + 0.2))
    assert cd == pytest.approx(0.25 * (0.1 + 0.3 + 0.1 + 0.2))
    assert aero(20.0, np.radians(10.0)) == pytest.approx((0.2, 0.2))
    assert aero(1.0, np.radians(-5.0)) == pytest.approx((0.0, 0.1))


def test_constant_aero_is_protocol() -> None:
    """ConstantAero satisfies the protocol."""
    assert isinstance(ConstantAero(0.1, 0.5, 1.0), AeroModel)


def test_bank_schedule() -> None:
    """Constant, time and Mach schedules; held at the end values."""
    assert BankSchedule.constant(0.3)(10.0, 5.0) == 0.3
    sched = BankSchedule([0.0, 1.0], "time", [0.0, 100.0])
    assert sched(50.0, 3.0) == pytest.approx(0.5)
    assert sched(500.0, 3.0) == pytest.approx(1.0)
    mach = BankSchedule([0.2, 0.6], "mach", [5.0, 15.0])
    assert mach(0.0, 10.0) == pytest.approx(0.4)


def test_bank_turns_right() -> None:
    """Positive bank turns the heading clockwise (to the right) on a non-rotating Earth."""
    model = Trajectory(
        Planet("spherical-nonrotating"),
        ReferenceAtmosphere("ussa76"),
        Vehicle(1000.0, ConstantAero(0.5, 0.2, 1.0)),
        control=BankSchedule.constant(np.radians(30.0)),
        integrator=Integrator(max_time=60.0),
    )
    result = model.run(InitialState(40e3, 3000.0, 0.0, heading=0.0))
    end = result.history([result.t_end])
    assert end["heading_deg"][0] > 1.0
    assert end["crossrange_m"][0] > 0.0


def test_atmospheres() -> None:
    """Exponential, vacuum and US76 above its top."""
    exp = ExponentialAtmosphere(1.225, 7200.0)
    assert exp(7200.0).density[0] == pytest.approx(1.225 / np.e)
    assert Vacuum()(1e5).density[0] == 0.0
    with pytest.raises(ValueError):
        ReferenceAtmosphere("ussa76")(1.2e6)
    assert ReferenceAtmosphere("ussa76", above_top="vacuum")(1.2e6).density[0] == 0.0
    cira = ReferenceAtmosphere("cira86", latitude=40.0, month=7)
    assert cira(20e3).density[0] > 0.0


def test_path_function_stop_and_events(ballistic_vehicle: Callable[..., Vehicle]) -> None:
    """A dynamic-pressure threshold and a Mach floor terminate the run."""
    model = Trajectory(
        Planet("spherical-nonrotating"),
        ReferenceAtmosphere("ussa76"),
        ballistic_vehicle(1000.0),
        path_functions=[builtin("dynamic_pressure", stop_above=20e3)],
    )
    result = model.run(InitialState(80e3, 4000.0, np.radians(-30.0)))
    assert result.termination == "dynamic_pressure_above_20000"
    assert result.quantity("dynamic_pressure", result.t_end) == pytest.approx(20e3, rel=1e-6)

    model = Trajectory(
        Planet("spherical-nonrotating"),
        ReferenceAtmosphere("ussa76"),
        ballistic_vehicle(1000.0),
        events=Events(mach_floor=3.0),
    )
    result = model.run(InitialState(80e3, 4000.0, np.radians(-30.0)))
    assert result.termination == "mach_floor"
    assert result.quantity("mach", result.t_end) == pytest.approx(3.0, rel=1e-6)
