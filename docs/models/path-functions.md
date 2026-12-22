# Path functions

A path function is a callable $f(t, \text{state}, \text{conditions}) \to$ float:

- `t`: time [s]
- `state`: a `PointState` with `radius`, `longitude`, `latitude`, `speed`,
  `flight_path_angle`, `heading`, `altitude` and `downrange` (angles in rad;
  on the spherical models `downrange` is NaN during the integration, and on
  the flat model the spherical fields are NaN)
- `conditions`: a `Conditions` with the free stream (`density`, `pressure`,
  `temperature`, `sound_speed`, `mach`, `viscosity`, `unit_reynolds`,
  `dynamic_pressure`), the aero coefficients, the bank angle and the lift and
  drag accelerations

Each path function, wrapped in a `PathFunction`, can be

- **recorded**: a column `<name>` in the history (`record`, default on for a
  `PathFunction`, off for the built-ins, whose values are history columns
  already);
- **integrated**: $\int f\,dt$ is carried as an extra state of the ODE, so it is
  as accurate as the trajectory itself (`integrate`, column `<name>_integral`;
  `integral_scale` sets the size of the integral for the absolute tolerance);
- **stopped on**: a terminal event when $f$ (`stop_above`, `stop_below`) or its
  integral (`integral_stop_above`, `integral_stop_below`) crosses a value. The
  event is named `<name>_above_<value>`, `<name>_below_<value>`,
  `<name>_integral_above_<value>` or `<name>_integral_below_<value>`.

No path function can overwrite a column of the history. `Trajectory` raises
a `ValueError` naming both when a path function's column (`<name>` if
recorded, `<name>_integral` if integrated) equals a history column or the
column of another path function, and when two path functions share a name.

## Built-ins (usable from the TOML)

| name | $f$ | unit | history column with the same value |
|---|---|---|---|
| `dynamic_pressure` | $q = \tfrac12\rho V^2$ | Pa | `dynamic_pressure_pa` |
| `deceleration_g` | $D/(m g_0)$, $g_0 = 9.80665$ m/s² (`noaa_1976`) | – | `deceleration_g` |
| `mach` | $M = V/a$ (0 in vacuum, where it is undefined) | – | `mach` (NaN in vacuum) |

The built-ins are integrated or stopped on, never recorded: the case file has
no `record` key, and `builtin(name)` leaves `record` off.

There are no heating models in this release; stagnation-point heating (for
example from flow-theory) is meant to plug in as a path function.

## User-defined path functions (Python)

```python
from flight_trajectory.case import read_case, build_trajectory
from flight_trajectory.pathfunctions import PathFunction

def heat_load_proxy(t, state, conditions):
    return conditions.density ** 0.5 * state.speed ** 3   # generic, unit-free

pf = PathFunction("heat_proxy", heat_load_proxy, unit="-", integrate=True,
                  integral_scale=1e12)
trajectory, initial = build_trajectory(read_case("case.toml"), extra_path_functions=[pf])
result = trajectory.run(initial)
```

Verification case 4 checks the hook with $f = 1$ (integral $= t - t_0$) and
$f = V\sin\Gamma$ (integral $= H - H_0$).
