"""
Verification case 1: Allen-Eggers ballistic entry.

Flat, non-rotating Earth, exponential atmosphere, no lift, gravity off: the
equations of motion reduce to exactly the ones the Allen-Eggers solution solves
(lecture notes Part I, Sec. "Ballistic Trajectories": constant Gamma because
gravity is off and there is no lift; drag only). The numerical solution must
therefore match the closed form to the integrator tolerance.

The run starts at 250 km, where rho_hat < 1e-10 in every case, so starting
there instead of at rho = 0 changes V/V_E by less than 1e-10.

Tolerances: V(H) within 1e-7 relative and the peak deceleration within 1e-7
relative (integrator: rtol = atol = 1e-12). The speed and the altitude at the
peak are those at the time where the refined maximum lies; a maximum is flat, so
its time is found only to about sqrt(machine epsilon) of the peak width:
speed within 1e-6 relative, altitude within 1 m.
"""

from collections.abc import Callable

import numpy as np
import pytest

from flight_trajectory.analytic import (
    allen_eggers_peak,
    allen_eggers_rho_hat,
    allen_eggers_velocity,
)
from flight_trajectory.atmosphere import ExponentialAtmosphere
from flight_trajectory.eom import Planet
from flight_trajectory.simulate import Events, InitialState, Integrator, Trajectory, Vehicle

RHO_SL = 1.225
H_S = 7200.0
V_E = 7500.0
H_START = 250e3


@pytest.mark.parametrize("ballistic_coefficient", [100.0, 1000.0, 10000.0])
@pytest.mark.parametrize("entry_angle_deg", [-5.0, -20.0, -60.0])
def test_allen_eggers(
    ballistic_vehicle: Callable[..., Vehicle], ballistic_coefficient: float, entry_angle_deg: float
) -> None:
    """V(H), and the altitude, speed and value of the peak deceleration, against the closed form."""

    # set-up
    gam = np.radians(entry_angle_deg)
    model = Trajectory(
        Planet("flat-nonrotating", gravity=False),
        ExponentialAtmosphere(RHO_SL, H_S),
        ballistic_vehicle(ballistic_coefficient),
        integrator=Integrator(rtol=1e-12, atol=1e-12, max_time=5000.0),
        events=Events(ground=True, speed_floor=100.0),
    )
    result = model.run(InitialState(H_START, V_E, gam))

    # the start is outside the atmosphere for the closed form: rho_hat there
    x0 = allen_eggers_rho_hat(H_START, gam, ballistic_coefficient, RHO_SL, H_S)
    assert x0 < 1e-10

    # V(H) along the path
    t = np.linspace(result.t_start, result.t_end, 400)
    hist = result.history(t)
    v_ref = allen_eggers_velocity(hist["altitude_m"], V_E, gam, ballistic_coefficient, RHO_SL, H_S)
    assert np.max(np.abs(hist["speed_m_s"] / v_ref - 1.0)) < 1e-7

    # flight-path angle stays constant without gravity and lift
    assert np.allclose(hist["flight_path_angle_deg"], entry_angle_deg, rtol=0, atol=1e-12)

    # peak deceleration
    ref = allen_eggers_peak(V_E, gam, ballistic_coefficient, RHO_SL, H_S)
    if ref.altitude <= 0.0:
        pytest.skip("peak below the ground for this case")
    peak = result.peaks["peak_deceleration"]
    h_peak = result.quantity("altitude", peak["time"])
    v_peak = result.quantity("speed", peak["time"])
    assert abs(peak["value"] / ref.deceleration - 1.0) < 1e-7
    assert abs(v_peak / ref.speed - 1.0) < 1e-6
    assert abs(h_peak - ref.altitude) < 1.0
