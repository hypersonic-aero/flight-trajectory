"""
Atmosphere models: static temperature, pressure and density versus altitude.

An atmosphere is any object with a ``name``, a ``citation`` and a call
``atmosphere(altitude) -> AtmosphereState`` that accepts a float or a numpy
array of geometric altitudes [m]. Three are provided:

- ``ReferenceAtmosphere("ussa76")``: US Standard Atmosphere 1976 from
  atmosphere-models (geometric altitude, -5 to 1000 km), library key ``noaa_1976``.
- ``ReferenceAtmosphere("cira86", latitude=..., month=...)``: the CIRA-86
  tables of atmosphere-models (0 to 120 km; Fleming et al. 1990, not yet in
  the library).
- ``ExponentialAtmosphere(density_sea_level, scale_height)``: an isothermal
  exponential atmosphere for verification, lecture notes Part I,
  eqs ``exponential_atmosphere`` and ``isothermal_layer``.
- ``Vacuum()``: no atmosphere.

Below the bottom of a reference atmosphere the value at the bottom is used (the
integrator may evaluate trial stages below the ground before the ground-impact
event stops it). Above its top the atmosphere is either an error
(``above_top="error"``, the default) or a vacuum (``above_top="vacuum"``:
zero density and pressure, temperature undefined).
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable

import numpy as np
from atmosphere_models import available_atmosphere_models, get_atmosphere_model
from gas_models.constants import R_AIR

from flight_trajectory.constants import STANDARD_GRAVITY


# --------------------------------------------------
# result of an atmosphere call
# --------------------------------------------------
@dataclass(frozen=True, slots=True)
class AtmosphereState:
    """
    Static atmosphere at one or more geometric altitudes.

    Attributes:
        altitude: Geometric altitude [m].
        temperature: Static temperature [K]; NaN where it is undefined (vacuum).
        pressure: Static pressure [Pa].
        density: Density [kg/m^3].
    """

    altitude: np.ndarray
    temperature: np.ndarray
    pressure: np.ndarray
    density: np.ndarray


# --------------------------------------------------
# protocol
# --------------------------------------------------
@runtime_checkable
class AtmosphereModel(Protocol):
    """What the integrator needs of an atmosphere: a name, a citation, a call and a description."""

    name: str
    citation: str

    def __call__(self, altitude: float | np.ndarray) -> AtmosphereState:
        """Atmosphere at geometric altitude(s) [m]."""
        ...

    def describe(self) -> dict:
        """Model choice for the provenance."""
        ...


# --------------------------------------------------
# reference atmospheres of atmosphere-models (US76, CIRA86)
# --------------------------------------------------

# library keys of the models' sources (docs/references.md); CIRA86's source is
# known but not yet in the library
_REFERENCE_CITATIONS = {
    "ussa76": "noaa_1976",
    "cira86": "TODO(ref): CIRA-86 tables of Fleming et al. (1990), through atmosphere-models",
}


class ReferenceAtmosphere:
    """
    A standard or reference atmosphere of atmosphere-models, called with geometric altitude.

    The valid altitude range is the model's own (``altitude_range``): -5 to
    1000 km for US76, 0 to 120 km for CIRA86.

    Args:
        model: "ussa76" or "cira86".
        above_top: "error" (raise above the model's top) or "vacuum" (zero
            density and pressure, NaN temperature above it).
        **options: Model options passed to atmosphere-models (CIRA86: latitude
            [deg], month 1-12).
    """

    def __init__(self, model: str = "ussa76", above_top: str = "error", **options: float) -> None:
        # check
        key = model.lower()
        if key not in available_atmosphere_models():
            raise ValueError(f"unknown atmosphere model '{model}', use ussa76 or cira86")
        if above_top not in ("error", "vacuum"):
            raise ValueError("above_top must be 'error' or 'vacuum'")

        # store
        self.name = key
        self.options = dict(options)
        self.above_top = above_top
        self.citation = _REFERENCE_CITATIONS[key]
        self._model = get_atmosphere_model(key, **options)
        self.bottom, self.top = self._model.altitude_range

    def __call__(self, altitude: float | np.ndarray) -> AtmosphereState:
        """Atmosphere at geometric altitude(s) [m]; arrays are passed to atmosphere-models at once."""

        # flat array of altitudes
        z = np.atleast_1d(np.asarray(altitude, dtype=float))
        temp = np.full(z.shape, np.nan)
        pres = np.zeros(z.shape)
        dens = np.zeros(z.shape)

        # inside the model: one array call to atmosphere-models
        inside = z <= self.top
        if self.above_top == "error" and not np.all(inside):
            raise ValueError(
                f"altitude {z.max():g} m is above the top of {self.name} ({self.top:g} m); "
                "set above_top = 'vacuum' to treat it as vacuum"
            )
        if np.any(inside):
            # below the bottom of the model (-5 km for US76) the value at the bottom is
            # used: the integrator evaluates trial stages slightly past the ground
            # before the ground-impact event ends the run
            state = self._model(np.maximum(z[inside], self.bottom))
            temp[inside] = state.temp
            pres[inside] = state.pres
            dens[inside] = state.dens

        result = AtmosphereState(z, temp, pres, dens)
        return result

    def describe(self) -> dict:
        """Model choice for the provenance."""
        return {
            "model": self.name,
            "options": self.options,
            "above_top": self.above_top,
            "valid_range_m": [self.bottom, self.top],
            "citation": self.citation,
            "implementation": "atmosphere_models",
        }


# --------------------------------------------------
# exponential atmosphere (verification only)
# --------------------------------------------------
class ExponentialAtmosphere:
    """
    Isothermal exponential atmosphere, rho = rho_sl exp(-H/H_s).

    Lecture notes Part I, Sec. "Atmosphere and Flight Corridor",
    eq ``exponential_atmosphere``. The temperature is the one of the isothermal
    atmosphere with this scale height, T = g0 H_s / R (eq ``isothermal_layer``,
    H_s = R T / g0), with the gas constant R*/M0 of US76 (gas_models R_AIR);
    the pressure is p = rho R T. Temperature and pressure matter only for the
    Mach number; the verification cases use the density alone.

    Args:
        density_sea_level: rho_sl [kg/m^3].
        scale_height: H_s [m].
    """

    def __init__(self, density_sea_level: float = 1.225, scale_height: float = 7200.0) -> None:
        # check
        if density_sea_level <= 0.0 or scale_height <= 0.0:
            raise ValueError("density_sea_level and scale_height must be positive")

        # store
        self.name = "exponential"
        self.density_sea_level = float(density_sea_level)
        self.scale_height = float(scale_height)
        self.temperature = STANDARD_GRAVITY * self.scale_height / R_AIR
        self.citation = "lecture notes Part I, eqs exponential_atmosphere, isothermal_layer"

    def __call__(self, altitude: float | np.ndarray) -> AtmosphereState:
        """Atmosphere at geometric altitude(s) [m]."""

        # flat array of altitudes
        z = np.atleast_1d(np.asarray(altitude, dtype=float))

        # density from the exponential law, constant temperature, pressure from the gas law
        dens = self.density_sea_level * np.exp(-z / self.scale_height)
        temp = np.full(z.shape, self.temperature)
        pres = dens * R_AIR * temp

        state = AtmosphereState(z, temp, pres, dens)
        return state

    def describe(self) -> dict:
        """Model choice for the provenance."""
        return {
            "model": self.name,
            "density_sea_level": self.density_sea_level,
            "scale_height": self.scale_height,
            "temperature": self.temperature,
            "citation": self.citation,
        }


# --------------------------------------------------
# no atmosphere
# --------------------------------------------------
class Vacuum:
    """No atmosphere: zero density and pressure, undefined temperature."""

    name = "none"
    citation = ""

    def __call__(self, altitude: float | np.ndarray) -> AtmosphereState:
        """Vacuum at any altitude."""

        # zero density and pressure, NaN temperature, one value per altitude
        z = np.atleast_1d(np.asarray(altitude, dtype=float))
        state = AtmosphereState(z, np.full(z.shape, np.nan), np.zeros(z.shape), np.zeros(z.shape))

        return state

    def describe(self) -> dict:
        """Model choice for the provenance."""
        return {"model": self.name}
