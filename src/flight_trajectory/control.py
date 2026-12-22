"""
Bank-angle control: constant, or tabulated against time or Mach number.

The bank angle sigma rolls the lift vector about the velocity vector out of
the vertical plane; positive sigma banks to the right, lift toward the right
wing (miele_1989, p. 11: "positive if the spacecraft is banked to the right").
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

import numpy as np
from numpy.typing import ArrayLike


class BankSchedule:
    """
    Bank angle sigma [rad] as a function of time or Mach number.

    Args:
        values: Bank angles [rad]; one value for a constant bank angle.
        variable: "constant", "time" or "mach".
        points: Breakpoints of the schedule (time [s] or Mach), increasing,
            same length as values. Between them sigma is interpolated linearly;
            outside them it is held at the end values.
    """

    def __init__(
        self,
        values: float | ArrayLike,
        variable: str = "constant",
        points: ArrayLike | None = None,
    ) -> None:
        # read
        values = np.atleast_1d(np.asarray(values, dtype=float))

        # check
        if variable not in ("constant", "time", "mach"):
            raise ValueError("bank schedule variable must be constant, time or mach")
        if variable == "constant":
            if values.size != 1:
                raise ValueError("a constant bank angle has one value")
            points = np.zeros(1)
        else:
            points = np.atleast_1d(np.asarray(points, dtype=float))
            if points.size != values.size or points.size < 1:
                raise ValueError("bank schedule: points and values need the same length")
            if np.any(np.diff(points) <= 0.0):
                raise ValueError("bank schedule points must be strictly increasing")

        # store
        self.variable = variable
        self.points = points
        self.values = values

    @classmethod
    def constant(cls, bank: float = 0.0) -> BankSchedule:
        """Constant bank angle [rad]."""
        return cls([bank])

    def __call__(self, time: float, mach: float) -> float:
        """Bank angle [rad] at time [s] and Mach number."""

        # schedule variable: time or Mach (unused for a constant bank angle)
        if self.variable == "time":
            schedule_input = time
        else:
            schedule_input = mach

        # constant, or no Mach number in vacuum: there is no lift either, so any value does
        if self.variable == "constant" or not np.isfinite(schedule_input):
            bank = float(self.values[0])
        else:
            # interpolate linearly, held at the end values outside the breakpoints
            bank = float(np.interp(schedule_input, self.points, self.values))

        return bank

    def describe(self) -> dict:
        """Schedule for the provenance."""
        return {
            "variable": self.variable,
            "points": self.points.tolist(),
            "bank_deg": np.degrees(self.values).tolist(),
        }
