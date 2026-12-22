"""
Verification case 3: vacuum ballistic arc (Kepler).

Spherical, non-rotating Earth, no atmosphere. The vehicle starts at the surface
(r = R_E) and flies back to it. The closed-form results (TODO(ref): Bate,
Mueller & White 1971, Ch. 6, is not in the library) are derived in the docs
page "Verification" from the energy and angular-momentum integrals of the
equations of motion; ``flight_trajectory.analytic.kepler_arc``.

Tolerances (integrator rtol = atol = 1e-12): range angle within 1e-9 rad
(6 mm on the ground), apogee altitude within 1 mm, time of flight and time of
apogee within 1e-6 s.

Minimum-energy trajectory for a 6100 km ground range: the closed-form
Gamma_opt = (pi - Psi)/4 and Q_min = 2 sin(Psi/2)/(1 + sin(Psi/2)) (TODO(ref))
must (a) be the minimum of Q over Gamma of the free-flight range equation,
solved numerically (Gamma within 1e-5 rad, Q within 1e-10), and (b) reach
6100 km when integrated (within 1 m).
"""

from collections.abc import Callable

import numpy as np
import pytest
from scipy.optimize import minimize_scalar

from flight_trajectory.analytic import kepler_arc, minimum_energy, range_equation_q
from flight_trajectory.atmosphere import Vacuum
from flight_trajectory.eom import Planet
from flight_trajectory.simulate import Events, InitialState, Integrator, Result, Trajectory, Vehicle

PLANET = Planet("spherical-nonrotating")
MU, RADIUS = PLANET.gravitational_parameter, PLANET.radius


def fly(vehicle: Vehicle, speed: float, gamma: float) -> Result:
    """Vacuum arc from the surface back to it."""
    model = Trajectory(
        PLANET,
        Vacuum(),
        vehicle,
        integrator=Integrator(rtol=1e-12, atol=1e-12, max_time=20000.0),
        events=Events(ground=True, speed_floor=None),
    )
    return model.run(
        InitialState(0.0, speed, gamma, heading=np.radians(45.0), latitude=np.radians(20.0))
    )


@pytest.mark.parametrize("speed", [3000.0, 5000.0, 7000.0])
@pytest.mark.parametrize("gamma_deg", [10.0, 30.0, 60.0, 85.0])
def test_kepler_arc(
    ballistic_vehicle: Callable[..., Vehicle], speed: float, gamma_deg: float
) -> None:
    """Range angle, apogee altitude, time of flight and time of apogee."""

    # closed form
    gamma = np.radians(gamma_deg)
    ref = kepler_arc(RADIUS, speed, gamma, MU)

    # integration
    result = fly(ballistic_vehicle(), speed, gamma)
    assert result.termination == "ground_impact"
    end = result.history([result.t_end])
    range_angle = end["downrange_m"][0] / RADIUS
    (t_apogee,) = result.events["apogee"]
    h_apogee = result.quantity("altitude", t_apogee)

    # compare
    assert abs(range_angle - ref.range_angle) < 1e-9
    assert abs(end["crossrange_m"][0]) < 1e-3
    assert abs(h_apogee - (ref.apogee_radius - RADIUS)) < 1e-3
    assert abs(result.t_end - ref.time_of_flight) < 1e-6
    assert abs(t_apogee - ref.time_to_apogee) < 1e-6


def test_minimum_energy_6100km(ballistic_vehicle: Callable[..., Vehicle]) -> None:
    """Closed-form minimum-energy burnout for 6100 km: optimal and reaches the range."""

    # closed form
    psi = 6100e3 / RADIUS
    gamma_opt, q_min = minimum_energy(psi)

    # (a) minimum of the range equation over Gamma
    def q_of_gamma(g: float) -> float:
        """Q needed for the range angle psi at flight-path angle g."""
        return range_equation_q(psi, g)

    res = minimize_scalar(
        q_of_gamma, bounds=(0.05, 1.5), method="bounded", options={"xatol": 1e-10}
    )
    assert abs(res.x - gamma_opt) < 1e-5
    assert abs(res.fun - q_min) < 1e-10

    # (b) integrated range
    speed = np.sqrt(q_min * MU / RADIUS)
    result = fly(ballistic_vehicle(), speed, gamma_opt)
    ground_range = result.history([result.t_end])["downrange_m"][0]
    assert abs(ground_range - 6100e3) < 1.0
