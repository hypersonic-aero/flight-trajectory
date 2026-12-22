# API

The library is organized in small modules; the CLI (`flight_trajectory.cli`:
`app.py`, `callbacks.py`, `errors.py` and one `cmd_<name>.py` per command) is a
thin layer over `flight_trajectory.output.run_case` and `extract`,
`flight_trajectory.plotting.plot_results`,
`flight_trajectory.case.case_template` and `flight_trajectory.examples`.
`flight_trajectory.plotting` is the only module that imports matplotlib (the
optional `[plot]` dependency).

Each module logs to its own logger (`logging.getLogger(__name__)`), children of
the package logger `flight_trajectory`; the CLI's `--verbose` sets that logger
to debug level. In a script, `logging.getLogger("flight_trajectory").setLevel(logging.DEBUG)`
with a handler does the same.

| module | contents |
|---|---|
| `flight_trajectory.constants` | `EARTH_RADIUS`, `EARTH_ROTATION_RATE`, `EARTH_GRAVITATIONAL_PARAMETER`, `EARTH_MEAN_RADIUS`, `STANDARD_GRAVITY`, `CITATIONS` |
| `flight_trajectory.eom` | `Planet`, `PLANET_MODELS`, `spherical_rhs`, `flat_rhs`, `altitude_of`, `speed_of`, `specific_energy` |
| `flight_trajectory.atmosphere` | `AtmosphereModel` (protocol), `AtmosphereState`, `ReferenceAtmosphere`, `ExponentialAtmosphere`, `Vacuum` |
| `flight_trajectory.freestream` | `Conditions`, `free_stream(atmosphere, altitude, speed)` |
| `flight_trajectory.aero` | `AeroModel` (protocol), `ConstantAero`, `TableAero` |
| `flight_trajectory.control` | `BankSchedule` |
| `flight_trajectory.pathfunctions` | `PointState`, `PathFunction`, `BUILTIN`, `builtin(name, **settings)` |
| `flight_trajectory.simulate` | `Vehicle`, `InitialState`, `Integrator`, `Events`, `Trajectory`, `Result`, `QUANTITIES`, `HISTORY_UNITS` |
| `flight_trajectory.case` | TOML schema (pydantic), `read_case`, `parse_case`, `build_trajectory`, `ATMOSPHERE_BUILDERS`, `DEFAULT_CONFIG`, `case_template` |
| `flight_trajectory.examples` | `list_examples`, `copy_example` |
| `flight_trajectory.results` | the result file: `result_document`, `write_result`, `read_result`, `ResultFile`, `SCHEMA_VERSION` |
| `flight_trajectory.output` | `run_case`, `extract`, `rerun`, `find_points`, `write_conditions`, `condition_folder_name`, `write_dat`, `read_dat`, `provenance` |
| `flight_trajectory.plotting` | `plot_results`, `load_runs`, `FIGURES` (needs matplotlib) |
| `flight_trajectory.analytic` | closed-form references for the verification cases |

## Building a trajectory in Python

```python
import numpy as np
from flight_trajectory.aero import ConstantAero
from flight_trajectory.atmosphere import ReferenceAtmosphere
from flight_trajectory.control import BankSchedule
from flight_trajectory.eom import Planet
from flight_trajectory.simulate import InitialState, Integrator, Trajectory, Vehicle

vehicle = Vehicle(mass=1000.0, aero=ConstantAero.from_ballistic(1000.0, 1.0, 13000.0, 2.6))
trajectory = Trajectory(
    planet=Planet("spherical-rotating"),
    atmosphere=ReferenceAtmosphere("ussa76"),
    vehicle=vehicle,
    control=BankSchedule.constant(0.0),
    integrator=Integrator(rtol=1e-9, atol=1e-9),
)
initial = InitialState(altitude=80e3, speed=6000.0, flight_path_angle=np.radians(-1.0))
result = trajectory.run(initial)
history = result.history(result.fine_times())
print(result.termination, result.peaks["peak_dynamic_pressure"])
```

Angles are in radians in the library. Every public function and class has a
docstring with its source.
