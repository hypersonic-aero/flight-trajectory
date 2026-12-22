"""
Free-stream conditions along a trajectory.

The free-stream state at a point follows from the atmosphere at the altitude
and the speed relative to the atmosphere, which is the speed V of the state
(the atmosphere is at rest relative to the rotating Earth, miele_1989,
assumption (c), p. 1). The gas and viscosity models are those of gas-models
that flow-state's ``solve()`` uses by default: calorically perfect air
(gamma = 1.4, R = R*/M0 = 287.0531 J/(kg K)) and Sutherland's law for air. With the same
atmosphere the conditions are therefore those of
``flow_state.solve(altitude=H, uvel=V)``, to round-off.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from gas_models.thermo import PerfectGas
from gas_models.transport import Sutherland

from flight_trajectory.atmosphere import AtmosphereModel

# the gas and viscosity models flow_state.solve() uses by default
GAS = PerfectGas.air()
TRANSPORT = Sutherland.air()


# --------------------------------------------------
# free-stream conditions
# --------------------------------------------------
@dataclass(slots=True)
class Conditions:
    """
    Free-stream conditions and aerodynamic state at one point (floats) or along a
    trajectory (numpy arrays).

    Attributes:
        altitude: Geometric altitude H [m].
        density: rho_inf [kg/m^3].
        pressure: p_inf [Pa].
        temperature: T_inf [K] (NaN in vacuum).
        speed: V_inf [m/s], the speed relative to the atmosphere.
        sound_speed: a_inf [m/s].
        mach: M_inf [-] (NaN in vacuum).
        viscosity: mu_inf [Pa s].
        unit_reynolds: Re_1 = rho V / mu [1/m].
        dynamic_pressure: q_inf = rho V^2 / 2 [Pa].
        lift_coefficient: C_L [-].
        drag_coefficient: C_D [-].
        bank_angle: sigma [rad].
        lift_acceleration: L/m [m/s^2].
        drag_acceleration: D/m [m/s^2] (the deceleration by drag).
    """

    altitude: float | np.ndarray
    density: float | np.ndarray
    pressure: float | np.ndarray
    temperature: float | np.ndarray
    speed: float | np.ndarray
    sound_speed: float | np.ndarray
    mach: float | np.ndarray
    viscosity: float | np.ndarray
    unit_reynolds: float | np.ndarray
    dynamic_pressure: float | np.ndarray
    lift_coefficient: float | np.ndarray = 0.0
    drag_coefficient: float | np.ndarray = 0.0
    bank_angle: float | np.ndarray = 0.0
    lift_acceleration: float | np.ndarray = 0.0
    drag_acceleration: float | np.ndarray = 0.0


def _sound_speed(temp: float) -> float:
    """Speed of sound of the air model at temperature temp (NaN in vacuum)."""

    # vacuum has no temperature and no speed of sound
    if np.isfinite(temp):
        sound_speed = GAS.sound_speed(temp)
    else:
        sound_speed = np.nan

    return sound_speed


def _viscosity(temp: float) -> float:
    """Sutherland viscosity of air at temperature temp (NaN in vacuum)."""

    # vacuum has no temperature and no viscosity
    if np.isfinite(temp):
        viscosity = TRANSPORT.mu(temp)
    else:
        viscosity = np.nan

    return viscosity


def free_stream(
    atmosphere: AtmosphereModel, altitude: float | np.ndarray, speed: float | np.ndarray
) -> Conditions:
    """
    Free-stream conditions at geometric altitude(s) and speed(s).

    The atmosphere is called once with all altitudes (atmosphere-models
    accepts arrays); the speed of sound and the viscosity use the scalar gas
    and transport models of gas-models point by point, so the numbers are identical to
    ``flow_state.solve(altitude=..., uvel=...)``.

    Args:
        atmosphere: An atmosphere model (see ``flight_trajectory.atmosphere``).
        altitude: Geometric altitude [m], float or array.
        speed: Speed relative to the atmosphere [m/s], same shape.

    Returns:
        Conditions with floats for scalar input and arrays otherwise. The aero
        fields are left at zero.
    """

    # atmosphere, one call for all points
    scalar = np.ndim(altitude) == 0 and np.ndim(speed) == 0
    z = np.atleast_1d(np.asarray(altitude, dtype=float))
    v = np.broadcast_to(np.asarray(speed, dtype=float), z.shape)
    atm = atmosphere(z)

    # gas properties point by point with the gas-models models
    a = np.array([_sound_speed(temp) for temp in atm.temperature])
    mu = np.array([_viscosity(temp) for temp in atm.temperature])

    # derived quantities, as in flow_state.solvers._build_state
    with np.errstate(invalid="ignore", divide="ignore"):
        mach = v / a
        re1 = atm.density * v / mu
    # vacuum: zero Reynolds number instead of 0 * V / NaN
    re1 = np.where(atm.density > 0.0, re1, 0.0)
    q = 0.5 * atm.density * v**2

    # floats for scalar input
    def out(x: np.ndarray) -> float | np.ndarray:
        """The single value as a float for scalar input, else the array."""
        if scalar:
            value = float(x[0])
        else:
            value = x
        return value

    conditions = Conditions(
        altitude=out(z),
        density=out(atm.density),
        pressure=out(atm.pressure),
        temperature=out(atm.temperature),
        speed=out(np.asarray(v, dtype=float)),
        sound_speed=out(a),
        mach=out(mach),
        viscosity=out(mu),
        unit_reynolds=out(re1),
        dynamic_pressure=out(q),
    )
    return conditions
