"""
Verification case 2: equilibrium glide.

Spherical, non-rotating Earth, US76, constant C_L and C_D, sigma = 0. The glide
starts at 6.5 km/s with Gamma = 0 at the equilibrium-glide altitude, which
starts a phugoid around the equilibrium glide.

Comparison window: from V = 5.0 km/s down to V = 2.0 km/s (the phugoid has
damped to a few hundred meters by 5 km/s; below 2 km/s the path steepens and
the equilibrium assumption, small and slowly varying Gamma, fails, as the notes
state in the example "Range of a Boost-Glide Vehicle").

1. Altitude: |H(V) - H_eq(V)| < 200 m over the window, where H_eq(V) is the
   altitude at which US76 has the density of notes eq equilibrium_glide (left
   equality, g = mu_E/r^2, r = R_E + H). 200 m is 3 percent in density at
   H_s = 7 km: the residual phugoid and the neglected Gamma' and cos(Gamma) terms.
2. Range: the ground distance flown between 5.0 and 2.0 km/s against notes eq
   glide_range (with the limits V_i, V_f), within 5 percent. The closed form
   neglects the altitude against R_p (g and r taken at the surface: about
   1.5 percent here) and the gravity component along the slowly descending
   path (about 1.5 percent).
3. Range against the same integral with those two terms kept (g and r at
   H_eq(V), the descent dH_eq/dV, and the ground distance R_E/r of the flown
   one): within 0.5 percent. This checks that the explanation of item 2 is
   complete.
"""

from collections.abc import Callable

import numpy as np
import pytest
from scipy.integrate import quad

from flight_trajectory.analytic import equilibrium_glide_altitude, glide_range
from flight_trajectory.atmosphere import ReferenceAtmosphere
from flight_trajectory.eom import Planet
from flight_trajectory.simulate import InitialState, Integrator, Trajectory, Vehicle

V_START, V_I, V_F = 6500.0, 5000.0, 2000.0


@pytest.fixture(scope="module")
def atmosphere() -> ReferenceAtmosphere:
    """US76, shared by the cases of this module."""
    return ReferenceAtmosphere("ussa76")


@pytest.mark.parametrize("lift_to_drag, ballistic_coefficient", [(2.6, 13000.0), (4.0, 5000.0)])
def test_equilibrium_glide(
    ballistic_vehicle: Callable[..., Vehicle],
    atmosphere: ReferenceAtmosphere,
    lift_to_drag: float,
    ballistic_coefficient: float,
) -> None:
    """Altitude-velocity relation and range of the equilibrium glide."""

    # set-up
    planet = Planet("spherical-nonrotating")
    mu, radius = planet.gravitational_parameter, planet.radius
    vehicle = ballistic_vehicle(ballistic_coefficient, lift_to_drag)
    cl, area, mass = vehicle.aero.lift_coefficient, vehicle.aero.reference_area, vehicle.mass

    def h_eq(v: float) -> float:
        """Equilibrium-glide altitude at speed v."""
        return equilibrium_glide_altitude(v, atmosphere, mass, cl, area, mu, radius)

    # run
    model = Trajectory(
        planet, atmosphere, vehicle, integrator=Integrator(rtol=1e-10, atol=1e-10, max_time=8000.0)
    )
    result = model.run(InitialState(h_eq(V_START), V_START, 0.0, np.radians(90.0)))
    assert result.termination == "ground_impact"

    # window
    (t_i,) = result.crossings("speed", V_I)
    (t_f,) = result.crossings("speed", V_F)
    hist = result.history(np.linspace(t_i, t_f, 200))

    # 1. altitude-velocity relation
    deviation = hist["altitude_m"] - np.array([h_eq(v) for v in hist["speed_m_s"]])
    assert np.max(np.abs(deviation)) < 200.0

    # 2. range against the closed form of the notes
    g0 = mu / radius**2
    circular = np.sqrt(g0 * radius)
    x_sim = hist["downrange_m"][-1] - hist["downrange_m"][0]
    x_notes = glide_range(lift_to_drag, radius, circular, V_I, V_F)
    assert abs(x_sim / x_notes - 1.0) < 0.05

    # 3. range with altitude and descent kept in the same integral
    def integrand(v: float) -> float:
        """dX/dV of the glide with altitude and descent kept."""
        h = h_eq(v)
        r = radius + h
        g = mu / r**2
        dh_dv = (h_eq(v + 1.0) - h_eq(v - 1.0)) / 2.0
        return lift_to_drag * v / (g - v**2 / r) * (1.0 + g * dh_dv / v) * radius / r

    x_full = quad(integrand, V_F, V_I, epsrel=1e-7, limit=200)[0]
    assert abs(x_sim / x_full - 1.0) < 0.005
