"""
Verification case 4: model consistency.

1. Flat-Earth limit: the spherical, non-rotating model with R_E = 1e10 m (and
   mu_E = g_s R_E^2, so the surface gravity g_s is the WGS 84 value mu_E/a^2) reproduces
   the flat-Earth model for a short lifting entry (300 km of range, US76).
   The terms that differ are of order x/R_E = 3e-5 (curvature) and
   V^2/(g R_E) = 6e-4 of the gravity term (centrifugal); tolerance: altitude and
   downrange within 10 m, speed within 0.1 m/s, Gamma within 1e-4 rad.
2. Energy without drag: V^2/2 - mu_E/r is constant on the non-rotating Earth; on
   the rotating Earth the integral V^2/2 - mu_E/r - Omega_E^2 r^2 cos^2(phi)/2
   (derived from miele_1989 eq (60a), see ``eom.specific_energy``). A lifting
   vehicle with C_D = 0 in US76, banked, so that the lift (which does no work in
   the Earth-fixed frame) and all rotation terms act. Tolerance 1e-9 relative
   to V^2/2 at the start (integrator rtol = atol = 1e-12).
3. Path-function hook: the integral of f = 1 is t - t0, the integral of
   f = V sin(Gamma) is H - H0, both within 1e-6 (s, m).
"""

from collections.abc import Callable

import numpy as np
import pytest

from flight_trajectory.aero import ConstantAero
from flight_trajectory.atmosphere import ReferenceAtmosphere
from flight_trajectory.constants import EARTH_GRAVITATIONAL_PARAMETER, EARTH_RADIUS
from flight_trajectory.control import BankSchedule
from flight_trajectory.eom import Planet
from flight_trajectory.freestream import Conditions
from flight_trajectory.pathfunctions import PathFunction, PointState
from flight_trajectory.simulate import Events, InitialState, Integrator, Trajectory, Vehicle

TIGHT = Integrator(rtol=1e-12, atol=1e-12, max_time=3000.0)


def test_flat_earth_limit(ballistic_vehicle: Callable[..., Vehicle]) -> None:
    """Spherical non-rotating with a very large radius equals the flat-Earth model."""

    # planets with the same surface gravity
    big = 1e10
    g_surface = EARTH_GRAVITATIONAL_PARAMETER / EARTH_RADIUS**2
    sphere = Planet("spherical-nonrotating", radius=big, gravitational_parameter=g_surface * big**2)
    flat = Planet("flat-nonrotating", radius=big, gravitational_parameter=g_surface * big**2)

    # short lifting entry
    vehicle = ballistic_vehicle(2000.0, 1.0)
    atm = ReferenceAtmosphere("ussa76")
    initial = InitialState(40e3, 2500.0, np.radians(-5.0), heading=0.0)
    runs = [Trajectory(p, atm, vehicle, integrator=TIGHT).run(initial) for p in (sphere, flat)]
    assert all(r.termination == "ground_impact" for r in runs)

    # compare at common times
    t = np.linspace(0.0, min(r.t_end for r in runs), 50)
    a, b = (r.history(t) for r in runs)
    assert b["downrange_m"][-1] > 100e3
    assert np.max(np.abs(a["altitude_m"] - b["altitude_m"])) < 10.0
    assert np.max(np.abs(a["downrange_m"] - b["downrange_m"])) < 10.0
    assert np.max(np.abs(a["speed_m_s"] - b["speed_m_s"])) < 0.1
    assert (
        np.max(np.abs(np.radians(a["flight_path_angle_deg"] - b["flight_path_angle_deg"]))) < 1e-4
    )


@pytest.mark.parametrize("model", ["spherical-nonrotating", "spherical-rotating"])
def test_energy_without_drag(model: str) -> None:
    """Specific energy (rotating-frame integral with Omega_E on) is conserved without drag."""

    # lifting, drag-free vehicle, banked 30 deg, through the atmosphere
    vehicle = Vehicle(mass=1000.0, aero=ConstantAero(0.3, 0.0, 1.0))
    trajectory = Trajectory(
        Planet(model),
        ReferenceAtmosphere("ussa76", above_top="vacuum"),
        vehicle,
        control=BankSchedule.constant(np.radians(30.0)),
        integrator=TIGHT,
        events=Events(ground=True),
    )
    initial = InitialState(80e3, 6000.0, np.radians(-3.0), np.radians(30.0), np.radians(40.0), 0.3)
    result = trajectory.run(initial)

    # energy along the path
    hist = result.history(np.linspace(result.t_start, result.t_end, 300))
    energy = hist["specific_energy_j_kg"]
    # the lift really acts
    assert np.max(hist["dynamic_pressure_pa"]) > 1e3
    assert np.max(np.abs(energy - energy[0])) < 1e-9 * 0.5 * initial.speed**2


def test_path_function_hook(ballistic_vehicle: Callable[..., Vehicle]) -> None:
    """Integrals of f = 1 and f = V sin(Gamma) give t - t0 and H - H0."""

    # path functions
    def f_one(t: float, s: PointState, c: Conditions) -> float:
        """f = 1: the integral is the elapsed time."""
        return 1.0

    def f_climb(t: float, s: PointState, c: Conditions) -> float:
        """f = V sin(Gamma) = dH/dt: the integral is the altitude change."""
        return s.speed * np.sin(s.flight_path_angle)

    one = PathFunction("one", f_one, integrate=True, integral_scale=1e3)
    climb = PathFunction("climb", f_climb, integrate=True, integral_scale=1e5)

    # run (rotating Earth, US76, lifting)
    trajectory = Trajectory(
        Planet("spherical-rotating"),
        ReferenceAtmosphere("ussa76"),
        ballistic_vehicle(5000.0, 2.0),
        path_functions=[one, climb],
        integrator=TIGHT,
    )
    initial = InitialState(
        70e3, 5000.0, np.radians(-2.0), np.radians(100.0), np.radians(10.0), 1.0, time=12.5
    )
    result = trajectory.run(initial)

    # compare
    hist = result.history(np.linspace(result.t_start, result.t_end, 100))
    assert np.max(np.abs(hist["one_integral"] - (hist["time_s"] - initial.time))) < 1e-6
    assert np.max(np.abs(hist["climb_integral"] - (hist["altitude_m"] - initial.altitude))) < 1e-6
