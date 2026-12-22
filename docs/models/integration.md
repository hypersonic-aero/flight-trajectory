# Integration and events

The equations are integrated with `scipy.integrate.solve_ivp` (default method
`DOP853`) with dense output; `rtol`, `atol`, `max_step` and `max_time` come from
`[integrator]`.

## Tolerances

`rtol` applies to all states. `atol` is scaled per state so that one number
fits states of different size:

| state | scale |
|---|---|
| radius, downrange, altitude | $R_E$ = 6 378 137 m |
| speed | 1000 m/s |
| angles | 1 rad |
| path-function integrals | their `integral_scale` |

The defaults (`rtol = atol = 1e-10`) are tighter than needed for engineering
use; the validation cases use 1e-9.

## Events

| event | kind | when |
|---|---|---|
| `ground_impact` | terminal (`ground = true`) | $H$ falls through 0 |
| `altitude_floor` | terminal | $H$ falls through `altitude_floor` |
| `altitude_ceiling` | terminal | $H$ rises through `altitude_ceiling` |
| `speed_floor` | terminal (default 1 m/s) | $V$ falls through `speed_floor` |
| `mach_floor` | terminal | Mach falls through `mach_floor` |
| path-function thresholds | terminal | see [path functions](path-functions.md) |
| `apogee` | recorded only | $\Gamma$ falls through 0 |
| `max_time` | end of the interval | $t - t_0$ = `max_time` |

The run ends at the first terminal event; the summary of the
[result file](../user-guide/result-file.md) names it as `termination` (or
`max_time`) and lists all event times.

## Peaks

The global maxima of dynamic pressure and deceleration ($D/m$) are found on
the dense output: the largest value on a fine time grid (each integrator step
split in four), refined by finding the zero of the central-difference slope
with `brentq` between the neighbouring grid points (with a bounded scalar
maximization as fallback). They are reported as `peak_dynamic_pressure` and
`peak_deceleration` and added as rows to the history.

## Crossings

Points where a quantity (time, altitude, speed, Mach) takes a value are found
on the dense output with `brentq` between sign changes on the same fine grid;
each crossing is a separate point.
