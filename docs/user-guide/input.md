# Input reference

A case is a TOML file with the tables `[vehicle]`, `[initial]`, `[planet]`,
`[control]`, `[integrator]` and `[output]`, an optional `[meta]` table and
optional `[[path_functions]]` entries. Unknown keys are errors. Angles are in
degrees, everything else in SI units. Only `[vehicle]` and `[initial]` are
required. `flight-trajectory init` writes a file with every key, documented;
keys that are commented out in it are optional or belong to another model:

```toml
--8<-- "src/flight_trajectory/templates/trajectory.toml"
```

The default name of a case file is `trajectory.toml`: `init` writes it and
`run` reads it unless `-c/--config` names another file. A case file has no
paths in it; the result file `<stem>.json` goes next to it, or into the
folder given on the command line (`run -o`).

## `[meta]`

Free key-value pairs, kept in the result file with the case text. `name` is
the title of `<stem>.dat`, the label of the run in [plots](plot.md), and is
written into the condition files as `[meta] case`.

## `[vehicle]`

| key | type | default | meaning |
|---|---|---|---|
| `mass` | float > 0 | required | mass $m$ [kg] |
| `reference_area` | float > 0 | required | aerodynamic reference area $A$ [m²] |
| `nose_radius` | float > 0 | none | nose radius [m]; condition-file `[meta]`, and `lref` if `reference_length` is not set |
| `reference_length` | float > 0 | none | length for the condition files' `lref` [m] |
| `angle_of_attack` | float | 0 | angle of attack α [deg], constant, passed to the aero model |

### `[vehicle.aero]`

`model = "constant"` (default) takes **either**

| key | meaning |
|---|---|
| `drag_coefficient`, `lift_coefficient` (default 0) | $C_D$, $C_L$ |

**or**

| key | meaning |
|---|---|
| `ballistic_coefficient`, `lift_to_drag` (default 0) | $B = m/(C_D A)$ [kg/m²] and L/D; then $C_D = m/(BA)$, $C_L = (L/D)\,C_D$ |

`model = "table"` takes

| key | meaning |
|---|---|
| `mach` | Mach grid, strictly increasing, length $n$ |
| `alpha` | angle-of-attack grid [deg], strictly increasing, length $k$ |
| `lift_coefficient`, `drag_coefficient` | $n \times k$ nested lists, `[i][j]` at `mach[i]`, `alpha[j]` |

See [aerodynamics](../models/aero.md).

## `[initial]`

| key | type | default | meaning |
|---|---|---|---|
| `altitude` | float | required | $H$ [m] |
| `speed` | float > 0 | required | $V$ relative to the rotating Earth [m/s] |
| `flight_path_angle` | float in [−90, 90] | required | Γ [deg], positive up |
| `heading` | float | 90 | ψ [deg] from north, clockwise positive (90 = east) |
| `latitude` | float in [−90, 90] | 0 | φ [deg] |
| `longitude` | float | 0 | θ [deg], positive east |
| `time` | float | 0 | start time [s] |

On the flat model, `heading`, `latitude` and `longitude` are not used.

## `[planet]`

| key | type | default | meaning |
|---|---|---|---|
| `model` | `"spherical-rotating"`, `"spherical-nonrotating"`, `"flat-nonrotating"` | `"spherical-rotating"` | [equations of motion](../models/equations-of-motion.md) |
| `gravity` | bool | true | false sets $g = 0$ (Allen–Eggers check) |
| `radius` | float > 0 | 6 378 137 | $R_p$ [m] |
| `gravitational_parameter` | float > 0 | 3.986004418e14 | $\mu_E$ [m³/s²] |
| `rotation_rate` | float | 7.292115e-5 | $\Omega_E$ [rad/s]; used by the rotating model only |

Defaults are from [planet constants](../models/constants.md). The gravity is
inverse-square, $g = \mu_E/(R_p + H)^2$, on all three models.

### `[planet.atmosphere]`

| key | type | default | meaning |
|---|---|---|---|
| `model` | `"ussa76"`, `"cira86"`, `"exponential"`, `"none"` | `"ussa76"` | [atmosphere](../models/atmosphere.md) |
| `above_top` | `"error"`, `"vacuum"` | `"error"` | above the model's top (1000 km for US76, 120 km for CIRA86): stop with an error, or continue in vacuum |
| `latitude` | float in [−90, 90] | 45 | CIRA86 only [deg] |
| `month` | int 1–12 | 1 | CIRA86 only |
| `density_sea_level` | float > 0 | required for exponential | $\rho_{sl}$ [kg/m³] |
| `scale_height` | float > 0 | required for exponential | $H_s$ [m] |

## `[control]`

| key | type | default | meaning |
|---|---|---|---|
| `variable` | `"constant"`, `"time"`, `"mach"` | `"constant"` | what the bank schedule depends on |
| `bank` | float, or list | 0 | σ [deg], positive banking right; a list for a schedule |
| `points` | list | none | schedule abscissae (s or Mach), strictly increasing, same length as `bank` |

A schedule interpolates linearly and holds the end values outside `points`. See
[bank control](../models/control.md).

## `[integrator]`

| key | type | default | meaning |
|---|---|---|---|
| `method` | `"DOP853"`, `"RK45"`, `"RK23"`, `"Radau"`, `"BDF"`, `"LSODA"` | `"DOP853"` | `scipy.integrate.solve_ivp` method |
| `rtol` | float > 0 | 1e-10 | relative tolerance |
| `atol` | float > 0 | 1e-10 | absolute tolerance, scaled per state (see [integration](../models/integration.md)) |
| `max_step` | float > 0 | none | largest step [s] |
| `max_time` | float > 0 | 10 000 | largest flight time [s]; termination `max_time` |

### `[integrator.events]`

Terminal events; each stops the run when crossed.

| key | type | default | meaning |
|---|---|---|---|
| `ground` | bool | true | stop at $H = 0$ |
| `altitude_floor` | float | none | stop when $H$ falls through this value [m] |
| `altitude_ceiling` | float | none | stop when $H$ rises through this value [m] |
| `speed_floor` | float ≥ 0 | 1 | stop when $V$ falls through this value [m/s] |
| `mach_floor` | float ≥ 0 | none | stop when Mach falls through this value |

## `[[path_functions]]`

One entry per built-in path function (`dynamic_pressure` [Pa],
`deceleration_g` [–], `mach` [–]); see [path functions](../models/path-functions.md).
Their values are history columns already (`dynamic_pressure_pa`,
`deceleration_g`, `mach`), so an entry integrates its path function or stops
on it. There is no `record` key: a case file with one fails with a line that
names the history column holding the value.

| key | type | default | meaning |
|---|---|---|---|
| `name` | `"dynamic_pressure"`, `"deceleration_g"`, `"mach"` | required | which one |
| `integrate` | bool | false | carry $\int f\,dt$ as an extra state (column `<name>_integral`) |
| `stop_above`, `stop_below` | float | none | stop when $f$ rises/falls through the value |
| `integral_stop_above`, `integral_stop_below` | float | none | stop when the integral rises/falls through the value (sets `integrate`) |
| `integral_scale` | float > 0 | 1 | magnitude of the integral, scales its absolute tolerance |

## `[output]`

| key | type | default | meaning |
|---|---|---|---|
| `sample_interval` | float > 0 | 1 | time between history rows [s] |
| `formats` | list of `"json"`, `"dat"` | `["json"]` | outputs: `"json"`, the [result file](result-file.md) `<stem>.json`, is always written; `"dat"` adds `<stem>.dat`, the plot-ready Tecplot file |
| `lref` | float > 0 | none | `lref` of the condition files [m] |

Points are not part of the case file: [`extract`](index.md#extracting-points)
writes them from the result file. A case file with `points` in `[output]`
fails with `output: points is not an [output] key: extract points from the
result with flight-trajectory extract --at quantity=value`.
