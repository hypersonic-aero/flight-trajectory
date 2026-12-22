# Atmosphere

`[planet.atmosphere] model` selects one of four atmospheres. Every model
returns density, pressure and temperature at geometric altitude $H$ above the
reference sphere. The free stream (speed of sound, viscosity, Mach number,
unit Reynolds number) is computed from them with `PerfectGas.air()` and
`Sutherland.air()` of [gas-models](https://hypersonic-aero.github.io/gas-models),
the defaults of flow-state's `solve()` (see [verification case 5](../verification.md#case-5-free-stream-against-flow-state)).

| model | source | range | implementation |
|---|---|---|---|
| `ussa76` | `noaa_1976` | −5 to 1000 km | [atmosphere-models](https://hypersonic-aero.github.io/atmosphere-models) `USSA76` |
| `cira86` | TODO(ref): CIRA-86 tables, Fleming et al. (1990) | 0 to 120 km | [atmosphere-models](https://hypersonic-aero.github.io/atmosphere-models) `CIRA86` |
| `exponential` | lecture notes, Part I, eq. `exponential_atmosphere` | all altitudes | this package (verification) |
| `none` | – | – | vacuum |

## US76 and CIRA86 (atmosphere-models)

Taken from atmosphere-models ≥ 0.1.1, called once per evaluation with all
altitudes of a sample. CIRA86 takes `latitude` (−80° to 80°, default 45°) and
`month` (default 1). How much the choice matters along a flight trajectory is
shown on [Atmosphere along trajectories](atmosphere-trajectories.md).

- **Below the bottom** of a model the values at the bottom are used. This only
  happens in trial stages of the integrator past the ground event, which stops
  the run at $H = 0$.
- **Above the top**, `above_top = "error"` (the default) stops with an error and
  `above_top = "vacuum"` sets $\rho = p = 0$ and $T$ undefined (NaN): no
  aerodynamic force, Mach number NaN, no condition file.

The density is the model's own density. Above 80 km flow-state's `solve()`
recomputes the density as $p/(RT)$ with the sea-level molecular weight, which
is 0.19% higher at 90 km and 36% higher at 200 km; this package does not use
that density (see the [verification](../verification.md)).

## Exponential atmosphere

$$\rho = \rho_{sl}\, e^{-H/H_s}$$

(lecture notes, Part I, *Atmosphere and Flight Corridor*, eq.
`exponential_atmosphere`), with $\rho_{sl}$ = `density_sea_level` and $H_s$ =
`scale_height`. The temperature is that of the isothermal atmosphere with this
scale height, $T = g_0 H_s / R$ (eq. `isothermal_layer`, $H_s = RT/g_0$), with
$R = R^*/M_0 = 287.0531$ J/(kg K) of US76, and $p = \rho R T$. The temperature
and pressure only enter the Mach number; verification cases 1 and 2 use the
density alone.

## Code

`flight_trajectory.atmosphere`: `ReferenceAtmosphere`, `ExponentialAtmosphere`,
`Vacuum`; `flight_trajectory.freestream.free_stream`.
