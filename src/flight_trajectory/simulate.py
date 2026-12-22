"""
Trajectory integration: the model, the integration and its result.

``Trajectory`` assembles planet, atmosphere, vehicle, bank control and path
functions into the right-hand side of the ODE and integrates it with
``scipy.integrate.solve_ivp`` (dense output). ``Result`` evaluates the dense
solution: time histories, terminal and recorded events, detected peaks
(dynamic pressure, deceleration) and points where a quantity takes a value.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

import dataclasses
import logging
import time as _time
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
from numpy.typing import ArrayLike
from scipy.integrate import solve_ivp
from scipy.optimize import OptimizeResult, brentq, minimize_scalar

from flight_trajectory.aero import AeroModel
from flight_trajectory.atmosphere import AtmosphereModel
from flight_trajectory.constants import EARTH_RADIUS, STANDARD_GRAVITY
from flight_trajectory.control import BankSchedule
from flight_trajectory.eom import (
    Planet,
    altitude_of,
    flat_rhs,
    specific_energy,
    speed_of,
    spherical_rhs,
)
from flight_trajectory.freestream import Conditions, free_stream
from flight_trajectory.pathfunctions import PathFunction, PointState, path_function_columns

# package logger (debug output; the CLI's --verbose switches it on)
logger = logging.getLogger(__name__)

# scales of the state components for the absolute tolerance
_LENGTH_SCALE = EARTH_RADIUS
_SPEED_SCALE = 1000.0

# an event function of solve_ivp: f(t, y) -> value whose zero is the event
EventFunction = Callable[[float, np.ndarray], float]

# quantities whose global maximum each run reports: (quantity, label of the peak)
PEAK_QUANTITIES = (
    ("dynamic_pressure", "peak_dynamic_pressure"),
    ("deceleration", "peak_deceleration"),
)

# unit of each column of Result.history, in its order; a new column needs an entry
# here (the result file lists the units, the .dat and the plots convert from them).
# Path functions add their own columns with the unit they declare.
HISTORY_UNITS = {
    "time_s": "s",
    "altitude_m": "m",
    "speed_m_s": "m/s",
    "flight_path_angle_deg": "deg",
    "heading_deg": "deg",
    "latitude_deg": "deg",
    "longitude_deg": "deg",
    "radius_m": "m",
    "downrange_m": "m",
    "crossrange_m": "m",
    "density_kg_m3": "kg/m^3",
    "pressure_pa": "Pa",
    "temperature_k": "K",
    "sound_speed_m_s": "m/s",
    "mach": "-",
    "viscosity_pa_s": "Pa s",
    "unit_reynolds_1_m": "1/m",
    "dynamic_pressure_pa": "Pa",
    "lift_coefficient": "-",
    "drag_coefficient": "-",
    "lift_to_drag": "-",
    "bank_angle_deg": "deg",
    "angle_of_attack_deg": "deg",
    "deceleration_m_s2": "m/s^2",
    "deceleration_g": "g0",
    "lift_acceleration_m_s2": "m/s^2",
    "specific_energy_j_kg": "J/kg",
}


# --------------------------------------------------
# inputs
# --------------------------------------------------
@dataclass(slots=True)
class Vehicle:
    """
    Point-mass vehicle.

    Attributes:
        mass: m [kg], constant.
        aero: Aero model (``flight_trajectory.aero.AeroModel``).
        angle_of_attack: alpha [rad], passed to the aero model.
        nose_radius: Nose radius [m]; metadata for downstream heating.
        reference_length: Length [m] for the Reynolds number passed to the aero
            model and for ``lref`` of the extracted condition files.
    """

    mass: float
    aero: AeroModel
    angle_of_attack: float = 0.0
    nose_radius: float | None = None
    reference_length: float | None = None

    def describe(self) -> dict:
        """Vehicle for the provenance."""

        # aero models from Python need not describe themselves
        if hasattr(self.aero, "describe"):
            aero = self.aero.describe()
        else:
            aero = {"model": "custom"}

        description = {
            "mass": self.mass,
            "reference_area": self.aero.reference_area,
            "angle_of_attack_deg": float(np.degrees(self.angle_of_attack)),
            "nose_radius": self.nose_radius,
            "reference_length": self.reference_length,
            "aero": aero,
        }
        return description


@dataclass(slots=True)
class InitialState:
    """
    Initial state. Angles in rad.

    Attributes:
        altitude: H [m].
        speed: V [m/s], relative to the rotating Earth.
        flight_path_angle: Gamma [rad], positive up.
        heading: psi [rad], from north, clockwise positive (spherical models only).
        latitude: phi [rad] (spherical models only).
        longitude: theta [rad] (spherical models only).
        time: t0 [s].
    """

    altitude: float
    speed: float
    flight_path_angle: float
    heading: float = np.pi / 2.0
    latitude: float = 0.0
    longitude: float = 0.0
    time: float = 0.0


@dataclass(slots=True)
class Integrator:
    """
    Integrator settings.

    Attributes:
        method: A ``solve_ivp`` method (RK45, DOP853, Radau, LSODA, ...).
        rtol: Relative tolerance.
        atol: Absolute tolerance relative to the scale of each state
            (lengths: R_E, speed: 1000 m/s, angles: 1 rad, path-function
            integrals: their integral_scale).
        max_step: Largest step [s].
        max_time: Largest duration of the integration [s] (terminal).
    """

    method: str = "DOP853"
    rtol: float = 1e-10
    atol: float = 1e-10
    max_step: float = np.inf
    max_time: float = 10000.0

    def describe(self) -> dict:
        """Settings for the provenance."""

        # an unlimited step is written as null (JSON has no infinity)
        if np.isfinite(self.max_step):
            max_step = self.max_step
        else:
            max_step = None

        description = {
            "solver": "scipy.integrate.solve_ivp",
            "method": self.method,
            "rtol": self.rtol,
            "atol": self.atol,
            "atol_scales": {"length_m": _LENGTH_SCALE, "speed_m_s": _SPEED_SCALE, "angle_rad": 1.0},
            "max_step": max_step,
            "max_time": self.max_time,
        }
        return description


@dataclass(slots=True)
class Events:
    """
    Terminal events (besides the path-function thresholds and the maximum time).

    Attributes:
        ground: Stop at ground impact, H = 0.
        altitude_floor: Stop when H falls through this value [m].
        speed_floor: Stop when V falls through this value [m/s].
        mach_floor: Stop when the Mach number falls through this value.
        altitude_ceiling: Stop when H rises through this value [m].
    """

    ground: bool = True
    altitude_floor: float | None = None
    speed_floor: float | None = 1.0
    mach_floor: float | None = None
    altitude_ceiling: float | None = None

    def describe(self) -> dict:
        """Settings for the provenance."""
        description = dataclasses.asdict(self)
        return description


# --------------------------------------------------
# trajectory model
# --------------------------------------------------
class Trajectory:
    """
    A trajectory model: planet, atmosphere, vehicle, control and path functions.

    Args:
        planet: ``Planet``.
        atmosphere: Atmosphere model (``flight_trajectory.atmosphere``).
        vehicle: ``Vehicle``.
        control: ``BankSchedule`` (default: zero bank).
        path_functions: List of ``PathFunction``.
        integrator: ``Integrator`` settings.
        events: ``Events``.

    Raises:
        ValueError: Two path functions have the same name, or a path function's
            column (``<name>`` when recorded, ``<name>_integral`` when integrated)
            equals a column of the time history or another path function's column.
    """

    def __init__(
        self,
        planet: Planet,
        atmosphere: AtmosphereModel,
        vehicle: Vehicle,
        control: BankSchedule | None = None,
        path_functions: list[PathFunction] | None = None,
        integrator: Integrator | None = None,
        events: Events | None = None,
    ) -> None:
        # store, with defaults for the optional parts
        self.planet = planet
        self.atmosphere = atmosphere
        self.vehicle = vehicle
        self.control = control or BankSchedule.constant(0.0)
        self.path_functions = list(path_functions or [])
        self.integrator = integrator or Integrator()
        self.events = events or Events()

        # layout of the ODE state: the physical state, then the integrals
        self.n_physical = 6 if planet.spherical else 4
        self.integrated = [pf for pf in self.path_functions if pf.integrate]

        # check: the names become event names, so they must be unique
        seen_names = set()
        for pf in self.path_functions:
            if pf.name in seen_names:
                raise ValueError(
                    f"path function names must be unique: '{pf.name}' is registered twice"
                )
            seen_names.add(pf.name)

        # check: no path function column may overwrite a history column or the
        # column of another path function (owner: column -> who writes it)
        owner = {column: "the time history" for column in HISTORY_UNITS}
        for pf in self.path_functions:
            for column in path_function_columns(pf):
                if column in owner:
                    raise ValueError(
                        f"path function '{pf.name}' writes the column '{column}', "
                        f"which is already a column of {owner[column]}"
                    )
                owner[column] = f"path function '{pf.name}'"

    # --------------------------------------------------
    # state helpers
    # --------------------------------------------------
    def initial_vector(self, initial: InitialState) -> np.ndarray:
        """ODE state vector at the start (integrals start at zero)."""

        # physical state in the layout of the planet model
        if self.planet.spherical:
            y = [
                self.planet.radius + initial.altitude,
                initial.longitude,
                initial.latitude,
                initial.speed,
                initial.flight_path_angle,
                initial.heading,
            ]
        else:
            y = [0.0, initial.altitude, initial.speed, initial.flight_path_angle]

        # append the integrals
        y0 = np.array(y + [0.0] * len(self.integrated), dtype=float)
        return y0

    def tolerance_vector(self) -> np.ndarray:
        """Absolute tolerances of the ODE state components."""

        # scale of each physical state component
        if self.planet.spherical:
            scale = [_LENGTH_SCALE, 1.0, 1.0, _SPEED_SCALE, 1.0, 1.0]
        else:
            scale = [_LENGTH_SCALE, _LENGTH_SCALE, _SPEED_SCALE, 1.0]

        # scale of each integral
        scale += [pf.integral_scale for pf in self.integrated]

        atol = self.integrator.atol * np.array(scale)
        return atol

    def point_state(self, y: np.ndarray) -> PointState:
        """Named state of an ODE state vector."""

        # components the planet model does not have are NaN
        nan = float("nan")
        if self.planet.spherical:
            state = PointState(
                radius=y[0],
                longitude=y[1],
                latitude=y[2],
                speed=y[3],
                flight_path_angle=y[4],
                heading=y[5],
                altitude=y[0] - self.planet.radius,
                downrange=nan,
            )
        else:
            state = PointState(
                radius=nan,
                longitude=nan,
                latitude=nan,
                speed=y[2],
                flight_path_angle=y[3],
                heading=nan,
                altitude=y[1],
                downrange=y[0],
            )

        return state

    # --------------------------------------------------
    # conditions at one point
    # --------------------------------------------------
    def conditions(self, t: float, y: np.ndarray) -> Conditions:
        """Free-stream conditions, aero coefficients, bank angle and accelerations at (t, y)."""

        # free stream
        h = float(altitude_of(self.planet, y))
        v = float(speed_of(self.planet, y))
        cond = free_stream(self.atmosphere, h, v)

        # bank angle
        cond.bank_angle = self.control(t, cond.mach)

        # aerodynamics only where there is air
        if cond.density > 0.0:
            # Reynolds number only if the vehicle has a reference length
            reynolds = None
            if self.vehicle.reference_length is not None:
                reynolds = cond.unit_reynolds * self.vehicle.reference_length
            cl, cd = self.vehicle.aero(
                cond.mach, self.vehicle.angle_of_attack, reynolds=reynolds, altitude=h
            )
            # forces per unit mass: q A C / m
            force = cond.dynamic_pressure * self.vehicle.aero.reference_area / self.vehicle.mass
            cond.lift_coefficient = cl
            cond.drag_coefficient = cd
            cond.lift_acceleration = force * cl
            cond.drag_acceleration = force * cd
        else:
            cond.lift_coefficient = 0.0
            cond.drag_coefficient = 0.0

        return cond

    # --------------------------------------------------
    # right-hand side
    # --------------------------------------------------
    def rhs(self, t: float, y: np.ndarray) -> np.ndarray:
        """Time derivative of the ODE state."""

        # conditions and forces
        cond = self.conditions(t, y)
        args = (self.planet, y, cond.lift_acceleration, cond.drag_acceleration, cond.bank_angle)

        # physical state
        if self.planet.spherical:
            dy = spherical_rhs(*args)
        else:
            dy = flat_rhs(*args)

        # integrals of the path functions
        if self.integrated:
            state = self.point_state(y)
            extra = [pf.func(t, state, cond) for pf in self.integrated]
            dy = np.concatenate([dy, extra])

        return dy

    # --------------------------------------------------
    # events
    # --------------------------------------------------
    def _event_functions(self) -> tuple[list[EventFunction], list[str]]:
        """
        Event functions for solve_ivp and their names.

        solve_ivp reads two attributes of each function: ``terminal`` (stop the
        integration at its zero) and ``direction`` (-1: only falling through
        zero, +1: only rising, 0: both). The names are the keys of
        ``Result.events``; a terminal event's name becomes the termination reason.
        """
        # registered functions and their names, in the same order
        planet = self.planet
        funcs, names = [], []

        def register(
            fun: EventFunction, name: str, terminal: bool = True, direction: int = 0
        ) -> None:
            """Mark an event function for solve_ivp and register it under name."""
            # solve_ivp reads these two attributes of the function itself
            fun.terminal = terminal
            fun.direction = direction
            funcs.append(fun)
            names.append(name)

        # terminal events of the Events settings
        events_cfg = self.events

        # ground impact: H falls through 0
        if events_cfg.ground:

            def ground_event(t: float, y: np.ndarray) -> float:
                """Altitude: zero at ground impact."""
                return altitude_of(planet, y)

            register(ground_event, "ground_impact", direction=-1)

        # altitude floor: H falls through it
        if events_cfg.altitude_floor is not None:
            floor = events_cfg.altitude_floor

            def floor_event(t: float, y: np.ndarray) -> float:
                """Altitude above the floor."""
                return altitude_of(planet, y) - floor

            register(floor_event, "altitude_floor", direction=-1)

        # altitude ceiling: H rises through it
        if events_cfg.altitude_ceiling is not None:
            ceiling = events_cfg.altitude_ceiling

            def ceiling_event(t: float, y: np.ndarray) -> float:
                """Altitude above the ceiling."""
                return altitude_of(planet, y) - ceiling

            register(ceiling_event, "altitude_ceiling", direction=1)

        # speed floor: V falls through it
        if events_cfg.speed_floor is not None:
            speed_min = events_cfg.speed_floor

            def speed_event(t: float, y: np.ndarray) -> float:
                """Speed above the floor."""
                return speed_of(planet, y) - speed_min

            register(speed_event, "speed_floor", direction=-1)

        # Mach floor: the Mach number falls through it (needs the free stream)
        if events_cfg.mach_floor is not None:
            mach_min = events_cfg.mach_floor

            def mach_event(t: float, y: np.ndarray) -> float:
                """Mach number above the floor; positive in vacuum, where it is undefined."""
                mach = self.conditions(t, y).mach
                if np.isfinite(mach):
                    value = mach - mach_min
                else:
                    value = 1.0
                return value

            register(mach_event, "mach_floor", direction=-1)

        # path-function thresholds: (threshold, direction, label) for rising and falling
        for pf in self.path_functions:
            thresholds = ((pf.stop_above, 1, "above"), (pf.stop_below, -1, "below"))
            for value, direction, label in thresholds:
                if value is None:
                    continue

                # pf and value are bound as defaults: a closure would see the last loop values
                def f_event(
                    t: float, y: np.ndarray, pf: PathFunction = pf, value: float = value
                ) -> float:
                    """Path function minus its threshold."""
                    return pf.func(t, self.point_state(y), self.conditions(t, y)) - value

                register(f_event, f"{pf.name}_{label}_{value:g}", direction=direction)

        # thresholds of the integrals: the integral is an ODE state, compared directly
        for k, pf in enumerate(self.integrated):
            index = self.n_physical + k
            thresholds = (
                (pf.integral_stop_above, 1, "above"),
                (pf.integral_stop_below, -1, "below"),
            )
            for value, direction, label in thresholds:
                if value is None:
                    continue

                def i_event(
                    t: float, y: np.ndarray, index: int = index, value: float = value
                ) -> float:
                    """Integral of a path function minus its threshold."""
                    return y[index] - value

                register(i_event, f"{pf.name}_integral_{label}_{value:g}", direction=direction)

        # recorded, not terminal: apogee (Gamma falls through zero)
        gamma_index = 4 if planet.spherical else 3

        def apogee_event(t: float, y: np.ndarray) -> float:
            """Flight-path angle."""
            return y[gamma_index]

        register(apogee_event, "apogee", terminal=False, direction=-1)

        return funcs, names

    # --------------------------------------------------
    # integration
    # --------------------------------------------------
    def run(self, initial: InitialState) -> Result:
        """
        Integrate from the initial state until a terminal event or the maximum time.

        Args:
            initial: Initial state.

        Returns:
            The result with the dense solution, the events and the termination reason.

        Raises:
            RuntimeError: solve_ivp failed (for example, the step size became too small).
        """

        # set-up
        y0 = self.initial_vector(initial)
        t0 = initial.time
        t1 = t0 + self.integrator.max_time
        funcs, names = self._event_functions()

        # debug output for devs
        logger.debug(
            "integrating %s from t = %g s to at most %g s, %d states, events %s",
            self.planet.model,
            t0,
            t1,
            y0.size,
            names,
        )

        # integrate
        start = _time.perf_counter()
        sol = solve_ivp(
            self.rhs,
            (t0, t1),
            y0,
            method=self.integrator.method,
            rtol=self.integrator.rtol,
            atol=self.tolerance_vector(),
            max_step=self.integrator.max_step,
            events=funcs,
            dense_output=True,
        )
        elapsed = _time.perf_counter() - start

        # check: solver failure (status 0 is the time limit, 1 a terminal event)
        if sol.status == -1:
            raise RuntimeError(f"integration failed: {sol.message}")

        # events: all recorded times by name
        events = {}
        for name, times in zip(names, sol.t_events):
            events[name] = [float(t) for t in times]

        # termination reason: the terminal event at the final time, else the time limit
        termination = "max_time"
        if sol.status == 1:
            for name, fun, times in zip(names, funcs, sol.t_events):
                # a terminal event whose last zero is the end of the solution ended the run
                occurred = len(times) > 0
                at_end = occurred and np.isclose(times[-1], sol.t[-1], rtol=0, atol=1e-9)
                if fun.terminal and at_end:
                    termination = name
                    break

        # debug output for devs
        logger.debug(
            "integration ended by %s at t = %g s: %d steps, %d rhs evaluations, %.3f s",
            termination,
            sol.t[-1],
            sol.t.size - 1,
            sol.nfev,
            elapsed,
        )

        result = Result(self, initial, sol, events, termination, elapsed)
        return result


# --------------------------------------------------
# result
# --------------------------------------------------
@dataclass(slots=True)
class Result:
    """
    Integrated trajectory with dense output.

    Attributes:
        model: The trajectory model that was integrated.
        initial: Its initial state.
        solution: The ``solve_ivp`` result (an ``OptimizeResult`` with ``t``,
            ``sol``, ``t_events``, ``nfev``).
        events: Event times by name (all recorded zeros).
        termination: Name of the terminal event, or "max_time".
        elapsed: Wall-clock time of the integration [s].
        peaks: Peaks by label ("peak_dynamic_pressure", "peak_deceleration"),
            each {"time": ..., "value": ...}; found after construction.
    """

    model: Trajectory
    initial: InitialState
    solution: OptimizeResult
    events: dict[str, list[float]]
    termination: str
    elapsed: float
    peaks: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        # find the peaks once, on the dense output
        self.peaks = self._find_peaks()

    # --------------------------------------------------
    # basic access
    # --------------------------------------------------
    @property
    def t_start(self) -> float:
        """Start time [s]."""
        return float(self.solution.t[0])

    @property
    def t_end(self) -> float:
        """End time [s]."""
        return float(self.solution.t[-1])

    def state(self, t: float | ArrayLike) -> np.ndarray:
        """ODE state at time(s) t from the dense output (shape (n_state,) or (n_state, n))."""
        y = self.solution.sol(t)
        return y

    def fine_times(self, subdivisions: int = 4) -> np.ndarray:
        """Solver step times with each step subdivided, for searching the dense output."""

        # k/subdivisions of the way through each step, k = 0 .. subdivisions-1, then the last time
        steps = self.solution.t
        parts = [
            steps[:-1] + (steps[1:] - steps[:-1]) * k / subdivisions for k in range(subdivisions)
        ]
        fine = np.concatenate(parts + [steps[-1:]])
        times = np.unique(fine)
        return times

    # --------------------------------------------------
    # time history
    # --------------------------------------------------
    def history(self, times: ArrayLike) -> dict[str, np.ndarray]:
        """
        Time history at the given times, as ordered columns (name -> array).

        Column names carry their unit. Angles are in degrees.
        """

        # states
        model = self.model
        planet = model.planet
        t = np.asarray(times, dtype=float)
        y = self.state(t)
        n = t.size

        # named state
        h = altitude_of(planet, y)
        v = speed_of(planet, y)
        if planet.spherical:
            r, lon, lat, gam, psi = y[0], y[1], y[2], y[4], y[5]
            downrange, crossrange = self._ground_track(lat, lon)
        else:
            # the flat model has no radius, position on the globe or heading
            r = np.full(n, np.nan)
            lon = np.full(n, np.nan)
            lat = np.full(n, np.nan)
            psi = np.full(n, np.nan)
            gam = y[3]
            downrange, crossrange = y[0], np.zeros(n)

        # free stream along the path (one atmosphere call)
        cond = free_stream(model.atmosphere, h, v)

        # aero, bank, accelerations and path functions point by point
        cl = np.zeros(n)
        cd = np.zeros(n)
        bank = np.zeros(n)
        lift = np.zeros(n)
        drag = np.zeros(n)
        pf_values = {pf.name: np.zeros(n) for pf in model.path_functions if pf.record}
        for i in range(n):
            point_cond = model.conditions(t[i], y[:, i])
            cl[i] = point_cond.lift_coefficient
            cd[i] = point_cond.drag_coefficient
            bank[i] = point_cond.bank_angle
            lift[i] = point_cond.lift_acceleration
            drag[i] = point_cond.drag_acceleration
            if pf_values:
                state = model.point_state(y[:, i])
                for pf in model.path_functions:
                    if pf.record:
                        pf_values[pf.name][i] = pf.func(t[i], state, point_cond)

        # L/D where there is drag, NaN elsewhere (vacuum); the safe denominator avoids 0/0
        has_drag = cd > 0.0
        safe_cd = np.where(has_drag, cd, 1.0)
        with np.errstate(invalid="ignore", divide="ignore"):
            lod = np.where(has_drag, cl / safe_cd, np.nan)

        # columns
        cols = {
            "time_s": t,
            "altitude_m": h,
            "speed_m_s": v,
            "flight_path_angle_deg": np.degrees(gam),
            "heading_deg": np.degrees(psi),
            "latitude_deg": np.degrees(lat),
            "longitude_deg": np.degrees(lon),
            "radius_m": r,
            "downrange_m": downrange,
            "crossrange_m": crossrange,
            "density_kg_m3": cond.density,
            "pressure_pa": cond.pressure,
            "temperature_k": cond.temperature,
            "sound_speed_m_s": cond.sound_speed,
            "mach": cond.mach,
            "viscosity_pa_s": cond.viscosity,
            "unit_reynolds_1_m": cond.unit_reynolds,
            "dynamic_pressure_pa": cond.dynamic_pressure,
            "lift_coefficient": cl,
            "drag_coefficient": cd,
            "lift_to_drag": lod,
            "bank_angle_deg": np.degrees(bank),
            "angle_of_attack_deg": np.full(n, np.degrees(model.vehicle.angle_of_attack)),
            "deceleration_m_s2": drag,
            "deceleration_g": drag / STANDARD_GRAVITY,
            "lift_acceleration_m_s2": lift,
            "specific_energy_j_kg": specific_energy(planet, y),
        }
        # recorded path functions, then the integrals
        for name, values in pf_values.items():
            cols[name] = values
        for k, pf in enumerate(model.integrated):
            cols[f"{pf.name}_integral"] = y[model.n_physical + k]

        return cols

    def history_units(self) -> dict[str, str]:
        """
        Unit of each column of ``history``, in the same order.

        Returns:
            Column name -> unit: ``HISTORY_UNITS``, then the recorded path functions
            in their declared unit, then the integrals (unit times s; "s" for a
            dimensionless path function).
        """

        # the fixed columns
        units = dict(HISTORY_UNITS)

        # recorded path functions, then the integrals, as history() orders them
        # (Trajectory makes sure that none of them is named like a fixed column)
        model = self.model
        for pf in model.path_functions:
            if pf.record:
                units[pf.name] = pf.unit
        for pf in model.integrated:
            if pf.unit == "-":
                integral_unit = "s"
            else:
                integral_unit = f"{pf.unit} s"
            units[f"{pf.name}_integral"] = integral_unit

        return units

    def _ground_track(self, lat: np.ndarray, lon: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """
        Downrange and crossrange [m] over the surface, relative to the great
        circle through the initial point along the initial heading.

        Downrange is R_E times the angle along that great circle to the foot of
        the perpendicular from the point; crossrange is R_E times the angle from
        the great circle, positive to the right of the initial heading.
        """

        # unit vectors (Earth-fixed): initial position e0, initial direction d0
        initial = self.initial
        radius = self.model.planet.radius
        lat0, lon0, psi0 = initial.latitude, initial.longitude, initial.heading
        e0 = np.array([np.cos(lat0) * np.cos(lon0), np.cos(lat0) * np.sin(lon0), np.sin(lat0)])
        east = np.array([-np.sin(lon0), np.cos(lon0), 0.0])
        north = np.array([-np.sin(lat0) * np.cos(lon0), -np.sin(lat0) * np.sin(lon0), np.cos(lat0)])
        d0 = np.cos(psi0) * north + np.sin(psi0) * east
        right = np.cross(d0, e0)

        # points: unit position vectors (3, n), their angle along and off the great circle
        positions = np.array([np.cos(lat) * np.cos(lon), np.cos(lat) * np.sin(lon), np.sin(lat)])
        along = np.unwrap(np.arctan2(d0 @ positions, e0 @ positions))
        across = np.arcsin(np.clip(right @ positions, -1.0, 1.0))

        # arc lengths over the surface
        downrange = radius * along
        crossrange = radius * across
        return downrange, crossrange

    # --------------------------------------------------
    # scalar quantities along the trajectory
    # --------------------------------------------------
    def quantity(self, name: str, t: float) -> float:
        """
        A quantity at time t: time, altitude, speed, mach, dynamic_pressure, deceleration.

        Args:
            name: Key of ``QUANTITIES``.
            t: Time [s].

        Returns:
            The value at t, from the dense output.

        Raises:
            ValueError: Unknown quantity.
        """

        # check
        if name not in QUANTITIES:
            raise ValueError(f"unknown quantity '{name}'")

        # evaluate the state, then the quantity
        y = self.state(t)
        value = QUANTITIES[name](self.model, t, y)

        return value

    # --------------------------------------------------
    # peaks
    # --------------------------------------------------
    def _find_peaks(self) -> dict:
        """Global maxima of dynamic pressure and deceleration, refined on the dense output."""
        # search grid: the solver steps, subdivided
        peaks = {}
        times = self.fine_times()
        for name, label in PEAK_QUANTITIES:
            # largest value on the fine grid (none in vacuum)
            values = np.array([self.quantity(name, t) for t in times])
            if not np.any(values > 0.0):
                continue
            i = int(np.argmax(values))
            # refine between the grid neighbours of the largest value
            lo, hi = times[max(i - 1, 0)], times[min(i + 1, times.size - 1)]
            t_peak, v_peak = times[i], values[i]
            if hi > lo:
                t_peak, v_peak = self._refine_peak(name, lo, hi, t_peak, v_peak)
            peaks[label] = {"time": float(t_peak), "value": float(v_peak)}
        return peaks

    def _refine_peak(
        self, name: str, lo: float, hi: float, t_peak: float, v_peak: float
    ) -> tuple[float, float]:
        """
        Refine a maximum between lo and hi.

        The time where the central-difference derivative of the quantity
        vanishes is found with brentq: a root is located to machine precision,
        whereas the location of a flat maximum found by comparing values is only
        good to about the square root of machine epsilon. Falls back to a bounded
        scalar maximization if the derivative does not change sign.

        Args:
            name: Quantity (a key of ``QUANTITIES``).
            lo: Lower end of the search interval [s].
            hi: Upper end of the search interval [s].
            t_peak: Time of the largest grid value [s].
            v_peak: The largest grid value.

        Returns:
            (time, value) of the refined maximum; the grid maximum if refining
            did not improve on it.
        """
        # step of the central difference: 1e-3 of the bracket
        delta = 1e-3 * (hi - lo)

        def slope(s: float) -> float:
            """Central-difference derivative of the quantity at s."""
            return (self.quantity(name, s + delta) - self.quantity(name, s - delta)) / (2.0 * delta)

        def negative(s: float) -> float:
            """Minus the quantity at s, for the minimizer."""
            return -self.quantity(name, s)

        # root of the slope if it changes sign inside, else bounded maximization;
        # the bracket stays delta inside the run so the differences use the dense output only
        t_low = max(lo, self.t_start + delta)
        t_high = min(hi, self.t_end - delta)
        sign_change = t_high > t_low and slope(t_low) > 0.0 and slope(t_high) < 0.0
        if sign_change:
            t_new = brentq(slope, t_low, t_high, xtol=1e-12, rtol=4.0 * np.finfo(float).eps)
        else:
            search = minimize_scalar(negative, bounds=(lo, hi), method="bounded")
            t_new = float(search.x)

        # keep the refined point unless it is lower than the grid maximum
        v_new = self.quantity(name, t_new)
        if v_new >= v_peak * (1.0 - 1e-12):
            refined = (float(t_new), float(v_new))
        else:
            refined = (float(t_peak), float(v_peak))

        return refined

    # --------------------------------------------------
    # points where a quantity takes a value
    # --------------------------------------------------
    def crossings(self, name: str, value: float) -> list[float]:
        """All times where the quantity (altitude, speed, mach, time) equals value."""
        found = []

        # time: the value itself, if inside the run
        if name == "time":
            if self.t_start <= value <= self.t_end:
                found.append(float(value))

        # other quantities: sign changes on the fine grid, refined with brentq
        else:

            def residual(s: float) -> float:
                """Quantity minus the value at s."""
                return self.quantity(name, s) - value

            times = self.fine_times()
            diff = np.array([self.quantity(name, t) for t in times]) - value
            for i in range(times.size - 1):
                # difference at both ends of the interval; NaN (vacuum Mach) is skipped
                left, right = diff[i], diff[i + 1]
                if not (np.isfinite(left) and np.isfinite(right)):
                    continue
                # exactly on the value at the left end, or a sign change inside
                if left == 0.0:
                    found.append(float(times[i]))
                elif left * right < 0.0:
                    found.append(brentq(residual, times[i], times[i + 1], xtol=1e-9))
            # the last grid point is not the start of an interval
            if diff.size and diff[-1] == 0.0:
                found.append(float(times[-1]))

        return found

    def event_time(self, name: str) -> float:
        """
        Time of a named event: start, end, termination, apogee, a peak or a recorded event.

        Args:
            name: Event name.

        Returns:
            Its time [s]; the first one for an event recorded several times.

        Raises:
            ValueError: The event does not occur in this run.
        """

        # registry of the named times; later entries take precedence over earlier ones:
        # the recorded events (first occurrence), the peaks, then start and end
        named_times = {key: times[0] for key, times in self.events.items() if times}
        for label, peak in self.peaks.items():
            named_times[label] = peak["time"]
        named_times["start"] = self.t_start
        named_times["end"] = self.t_end
        named_times["termination"] = self.t_end

        # check
        if name not in named_times:
            raise ValueError(f"no event '{name}' in this run")

        time = named_times[name]
        return time

    def summary(self) -> dict:
        """Termination, events and peaks, for the output."""
        summary = {
            "termination": self.termination,
            "t_start": self.t_start,
            "t_end": self.t_end,
            "events": self.events,
            "peaks": self.peaks,
            "n_steps": int(self.solution.t.size - 1),
            "n_rhs_evaluations": int(self.solution.nfev),
            "elapsed_s": self.elapsed,
        }
        return summary


# --------------------------------------------------
# registry of scalar quantities (Result.quantity, Result.crossings, peaks)
# --------------------------------------------------
def _quantity_time(model: Trajectory, t: float, y: np.ndarray) -> float:
    """Time [s]."""
    return float(t)


def _quantity_altitude(model: Trajectory, t: float, y: np.ndarray) -> float:
    """Altitude H [m]."""
    return float(altitude_of(model.planet, y))


def _quantity_speed(model: Trajectory, t: float, y: np.ndarray) -> float:
    """Speed V [m/s]."""
    return float(speed_of(model.planet, y))


def _quantity_mach(model: Trajectory, t: float, y: np.ndarray) -> float:
    """Free-stream Mach number (NaN in vacuum)."""
    return float(model.conditions(t, y).mach)


def _quantity_dynamic_pressure(model: Trajectory, t: float, y: np.ndarray) -> float:
    """Dynamic pressure q [Pa]."""
    return float(model.conditions(t, y).dynamic_pressure)


def _quantity_deceleration(model: Trajectory, t: float, y: np.ndarray) -> float:
    """Deceleration by drag D/m [m/s^2]."""
    return float(model.conditions(t, y).drag_acceleration)


# name -> f(model, t, y); a new quantity needs only an entry here
QUANTITIES: dict[str, Callable[[Trajectory, float, np.ndarray], float]] = {
    "time": _quantity_time,
    "altitude": _quantity_altitude,
    "speed": _quantity_speed,
    "mach": _quantity_mach,
    "dynamic_pressure": _quantity_dynamic_pressure,
    "deceleration": _quantity_deceleration,
}
