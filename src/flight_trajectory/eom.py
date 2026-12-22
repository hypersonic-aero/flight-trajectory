"""
Equations of motion of a point mass of constant mass.

Spherical Earth (rotating or not)
---------------------------------
State (r, theta, phi, V, Gamma, psi): radius from the planet's center, longitude
(positive east), latitude (positive north), speed relative to the rotating
Earth, flight-path angle (positive up), heading (from north, clockwise
positive: 90 deg is east).

Source: miele_1989, eqs (59a)-(59c) and (60a)-(60c), p. 29, with the
latitudinal gravity component f = 0 and the radial component g = mu_E / r^2
(the spherical case of eqs (63a), (64a), p. 30-31: J2 = J3 = J4 = 0), and no side
force (Q = 0). Miele's heading chi is measured in the local horizontal plane
from east, positive toward south (eq (59b): phi' = -V cos(gamma) sin(chi) / r);
the heading used here is psi = chi + pi/2, so that cos(chi) = sin(psi) and
sin(chi) = -cos(psi). With this substitution

    r'     = V sin(Gamma)
    theta' = V cos(Gamma) sin(psi) / (r cos(phi))
    phi'   = V cos(Gamma) cos(psi) / r
    V'     = -D/m - g sin(Gamma)
             + Om^2 r cos(phi) (sin(Gamma) cos(phi) - cos(Gamma) cos(psi) sin(phi))
    Gamma' = L cos(sigma)/(m V) + (V/r - g/V) cos(Gamma) + 2 Om sin(psi) cos(phi)
             + (Om^2 r / V) cos(phi) (cos(Gamma) cos(phi) + sin(Gamma) cos(psi) sin(phi))
    psi'   = L sin(sigma)/(m V cos(Gamma)) + (V/r) cos(Gamma) sin(psi) tan(phi)
             + 2 Om (sin(phi) - tan(Gamma) cos(psi) cos(phi))
             + (Om^2 r / V) sin(psi) sin(phi) cos(phi) / cos(Gamma)

with Om = Omega_E (zero for the non-rotating Earth). The bank angle sigma is
Miele's mu, positive banked to the right (p. 11).

Flat Earth (check model)
------------------------
State (x, H, V, Gamma): downrange, altitude, speed, flight-path angle. The
planar equations of the lecture notes (Part I, eqs ``eom_lift_tangential``,
``eom_lift_normal``, ``eom_lift_altitude``) without the centrifugal term
V^2/(R_p + H) cos(Gamma), that is the limit R_p -> infinity, plus x' = V cos(Gamma):

    x'     = V cos(Gamma)
    H'     = V sin(Gamma)
    V'     = -D/m - g sin(Gamma)
    Gamma' = L cos(sigma)/(m V) - g cos(Gamma) / V

The gravity is inverse-square in both models, g = mu_E / (R_E + H)^2, or zero
when gravity is switched off.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.typing import ArrayLike

from flight_trajectory.constants import (
    EARTH_GRAVITATIONAL_PARAMETER,
    EARTH_RADIUS,
    EARTH_ROTATION_RATE,
)

# names of the planet models
PLANET_MODELS = ("spherical-rotating", "spherical-nonrotating", "flat-nonrotating")


# --------------------------------------------------
# planet
# --------------------------------------------------
@dataclass(frozen=True, slots=True)
class Planet:
    """
    Planet model and constants.

    Attributes:
        model: "spherical-rotating", "spherical-nonrotating" or "flat-nonrotating".
        radius: R_E [m] (WGS 84 semi-major axis by default).
        gravitational_parameter: mu_E [m^3/s^2].
        rotation_rate: Omega_E [rad/s]; used only by the rotating model.
        gravity: False switches gravity off.
    """

    model: str = "spherical-rotating"
    radius: float = EARTH_RADIUS
    gravitational_parameter: float = EARTH_GRAVITATIONAL_PARAMETER
    rotation_rate: float = EARTH_ROTATION_RATE
    gravity: bool = True

    def __post_init__(self) -> None:
        # check
        if self.model not in PLANET_MODELS:
            raise ValueError(f"planet model must be one of {PLANET_MODELS}")

    @property
    def spherical(self) -> bool:
        """True for the spherical models."""
        return self.model != "flat-nonrotating"

    @property
    def omega(self) -> float:
        """Rotation rate used in the equations [rad/s] (zero unless rotating)."""

        # only the rotating model has the Coriolis and centrifugal terms
        if self.model == "spherical-rotating":
            rate = self.rotation_rate
        else:
            rate = 0.0

        return rate

    def gravity_at(self, altitude: float | ArrayLike) -> float | np.ndarray:
        """Inverse-square gravity g = mu_E / (R_E + H)^2 [m/s^2] (zero if switched off)."""

        # zero gravity keeps the shape of the input (scalar or array)
        if self.gravity:
            g = self.gravitational_parameter / (self.radius + np.asarray(altitude)) ** 2
        else:
            g = 0.0 * np.asarray(altitude, dtype=float)

        return g

    def describe(self) -> dict:
        """Model choice for the provenance."""

        # source of the equations: Miele for the sphere, the notes for the flat check model
        if self.spherical:
            citation_equations = "miele_1989 eqs (59)-(60), p. 29"
        else:
            citation_equations = "lecture notes Part I, eqs eom_lift_* with R_p -> infinity"

        # gravity model
        if self.gravity:
            gravity = "inverse-square"
        else:
            gravity = "off"

        description = {
            "model": self.model,
            "radius": self.radius,
            "gravitational_parameter": self.gravitational_parameter,
            "rotation_rate": self.omega,
            "gravity": gravity,
            "citation_equations": citation_equations,
            "citation_constants": "nima_2000 Table 3.1, p. 3-5",
        }
        return description


# --------------------------------------------------
# state layout
# --------------------------------------------------
SPHERICAL_STATE = ("radius", "longitude", "latitude", "speed", "flight_path_angle", "heading")
FLAT_STATE = ("downrange", "altitude", "speed", "flight_path_angle")


def altitude_of(planet: Planet, y: np.ndarray) -> float | np.ndarray:
    """Altitude H [m] from a state vector (or an array of them, states along axis 0)."""

    # spherical state starts with the radius r, flat state with (x, H)
    if planet.spherical:
        altitude = y[0] - planet.radius
    else:
        altitude = y[1]

    return altitude


def speed_of(planet: Planet, y: np.ndarray) -> float | np.ndarray:
    """Speed V [m/s] from a state vector."""

    # V is the fourth spherical state component and the third flat one
    if planet.spherical:
        speed = y[3]
    else:
        speed = y[2]

    return speed


# --------------------------------------------------
# right-hand sides
# --------------------------------------------------
def spherical_rhs(
    planet: Planet, y: np.ndarray, lift_acc: float, drag_acc: float, bank: float
) -> np.ndarray:
    """
    Time derivative of the spherical-Earth state (miele_1989, eqs (59), (60)).

    Args:
        planet: Planet model.
        y: State (r, theta, phi, V, Gamma, psi), angles in rad.
        lift_acc: L/m [m/s^2].
        drag_acc: D/m [m/s^2].
        bank: sigma [rad].

    Returns:
        Derivatives as a numpy array of length 6.
    """

    # read
    r, _, phi, v, gam, psi = y[0], y[1], y[2], y[3], y[4], y[5]
    om = planet.omega
    g = planet.gravity_at(r - planet.radius)

    # trigonometric functions
    sg, cg = np.sin(gam), np.cos(gam)
    sp, cp = np.sin(psi), np.cos(psi)
    sf, cf = np.sin(phi), np.cos(phi)
    sb, cb = np.sin(bank), np.cos(bank)

    # kinematics, eqs (59a)-(59c)
    dr = v * sg
    dtheta = v * cg * sp / (r * cf)
    dphi = v * cg * cp / r

    # dynamics, eq (60a)
    dv = -drag_acc - g * sg + om**2 * r * cf * (sg * cf - cg * cp * sf)

    # eq (60b)
    dgam = (
        lift_acc * cb / v
        + (v / r - g / v) * cg
        + 2.0 * om * sp * cf
        + (om**2 * r / v) * cf * (cg * cf + sg * cp * sf)
    )

    # eq (60c)
    dpsi = (
        lift_acc * sb / (v * cg)
        + (v / r) * cg * sp * np.tan(phi)
        + 2.0 * om * (sf - np.tan(gam) * cp * cf)
        + (om**2 * r / v) * sp * sf * cf / cg
    )

    # collect
    dy = np.array([dr, dtheta, dphi, dv, dgam, dpsi])
    return dy


def flat_rhs(
    planet: Planet, y: np.ndarray, lift_acc: float, drag_acc: float, bank: float
) -> np.ndarray:
    """
    Time derivative of the flat-Earth state (x, H, V, Gamma).

    Lecture notes Part I, eqs eom_lift_tangential, eom_lift_normal,
    eom_lift_altitude with R_p -> infinity, and x' = V cos(Gamma).

    Args:
        planet: Planet model.
        y: State (x, H, V, Gamma), Gamma in rad.
        lift_acc: L/m [m/s^2].
        drag_acc: D/m [m/s^2].
        bank: sigma [rad]; only cos(sigma) enters (no out-of-plane motion).

    Returns:
        Derivatives as a numpy array of length 4.
    """

    # read
    h, v, gam = y[1], y[2], y[3]
    g = planet.gravity_at(h)

    # equations
    dx = v * np.cos(gam)
    dh = v * np.sin(gam)
    dv = -drag_acc - g * np.sin(gam)
    dgam = lift_acc * np.cos(bank) / v - g * np.cos(gam) / v

    # collect
    dy = np.array([dx, dh, dv, dgam])
    return dy


# --------------------------------------------------
# conserved quantities (checks)
# --------------------------------------------------
def specific_energy(planet: Planet, y: np.ndarray) -> float | np.ndarray:
    """
    Specific mechanical energy in the frame of the equations [J/kg].

    E = V^2/2 - mu_E/r - Omega_E^2 r^2 cos^2(phi) / 2 on the spherical Earth
    (the last term is zero when it does not rotate), and E = V^2/2 + g H with
    the inverse-square g potential -mu_E/(R_E + H) on the flat Earth. Without drag
    and thrust E is constant: from eq (60a) with D = 0,
    d(V^2/2)/dt = -g r' + Om^2 r cos(phi) (r' cos(phi) - r phi' sin(phi))
                = d/dt [mu_E/r + Om^2 r^2 cos^2(phi) / 2],
    using r' = V sin(Gamma) and phi' = V cos(Gamma) cos(psi)/r from eqs (59).

    Args:
        planet: Planet model.
        y: State vector, or states along axis 0 and points along axis 1.

    Returns:
        E [J/kg], a float or an array over the points.
    """

    # without gravity there is no potential energy
    if planet.gravity:
        mu = planet.gravitational_parameter
    else:
        mu = 0.0

    # kinetic, gravitational and (rotating sphere) centrifugal parts
    if planet.spherical:
        r, phi, v = y[0], y[2], y[3]
        energy = 0.5 * v**2 - mu / r - 0.5 * planet.omega**2 * r**2 * np.cos(phi) ** 2
    else:
        h, v = y[1], y[2]
        energy = 0.5 * v**2 - mu / (planet.radius + h)

    return energy
