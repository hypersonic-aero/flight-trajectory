"""
Aerodynamic models: lift and drag coefficients.

An aero model is any object that satisfies the ``AeroModel`` protocol: a
``reference_area`` [m^2] and a call

    model(mach, alpha, *, reynolds=None, altitude=None) -> (C_L, C_D)

with the Mach number, the angle of attack alpha [rad], and optionally the
Reynolds number based on the vehicle's reference length and the altitude [m].
The integrator calls the model only where the density is positive. The forces
are L = q C_L A and D = q C_D A with q = rho V^2 / 2 (miele_1989, eqs (61a),
(61c), p. 30; lecture notes Part I, eq ``drag_lift``).

A later flow-inviscid model (Newtonian, tangent-cone) plugs in as another
class with the same call; the integrator does not change.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

from typing import Protocol, runtime_checkable

import numpy as np
from numpy.typing import ArrayLike
from scipy.interpolate import RegularGridInterpolator


# --------------------------------------------------
# protocol
# --------------------------------------------------
@runtime_checkable
class AeroModel(Protocol):
    """Lift and drag coefficients of a vehicle, and the reference area they refer to."""

    reference_area: float

    def __call__(
        self,
        mach: float,
        alpha: float,
        *,
        reynolds: float | None = None,
        altitude: float | None = None,
    ) -> tuple[float, float]:
        """Return (C_L, C_D) at Mach number mach and angle of attack alpha [rad]."""
        ...


# --------------------------------------------------
# constant coefficients
# --------------------------------------------------
class ConstantAero:
    """
    Constant C_L and C_D.

    Args:
        lift_coefficient: C_L [-].
        drag_coefficient: C_D [-].
        reference_area: A [m^2].
    """

    def __init__(
        self, lift_coefficient: float, drag_coefficient: float, reference_area: float
    ) -> None:
        # check
        if reference_area <= 0.0:
            raise ValueError("reference_area must be positive")
        if drag_coefficient < 0.0:
            raise ValueError("drag_coefficient must not be negative")

        # store
        self.lift_coefficient = float(lift_coefficient)
        self.drag_coefficient = float(drag_coefficient)
        self.reference_area = float(reference_area)

    @classmethod
    def from_ballistic(
        cls,
        mass: float,
        reference_area: float,
        ballistic_coefficient: float,
        lift_to_drag: float = 0.0,
    ) -> ConstantAero:
        """
        Constant coefficients from the ballistic coefficient B = m/(C_D A) and L/D.

        Args:
            mass: m [kg].
            reference_area: A [m^2].
            ballistic_coefficient: B = m/(C_D A) [kg/m^2].
            lift_to_drag: L/D [-].

        Returns:
            The constant aero model with C_D = m/(B A) and C_L = (L/D) C_D.
        """

        # C_D from B = m/(C_D A), C_L from L/D
        drag = mass / (ballistic_coefficient * reference_area)
        model = cls(lift_to_drag * drag, drag, reference_area)

        return model

    def __call__(
        self,
        mach: float,
        alpha: float,
        *,
        reynolds: float | None = None,
        altitude: float | None = None,
    ) -> tuple[float, float]:
        """Return the constant (C_L, C_D); the arguments are those of ``AeroModel`` and unused."""
        coefficients = (self.lift_coefficient, self.drag_coefficient)
        return coefficients

    def describe(self) -> dict:
        """Model choice for the provenance."""
        return {
            "model": "constant",
            "lift_coefficient": self.lift_coefficient,
            "drag_coefficient": self.drag_coefficient,
            "reference_area": self.reference_area,
        }


# --------------------------------------------------
# tabulated coefficients
# --------------------------------------------------
class TableAero:
    """
    C_L and C_D tabulated against Mach number and angle of attack, interpolated
    linearly (bilinear on the rectangular grid). Outside the table the value at
    the nearest edge is used (no extrapolation).

    Args:
        mach: Mach numbers of the table, increasing, n_m values.
        alpha: Angles of attack [rad], increasing, n_a values (one value is
            allowed: then C_L and C_D depend on Mach only).
        lift_coefficient: C_L, shape (n_m, n_a).
        drag_coefficient: C_D, shape (n_m, n_a).
        reference_area: A [m^2].
    """

    def __init__(
        self,
        mach: ArrayLike,
        alpha: ArrayLike,
        lift_coefficient: ArrayLike,
        drag_coefficient: ArrayLike,
        reference_area: float,
    ) -> None:
        # read
        mach = np.asarray(mach, dtype=float)
        alpha = np.asarray(alpha, dtype=float)
        cl = np.asarray(lift_coefficient, dtype=float).reshape(mach.size, alpha.size)
        cd = np.asarray(drag_coefficient, dtype=float).reshape(mach.size, alpha.size)

        # check
        if reference_area <= 0.0:
            raise ValueError("reference_area must be positive")
        if np.any(np.diff(mach) <= 0.0) or np.any(np.diff(alpha) <= 0.0):
            raise ValueError("table axes must be strictly increasing")

        # store; a single angle of attack is padded to a second column so the
        # bilinear interpolator works
        self.mach, self.alpha = mach, alpha
        self.cl_table, self.cd_table = cl, cd
        self.reference_area = float(reference_area)
        if alpha.size == 1:
            alpha = np.array([alpha[0], alpha[0] + 1.0])
            cl = np.repeat(cl, 2, axis=1)
            cd = np.repeat(cd, 2, axis=1)
        # likewise a single Mach number is padded to a second row
        if mach.size == 1:
            mach = np.array([mach[0], mach[0] + 1.0])
            cl = np.repeat(cl, 2, axis=0)
            cd = np.repeat(cd, 2, axis=0)

        # interpolators on the (possibly padded) grid, and its corners for clamping
        self._lo = np.array([mach[0], alpha[0]])
        self._hi = np.array([mach[-1], alpha[-1]])
        self._cl = RegularGridInterpolator((mach, alpha), cl, method="linear")
        self._cd = RegularGridInterpolator((mach, alpha), cd, method="linear")

    def __call__(
        self,
        mach: float,
        alpha: float,
        *,
        reynolds: float | None = None,
        altitude: float | None = None,
    ) -> tuple[float, float]:
        """Interpolated (C_L, C_D), clamped to the table's edges; reynolds and altitude are unused."""

        # clamp to the table, then interpolate bilinearly
        point = np.clip(np.array([mach, alpha], dtype=float), self._lo, self._hi)
        coefficients = (float(self._cl(point)[0]), float(self._cd(point)[0]))

        return coefficients

    def describe(self) -> dict:
        """Model choice for the provenance."""
        return {
            "model": "table",
            "mach": self.mach.tolist(),
            "alpha_deg": np.degrees(self.alpha).tolist(),
            "lift_coefficient": self.cl_table.tolist(),
            "drag_coefficient": self.cd_table.tolist(),
            "reference_area": self.reference_area,
            "interpolation": "bilinear, clamped at the table edges",
        }
