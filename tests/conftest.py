"""Shared helpers for the tests."""

import logging
import shutil
import sys
from collections.abc import Callable, Iterator
from pathlib import Path

import numpy as np
import pytest

from flight_trajectory.aero import ConstantAero
from flight_trajectory.simulate import Vehicle


@pytest.fixture(autouse=True)
def reset_package_logger() -> Iterator[None]:
    """Restore the package logger after each test: CLI tests with -v set it to debug in this process."""
    logger = logging.getLogger("flight_trajectory")
    level = logger.level
    handlers = list(logger.handlers)
    yield
    logger.setLevel(level)
    logger.handlers[:] = handlers


@pytest.fixture(scope="session")
def flow_state_exe() -> str:
    """The flow-state CLI of the environment the tests run in.

    The one next to the running interpreter, so the check uses the flow-state
    installed with this package even when that environment is not activated;
    otherwise the first one on PATH.
    """
    candidate = Path(sys.executable).parent / "flow-state"
    if candidate.is_file():
        exe = str(candidate)
    else:
        exe = shutil.which("flow-state")

    # check: a flow-state CLI exists
    assert exe is not None, "flow-state CLI not found"

    return exe


@pytest.fixture
def ballistic_vehicle() -> Callable[..., Vehicle]:
    """Factory: a vehicle of mass 1000 kg, A = 1 m^2, with ballistic coefficient B and L/D."""

    def make(
        ballistic_coefficient: float = 1000.0,
        lift_to_drag: float = 0.0,
        mass: float = 1000.0,
        area: float = 1.0,
    ) -> Vehicle:
        """Vehicle with constant coefficients from B [kg/m^2] and L/D."""
        aero = ConstantAero.from_ballistic(mass, area, ballistic_coefficient, lift_to_drag)
        return Vehicle(mass=mass, aero=aero)

    return make


def deg(x: float) -> float:
    """Degrees to radians."""
    return np.radians(x)
