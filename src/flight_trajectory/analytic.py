"""
Closed-form reference solutions for the verification cases.

- Allen-Eggers ballistic entry: lecture notes Part I, Sec. "Ballistic
  Trajectories", eqs ``allen_eggers_x``, ``allen_eggers_velocity``,
  ``allen_eggers_deceleration``, ``peak_deceleration`` and the altitude of the
  peak (unnumbered, same subsection); results also in allen_1958, p. 223-224.
- Equilibrium glide: lecture notes Part I, Sec. "Lifting and Gliding
  Trajectories", eqs ``equilibrium_glide``, ``glide_deceleration``,
  ``glide_range``.
- Vacuum ballistic arc (Kepler): TODO(ref). No source in the library
  (Bate, Mueller & White 1971, Ch. 6, is on the missing-references list). The
  relations below are derived in the docs page "Verification" from the
  equations of motion (miele_1989, eqs (59)-(60) with Omega_E = 0 and no
  aerodynamic force) through the two integrals of that motion, the energy and
  the angular momentum; the minimum-energy result is checked numerically
  against the range equation in the tests.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike
from scipy.optimize import brentq

from flight_trajectory.atmosphere import AtmosphereModel

# --------------------------------------------------
# Allen-Eggers ballistic entry
# --------------------------------------------------


def allen_eggers_rho_hat(
    altitude: float | ArrayLike,
    entry_angle: float,
    ballistic_coefficient: float,
    density_sea_level: float,
    scale_height: float,
) -> float | np.ndarray:
    """
    rho_hat = rho_sl H_s exp(-H/H_s) / (|sin Gamma_E| m/(C_D A)), notes eq allen_eggers_x.

    Args:
        altitude: H [m].
        entry_angle: Gamma_E [rad] (negative in descent).
        ballistic_coefficient: m/(C_D A) [kg/m^2].
        density_sea_level: rho_sl [kg/m^3].
        scale_height: H_s [m].

    Returns:
        rho_hat [-], same shape as altitude.
    """
    rho_hat = (
        density_sea_level
        * scale_height
        * np.exp(-np.asarray(altitude) / scale_height)
        / (abs(np.sin(entry_angle)) * ballistic_coefficient)
    )
    return rho_hat


def allen_eggers_velocity(
    altitude: float | ArrayLike,
    entry_speed: float,
    entry_angle: float,
    ballistic_coefficient: float,
    density_sea_level: float,
    scale_height: float,
) -> float | np.ndarray:
    """V(H) = V_E exp(-rho_hat/2), notes eq allen_eggers_velocity; arguments as ``allen_eggers_rho_hat``."""
    rho_hat = allen_eggers_rho_hat(
        altitude, entry_angle, ballistic_coefficient, density_sea_level, scale_height
    )
    speed = entry_speed * np.exp(-rho_hat / 2.0)
    return speed


def allen_eggers_deceleration(
    altitude: float | ArrayLike,
    entry_speed: float,
    entry_angle: float,
    ballistic_coefficient: float,
    density_sea_level: float,
    scale_height: float,
) -> float | np.ndarray:
    """-dV/dt = V_E^2 |sin Gamma_E| / (2 H_s) rho_hat exp(-rho_hat), notes eq allen_eggers_deceleration."""
    rho_hat = allen_eggers_rho_hat(
        altitude, entry_angle, ballistic_coefficient, density_sea_level, scale_height
    )
    deceleration = (
        entry_speed**2
        * abs(np.sin(entry_angle))
        / (2.0 * scale_height)
        * rho_hat
        * np.exp(-rho_hat)
    )
    return deceleration


@dataclass(frozen=True, slots=True)
class AllenEggersPeak:
    """Peak deceleration of the Allen-Eggers solution."""

    altitude: float
    speed: float
    deceleration: float


def allen_eggers_peak(
    entry_speed: float,
    entry_angle: float,
    ballistic_coefficient: float,
    density_sea_level: float,
    scale_height: float,
) -> AllenEggersPeak:
    """
    Peak deceleration at rho_hat = 1 (notes, subsection "Peak Deceleration"):
    -dV/dt_max = V_E^2 |sin Gamma_E| / (2 e H_s) (eq peak_deceleration),
    V = V_E e^(-1/2), H = H_s ln(rho_sl H_s / (|sin Gamma_E| m/(C_D A))).

    Args:
        entry_speed: V_E [m/s].
        entry_angle: Gamma_E [rad].
        ballistic_coefficient: m/(C_D A) [kg/m^2].
        density_sea_level: rho_sl [kg/m^3].
        scale_height: H_s [m].

    Returns:
        Altitude [m], speed [m/s] and deceleration [m/s^2] of the peak.
    """

    # the peak lies where rho_hat = 1
    sin_entry = abs(np.sin(entry_angle))
    peak = AllenEggersPeak(
        altitude=scale_height
        * np.log(density_sea_level * scale_height / (sin_entry * ballistic_coefficient)),
        speed=entry_speed * np.exp(-0.5),
        deceleration=entry_speed**2 * sin_entry / (2.0 * np.e * scale_height),
    )
    return peak


# --------------------------------------------------
# equilibrium glide
# --------------------------------------------------


def equilibrium_glide_density(
    speed: float | ArrayLike,
    altitude: float | ArrayLike,
    mass: float,
    lift_coefficient: float,
    reference_area: float,
    gravitational_parameter: float,
    radius: float,
    bank: float = 0.0,
) -> float | np.ndarray:
    """
    Density of the equilibrium glide, from notes eq equilibrium_glide (left equality,
    without the approximation H << R_p): rho V^2 C_L A cos(sigma) / 2 = m g (1 - V^2/(g r)),
    with g = mu_E / r^2 and r = R_p + H.

    Args:
        speed: V [m/s].
        altitude: H [m].
        mass: m [kg].
        lift_coefficient: C_L [-].
        reference_area: A [m^2].
        gravitational_parameter: mu_E [m^3/s^2].
        radius: R_p [m].
        bank: sigma [rad].

    Returns:
        rho [kg/m^3], with the shape of speed and altitude.
    """

    # local radius, gravity, then the density that balances lift, gravity and centrifugal force
    r = radius + np.asarray(altitude)
    g = gravitational_parameter / r**2
    v = np.asarray(speed)
    density = (
        2.0
        * mass
        * g
        * (1.0 - v**2 / (g * r))
        / (v**2 * lift_coefficient * reference_area * np.cos(bank))
    )
    return density


def equilibrium_glide_altitude(
    speed: float,
    atmosphere: AtmosphereModel,
    mass: float,
    lift_coefficient: float,
    reference_area: float,
    gravitational_parameter: float,
    radius: float,
    bank: float = 0.0,
    bracket: tuple[float, float] = (0.0, 150000.0),
) -> float:
    """
    Altitude [m] where the atmosphere's density equals the equilibrium-glide density at this speed.

    The root of ln(rho) - ln(rho_eq) is found with brentq inside bracket [m], to 1e-6 m.

    Args:
        speed: V [m/s].
        atmosphere: Atmosphere model.
        mass: m [kg].
        lift_coefficient: C_L [-].
        reference_area: A [m^2].
        gravitational_parameter: mu_E [m^3/s^2].
        radius: R_p [m].
        bank: sigma [rad].
        bracket: Altitude interval of the search [m].

    Returns:
        H [m].
    """

    def residual(h: float) -> float:
        """Log of the atmosphere's density over the equilibrium-glide density at altitude h."""
        rho = atmosphere(h).density[0]
        rho_eq = equilibrium_glide_density(
            speed, h, mass, lift_coefficient, reference_area, gravitational_parameter, radius, bank
        )
        return np.log(rho) - np.log(rho_eq)

    altitude = brentq(residual, *bracket, xtol=1e-6)
    return altitude


def glide_range(
    lift_to_drag: float,
    radius: float,
    circular_speed: float,
    initial_speed: float,
    final_speed: float = 0.0,
) -> float:
    """
    Equilibrium-glide range X = (L/D)(R_p/2) ln[(1 - V_f^2/V_c^2)/(1 - V_i^2/V_c^2)].

    Notes eq glide_range is the case V_f = 0; the general limits come from the
    same integral of dX = -(L/D) V dV / (g0 (1 - V^2/V_c^2)) (notes, between eqs
    glide_deceleration and glide_range) taken from V_i to V_f.

    Args:
        lift_to_drag: L/D [-].
        radius: R_p [m].
        circular_speed: V_c [m/s].
        initial_speed: V_i [m/s].
        final_speed: V_f [m/s].

    Returns:
        X [m].
    """
    ground_range = (
        0.5
        * lift_to_drag
        * radius
        * np.log(
            (1.0 - final_speed**2 / circular_speed**2)
            / (1.0 - initial_speed**2 / circular_speed**2)
        )
    )
    return ground_range


# --------------------------------------------------
# vacuum ballistic arc (Kepler)  TODO(ref): Bate, Mueller & White (1971), Ch. 6
# --------------------------------------------------


@dataclass(frozen=True, slots=True)
class KeplerArc:
    """
    Free-flight arc in vacuum from a point (r, V, Gamma) back to the same radius.

    Attributes:
        range_angle: Central angle Psi between the start and the return to the
            same radius [rad].
        apogee_radius: r_a [m].
        time_of_flight: Time back to the same radius [s].
        time_to_apogee: [s].
        eccentricity: e [-].
        semi_latus_rectum: p [m].
    """

    range_angle: float
    apogee_radius: float
    time_of_flight: float
    time_to_apogee: float
    eccentricity: float
    semi_latus_rectum: float


def kepler_arc(
    radius: float, speed: float, flight_path_angle: float, gravitational_parameter: float
) -> KeplerArc:
    """
    Closed-form vacuum arc (TODO(ref)); derivation in the docs page "Verification".

    With h = r V cos(Gamma), Q = V^2 r / mu:
    p = h^2/mu = r Q cos^2(Gamma), e^2 = 1 + Q (Q - 2) cos^2(Gamma),
    r = p / (1 + e cos(nu)), cos(nu_0) = (Q cos^2(Gamma) - 1)/e with nu_0 in (0, pi)
    on the ascending branch; Psi = 2 (pi - nu_0); apogee r_a = p/(1 - e); time from
    the eccentric anomaly, cos(E) = (e + cos(nu))/(1 + e cos(nu)), and
    M = E - e sin(E), n = sqrt(mu/a^3), a = p/(1 - e^2).

    Args:
        radius: r at the start and the end of the arc [m].
        speed: V at the start [m/s].
        flight_path_angle: Gamma at the start [rad], positive.
        gravitational_parameter: mu [m^3/s^2].

    Returns:
        Range angle, apogee radius, times and conic of the arc.

    Raises:
        ValueError: Gamma is not positive, or V is at or above escape speed.
    """

    # check
    if flight_path_angle <= 0.0:
        raise ValueError("the arc starts on the ascending branch (Gamma > 0)")
    mu = gravitational_parameter
    q = speed**2 * radius / mu
    if q >= 2.0:
        raise ValueError("escape speed: no closed arc")

    # conic
    c2 = np.cos(flight_path_angle) ** 2
    p = radius * q * c2
    e = np.sqrt(1.0 + q * (q - 2.0) * c2)
    nu0 = np.arccos(np.clip((q * c2 - 1.0) / e, -1.0, 1.0))
    psi = 2.0 * (np.pi - nu0)
    r_apogee = p / (1.0 - e)

    # time from Kepler's equation
    a = p / (1.0 - e**2)
    n = np.sqrt(mu / a**3)
    ecc0 = np.arccos(np.clip((e + np.cos(nu0)) / (1.0 + e * np.cos(nu0)), -1.0, 1.0))
    m0 = ecc0 - e * np.sin(ecc0)
    t_apogee = (np.pi - m0) / n

    arc = KeplerArc(
        range_angle=float(psi),
        apogee_radius=float(r_apogee),
        time_of_flight=float(2.0 * t_apogee),
        time_to_apogee=float(t_apogee),
        eccentricity=float(e),
        semi_latus_rectum=float(p),
    )
    return arc


def kepler_state_at_radius(
    radius0: float,
    speed0: float,
    gamma0: float,
    target_radius: float,
    gravitational_parameter: float,
) -> tuple[float, float, float]:
    """
    Speed and flight-path angle on the same arc at another radius (ascending branch),
    from the energy V^2/2 - mu/r and the angular momentum r V cos(Gamma), both
    constant (see ``flight_trajectory.eom.specific_energy``), and the range angle
    between the two points.

    Args:
        radius0: r of the known point [m].
        speed0: V there [m/s].
        gamma0: Gamma there [rad].
        target_radius: r of the point wanted [m].
        gravitational_parameter: mu [m^3/s^2].

    Returns:
        (speed, flight_path_angle, central_angle) at target_radius; the central
        angle is measured from the point at radius0.
    """

    # speed and flight-path angle from the two integrals
    mu = gravitational_parameter
    energy = 0.5 * speed0**2 - mu / radius0
    h = radius0 * speed0 * np.cos(gamma0)
    v = np.sqrt(2.0 * (energy + mu / target_radius))
    gamma = np.arccos(np.clip(h / (target_radius * v), -1.0, 1.0))

    # true anomalies on the conic
    p = h**2 / mu
    e = np.sqrt(1.0 + 2.0 * energy * h**2 / mu**2)
    nu0 = np.arccos(np.clip((p / radius0 - 1.0) / e, -1.0, 1.0))
    nu1 = np.arccos(np.clip((p / target_radius - 1.0) / e, -1.0, 1.0))

    state = (float(v), float(gamma), float(nu1 - nu0))
    return state


def range_equation_q(range_angle: float, flight_path_angle: float) -> float:
    """
    Q = V^2 r / mu needed to fly the range angle Psi from flight-path angle Gamma back
    to the same radius: the free-flight range equation
    cos(Psi/2) = (1 - Q cos^2 Gamma) / sqrt(1 + Q (Q - 2) cos^2 Gamma), solved for Q
    (TODO(ref)). Returns NaN if no Q < 2 exists.

    Args:
        range_angle: Psi [rad].
        flight_path_angle: Gamma [rad].

    Returns:
        Q [-], or NaN.
    """

    # squaring the range equation gives a quadratic a Q^2 + b Q + c = 0 (linear if a = 0)
    k = np.cos(range_angle / 2.0) ** 2
    c2 = np.cos(flight_path_angle) ** 2
    a = c2 * (k - c2)
    b = 2.0 * c2 * (1.0 - k)
    c = -(1.0 - k)
    if a != 0.0:
        roots = np.roots([a, b, c])
    else:
        roots = np.array([-c / b])

    # smallest real root in (0, 2) that solves the equation before squaring
    found = float("nan")
    real_roots = np.real(roots[np.isreal(roots)])
    for q in sorted(real_roots):
        if 0.0 < q < 2.0:
            # keep the root of the unsquared equation
            lhs = np.cos(range_angle / 2.0)
            rhs = (1.0 - q * c2) / np.sqrt(1.0 + q * (q - 2.0) * c2)
            if abs(lhs - rhs) < 1e-9:
                found = float(q)
                break

    return found


def minimum_energy(range_angle: float) -> tuple[float, float]:
    """
    Minimum-energy free flight for a range angle Psi (TODO(ref)):
    Gamma_opt = (pi - Psi)/4 and Q_min = 2 sin(Psi/2) / (1 + sin(Psi/2)).

    Args:
        range_angle: Psi [rad].

    Returns:
        (Gamma_opt [rad], Q_min [-]); the burnout speed is sqrt(Q_min mu / r).
    """
    sin_half = np.sin(range_angle / 2.0)
    gamma_opt = float((np.pi - range_angle) / 4.0)
    q_min = float(2.0 * sin_half / (1.0 + sin_half))
    return gamma_opt, q_min
