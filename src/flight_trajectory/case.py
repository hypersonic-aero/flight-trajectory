"""
The TOML case file: schema, validation and conversion to model objects.

Units are SI, angles in degrees. Unknown keys are errors (a typo must not be
silently ignored). See the docs page "Input reference" for every key.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

import logging
import tomllib
from collections.abc import Callable
from importlib.resources import files
from pathlib import Path
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel, ConfigDict, Field, JsonValue, model_validator

from flight_trajectory import pathfunctions
from flight_trajectory.aero import ConstantAero, TableAero
from flight_trajectory.atmosphere import (
    AtmosphereModel,
    ExponentialAtmosphere,
    ReferenceAtmosphere,
    Vacuum,
)
from flight_trajectory.constants import (
    EARTH_GRAVITATIONAL_PARAMETER,
    EARTH_RADIUS,
    EARTH_ROTATION_RATE,
)
from flight_trajectory.control import BankSchedule
from flight_trajectory.eom import Planet
from flight_trajectory.pathfunctions import PathFunction
from flight_trajectory.simulate import Events, InitialState, Integrator, Trajectory, Vehicle

# package logger (debug output; the CLI's --verbose switches it on)
logger = logging.getLogger(__name__)

# default name of a case file: what init writes and run reads
DEFAULT_CONFIG = "trajectory.toml"


class _Strict(BaseModel):
    """Base model: unknown keys are errors."""

    model_config = ConfigDict(extra="forbid")


# --------------------------------------------------
# [vehicle]
# --------------------------------------------------
class AeroConfig(_Strict):
    """[vehicle.aero]: constant coefficients, B and L/D, or a table."""

    model: Literal["constant", "table"] = "constant"
    lift_coefficient: float | list[list[float]] | None = None
    drag_coefficient: float | list[list[float]] | None = None
    ballistic_coefficient: float | None = Field(default=None, gt=0.0)
    lift_to_drag: float | None = None
    mach: list[float] | None = None
    alpha: list[float] | None = None

    @model_validator(mode="after")
    def _check(self) -> AeroConfig:
        """Cross-field checks: one complete set of coefficients for the chosen model."""

        # constant: C_D (and C_L), or B (and L/D), as numbers
        if self.model == "constant":
            given_b = self.ballistic_coefficient is not None
            given_c = self.drag_coefficient is not None
            if given_b == given_c:
                raise ValueError(
                    "constant aero: give either drag_coefficient (and lift_coefficient) "
                    "or ballistic_coefficient (and lift_to_drag)"
                )
            if given_b and self.lift_coefficient is not None:
                raise ValueError(
                    "with ballistic_coefficient, give lift_to_drag, not lift_coefficient"
                )
            if given_c and self.lift_to_drag is not None:
                raise ValueError("with drag_coefficient, give lift_coefficient, not lift_to_drag")
            for value in (self.lift_coefficient, self.drag_coefficient):
                if isinstance(value, list):
                    raise ValueError("constant aero coefficients are numbers")

        # table: both axes and both tables, of matching shape
        else:
            if None in (self.mach, self.alpha, self.lift_coefficient, self.drag_coefficient):
                raise ValueError("table aero needs mach, alpha, lift_coefficient, drag_coefficient")
            for name in ("lift_coefficient", "drag_coefficient"):
                table = np.asarray(getattr(self, name), dtype=float)
                if table.shape != (len(self.mach), len(self.alpha)):
                    raise ValueError(f"{name} must have shape (len(mach), len(alpha))")
        return self


class VehicleConfig(_Strict):
    """[vehicle]."""

    mass: float = Field(gt=0.0)
    reference_area: float = Field(gt=0.0)
    nose_radius: float | None = Field(default=None, gt=0.0)
    reference_length: float | None = Field(default=None, gt=0.0)
    angle_of_attack: float = 0.0
    aero: AeroConfig


# --------------------------------------------------
# [initial]
# --------------------------------------------------
class InitialConfig(_Strict):
    """[initial]."""

    altitude: float
    speed: float = Field(gt=0.0)
    flight_path_angle: float = Field(ge=-90.0, le=90.0)
    heading: float = 90.0
    latitude: float = Field(default=0.0, ge=-90.0, le=90.0)
    longitude: float = 0.0
    time: float = 0.0


# --------------------------------------------------
# [planet]
# --------------------------------------------------
class AtmosphereConfig(_Strict):
    """[planet.atmosphere]."""

    model: Literal["ussa76", "cira86", "exponential", "none"] = "ussa76"
    above_top: Literal["error", "vacuum"] = "error"
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    month: int | None = Field(default=None, ge=1, le=12)
    density_sea_level: float | None = Field(default=None, gt=0.0)
    scale_height: float | None = Field(default=None, gt=0.0)

    @model_validator(mode="after")
    def _check(self) -> AtmosphereConfig:
        """Cross-field checks: each model's options only with that model."""

        # check
        if self.model != "cira86" and (self.latitude is not None or self.month is not None):
            raise ValueError("latitude and month are options of cira86 only")
        if self.model != "exponential" and (
            self.density_sea_level is not None or self.scale_height is not None
        ):
            raise ValueError("density_sea_level and scale_height are options of exponential only")
        if self.model == "exponential" and (
            self.density_sea_level is None or self.scale_height is None
        ):
            raise ValueError("the exponential atmosphere needs density_sea_level and scale_height")
        return self


class PlanetConfig(_Strict):
    """[planet]."""

    # the models of eom.PLANET_MODELS: a new model needs an entry in both

    model: Literal["spherical-rotating", "spherical-nonrotating", "flat-nonrotating"] = (
        "spherical-rotating"
    )
    gravity: bool = True
    radius: float = Field(default=EARTH_RADIUS, gt=0.0)
    gravitational_parameter: float = Field(default=EARTH_GRAVITATIONAL_PARAMETER, gt=0.0)
    rotation_rate: float = EARTH_ROTATION_RATE
    atmosphere: AtmosphereConfig = AtmosphereConfig()


# --------------------------------------------------
# [control]
# --------------------------------------------------
class ControlConfig(_Strict):
    """[control]: constant bank angle, or a schedule in time or Mach."""

    # the variables of control.BankSchedule: a new one needs an entry in both

    variable: Literal["constant", "time", "mach"] = "constant"
    bank: float | list[float] = 0.0
    points: list[float] | None = None

    @model_validator(mode="after")
    def _check(self) -> ControlConfig:
        """Cross-field checks: a number for a constant bank angle, two equal lists for a schedule."""

        # check
        if self.variable == "constant":
            if isinstance(self.bank, list) or self.points is not None:
                raise ValueError("a constant bank angle is one number, without points")
        else:
            if not isinstance(self.bank, list) or self.points is None:
                raise ValueError("a bank schedule needs lists points and bank")
            if len(self.points) != len(self.bank):
                raise ValueError("points and bank need the same length")
        return self


# --------------------------------------------------
# [integrator]
# --------------------------------------------------
class EventsConfig(_Strict):
    """[integrator.events]."""

    ground: bool = True
    altitude_floor: float | None = None
    altitude_ceiling: float | None = None
    speed_floor: float | None = Field(default=1.0, ge=0.0)
    mach_floor: float | None = Field(default=None, ge=0.0)


class IntegratorConfig(_Strict):
    """[integrator]."""

    method: Literal["RK45", "RK23", "DOP853", "Radau", "BDF", "LSODA"] = "DOP853"
    rtol: float = Field(default=1e-10, gt=0.0)
    atol: float = Field(default=1e-10, gt=0.0)
    max_step: float | None = Field(default=None, gt=0.0)
    max_time: float = Field(default=10000.0, gt=0.0)
    events: EventsConfig = EventsConfig()


# --------------------------------------------------
# [[path_functions]]
# --------------------------------------------------
class PathFunctionConfig(_Strict):
    """[[path_functions]]: a built-in path function and its settings."""

    # the keys of pathfunctions.BUILTIN: a new built-in needs an entry in both

    name: Literal["dynamic_pressure", "deceleration_g", "mach"]
    integrate: bool = False
    stop_above: float | None = None
    stop_below: float | None = None
    integral_stop_above: float | None = None
    integral_stop_below: float | None = None
    integral_scale: float = Field(default=1.0, gt=0.0)

    @model_validator(mode="before")
    @classmethod
    def _no_record(cls, data: Any) -> Any:
        """Name the key record with the history column that holds the value, instead of the generic extra-key error."""

        # check: a built-in's value is a history column already, so there is nothing to record
        if isinstance(data, dict) and "record" in data:
            name = data.get("name")
            if name in pathfunctions.BUILTIN:
                column = pathfunctions.history_column(name)
                where = f"the value of {name} is in the history as {column}"
            else:
                where = "the values of the built-in path functions are in the history"
            raise ValueError(f"record is not a [[path_functions]] key: {where}")
        return data


# --------------------------------------------------
# [output]
# --------------------------------------------------
class OutputConfig(_Strict):
    """[output]."""

    # "json" (<stem>.json, the result file) is always written; "dat" adds <stem>.dat
    sample_interval: float = Field(default=1.0, gt=0.0)
    formats: list[Literal["json", "dat"]] = ["json"]
    lref: float | None = Field(default=None, gt=0.0)

    @model_validator(mode="before")
    @classmethod
    def _no_points(cls, data: Any) -> Any:
        """Name the key [output] points with what replaces it, instead of the generic extra-key error."""

        # check: points come from `flight-trajectory extract`, not from the case file
        if isinstance(data, dict) and "points" in data:
            raise ValueError(
                "points is not an [output] key: extract points from the result with "
                "flight-trajectory extract --at quantity=value"
            )
        return data


# --------------------------------------------------
# the case file
# --------------------------------------------------
class CaseConfig(_Strict):
    """A complete case file."""

    meta: dict[str, JsonValue] | None = None
    vehicle: VehicleConfig
    initial: InitialConfig
    planet: PlanetConfig = PlanetConfig()
    control: ControlConfig = ControlConfig()
    integrator: IntegratorConfig = IntegratorConfig()
    path_functions: list[PathFunctionConfig] = []
    output: OutputConfig = OutputConfig()


def read_case(path: str | Path) -> CaseConfig:
    """
    Read and validate a TOML case file.

    Args:
        path: The case file.

    Returns:
        The validated case.

    Raises:
        OSError: The file cannot be read.
        tomllib.TOMLDecodeError: The file is not valid TOML.
        pydantic.ValidationError: A key is unknown, missing or out of range.
    """

    # read
    with open(path, "rb") as stream:
        data = tomllib.load(stream)

    # validate
    case = CaseConfig.model_validate(data)

    # debug output for devs
    logger.debug("read case %s", path)

    return case


def parse_case(text: str) -> CaseConfig:
    """Validate a case given as TOML text."""
    case = CaseConfig.model_validate(tomllib.loads(text))
    return case


def case_template() -> str:
    """
    The documented case file with every key (what ``flight-trajectory init`` writes).

    It lives in the package as ``templates/trajectory.toml``; a new key of the
    schema above belongs there too, with its comment.
    """
    text = files("flight_trajectory").joinpath("templates", DEFAULT_CONFIG).read_text()
    return text


# --------------------------------------------------
# conversion to model objects
# --------------------------------------------------
def _reference_atmosphere(config: AtmosphereConfig) -> AtmosphereModel:
    """US76 or CIRA86 from atmosphere-models; CIRA86 defaults to latitude 45 deg and month 1."""

    # model options: CIRA86 only
    options = {}
    if config.model == "cira86":
        if config.latitude is not None:
            latitude = config.latitude
        else:
            latitude = 45.0
        if config.month is not None:
            month = config.month
        else:
            month = 1
        options = {"latitude": latitude, "month": month}

    atmosphere = ReferenceAtmosphere(config.model, above_top=config.above_top, **options)
    return atmosphere


def _exponential_atmosphere(config: AtmosphereConfig) -> AtmosphereModel:
    """Isothermal exponential atmosphere (verification)."""
    atmosphere = ExponentialAtmosphere(config.density_sea_level, config.scale_height)
    return atmosphere


def _vacuum(config: AtmosphereConfig) -> AtmosphereModel:
    """No atmosphere."""
    atmosphere = Vacuum()
    return atmosphere


# [planet.atmosphere] model -> builder; a new atmosphere needs an entry here and
# in the Literal of AtmosphereConfig.model
ATMOSPHERE_BUILDERS: dict[str, Callable[[AtmosphereConfig], AtmosphereModel]] = {
    "ussa76": _reference_atmosphere,
    "cira86": _reference_atmosphere,
    "exponential": _exponential_atmosphere,
    "none": _vacuum,
}


def build_atmosphere(config: AtmosphereConfig) -> AtmosphereModel:
    """Atmosphere model of an [planet.atmosphere] table."""
    atmosphere = ATMOSPHERE_BUILDERS[config.model](config)
    return atmosphere


def build_vehicle(config: VehicleConfig) -> Vehicle:
    """Vehicle of a [vehicle] table (angles converted from degrees to radians)."""

    # aero model: constant from B and L/D, constant from C_L and C_D, or a table
    aero_cfg = config.aero
    if aero_cfg.model == "constant":
        if aero_cfg.ballistic_coefficient is not None:
            aero = ConstantAero.from_ballistic(
                config.mass,
                config.reference_area,
                aero_cfg.ballistic_coefficient,
                aero_cfg.lift_to_drag or 0.0,
            )
        else:
            aero = ConstantAero(
                aero_cfg.lift_coefficient or 0.0, aero_cfg.drag_coefficient, config.reference_area
            )
    else:
        aero = TableAero(
            aero_cfg.mach,
            np.radians(aero_cfg.alpha),
            aero_cfg.lift_coefficient,
            aero_cfg.drag_coefficient,
            config.reference_area,
        )

    # vehicle
    vehicle = Vehicle(
        mass=config.mass,
        aero=aero,
        angle_of_attack=np.radians(config.angle_of_attack),
        nose_radius=config.nose_radius,
        reference_length=config.reference_length,
    )
    return vehicle


def build_trajectory(
    case: CaseConfig, extra_path_functions: list[PathFunction] | None = None
) -> tuple[Trajectory, InitialState]:
    """
    Model and initial state of a case.

    Args:
        case: Validated case.
        extra_path_functions: Path functions registered from Python, added to the
            built-in ones of the case file.

    Returns:
        (model, initial state), with the angles of the case file in radians.
    """

    # planet and atmosphere
    planet_cfg = case.planet
    planet = Planet(
        model=planet_cfg.model,
        radius=planet_cfg.radius,
        gravitational_parameter=planet_cfg.gravitational_parameter,
        rotation_rate=planet_cfg.rotation_rate,
        gravity=planet_cfg.gravity,
    )
    atmosphere = build_atmosphere(planet_cfg.atmosphere)

    # control
    control_cfg = case.control
    if control_cfg.variable == "constant":
        control = BankSchedule.constant(np.radians(control_cfg.bank))
    else:
        control = BankSchedule(
            np.radians(control_cfg.bank), control_cfg.variable, control_cfg.points
        )

    # path functions: the built-in ones of the case file (never recorded: their values
    # are history columns already), then those from Python
    pfs = [
        pathfunctions.builtin(
            pf.name,
            record=False,
            integrate=pf.integrate,
            stop_above=pf.stop_above,
            stop_below=pf.stop_below,
            integral_stop_above=pf.integral_stop_above,
            integral_stop_below=pf.integral_stop_below,
            integral_scale=pf.integral_scale,
        )
        for pf in case.path_functions
    ]
    pfs += list(extra_path_functions or [])

    # integrator and events
    integrator_cfg = case.integrator
    if integrator_cfg.max_step is not None:
        max_step = integrator_cfg.max_step
    else:
        max_step = np.inf
    integrator = Integrator(
        method=integrator_cfg.method,
        rtol=integrator_cfg.rtol,
        atol=integrator_cfg.atol,
        max_step=max_step,
        max_time=integrator_cfg.max_time,
    )
    events = Events(**integrator_cfg.events.model_dump())

    # model
    model = Trajectory(
        planet, atmosphere, build_vehicle(case.vehicle), control, pfs, integrator, events
    )

    # initial state
    initial_cfg = case.initial
    initial = InitialState(
        altitude=initial_cfg.altitude,
        speed=initial_cfg.speed,
        flight_path_angle=np.radians(initial_cfg.flight_path_angle),
        heading=np.radians(initial_cfg.heading),
        latitude=np.radians(initial_cfg.latitude),
        longitude=np.radians(initial_cfg.longitude),
        time=initial_cfg.time,
    )

    return model, initial
