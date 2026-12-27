# Tabulated trajectories

A flight test publishes its path as a table rather than as vehicle data to
simulate. `flight_trajectory.tabulated` reads such a table and returns the
same history columns as a simulated result, so a workflow can use either.

```python
from flight_trajectory.atmosphere import ReferenceAtmosphere
from flight_trajectory.tabulated import read_tabulated

trajectory = read_tabulated("ascent.csv", ReferenceAtmosphere("ussa76"))
history = trajectory.history(times)          # time_s, altitude_m, mach, pressure_pa, ...
```

The CSV file has a header row; lines starting with `#` are comments.

| column | required | meaning |
|---|---|---|
| `time_s` | yes | time [s], strictly increasing |
| `altitude_m` | yes | geometric altitude [m] |
| `mach` or `speed_m_s` | one of them | Mach number, or speed relative to the air [m/s] |
| `pressure_pa`, `temperature_k` | no | measured free-stream pressure [Pa] and temperature [K]; blank cells allowed, but both in the same rows |

Interpolation in time: altitude, Mach number or speed, and temperature
linearly; pressure linearly in its logarithm. Inside the span of the rows that
give pressure and temperature those values are used; outside it (for example
reconstructed rows before the first published point) pressure and
temperature come from the atmosphere model at the interpolated altitude. Speed
of sound and viscosity use the models of `free_stream` (perfect air, Sutherland),
so the numbers equal `flow_state.solve(altitude=..., mach=...)` where the
atmosphere is used.
