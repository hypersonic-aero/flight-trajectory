# flight-trajectory

3-DOF point-mass trajectories over a spherical, rotating Earth, for the
hypersonic-aero toolchain. The library integrates the equations of motion with
`scipy.integrate.solve_ivp`, evaluates the free stream with the atmosphere,
gas and viscosity models of
[atmosphere-models](https://hypersonic-aero.github.io/atmosphere-models) and
[gas-models](https://hypersonic-aero.github.io/gas-models) (the ones
[flow-state](https://pypi.org/project/flowstate/) uses), and writes one JSON result
file per run (case, provenance, summary, time history), optionally a
plot-ready Tecplot file; flow-state condition folders at points of a run and
figures come from it.

```bash
flight-trajectory init
flight-trajectory run
flight-trajectory plot --at mach=10
flight-trajectory extract --at mach=10
```

## Contents

- [Installation](installation.md)
- [User guide](user-guide/index.md): the commands, running a case, outputs, extraction
- [Result file](user-guide/result-file.md): the layout of `<stem>.json`, the units, the Tecplot file
- [Plotting](user-guide/plot.md): `flight-trajectory plot` and its figures
- [Input reference](user-guide/input.md): every key of the TOML input
- Models, one page each with its sources:
  [equations of motion](models/equations-of-motion.md),
  [planet constants](models/constants.md),
  [atmosphere](models/atmosphere.md),
  [aerodynamics](models/aero.md),
  [bank control](models/control.md),
  [path functions](models/path-functions.md),
  [integration and events](models/integration.md),
  [analytic references](models/analytic.md)
- [Verification](verification.md): cases 1-5 and their results
- [Validation](validation.md): what the tool has been verified and validated
  against (cases 1-8), and its limits
- [References](references.md)

## Notation

Notation follows the hypersonic aerothermodynamics lecture notes
(`notation.md` and Part I, *Hypersonic Flight Mechanics*); the code uses
spelled-out names.

| symbol | code name | meaning |
|---|---|---|
| $r$ | `radius` | distance from the centre of the Earth |
| $H$ | `altitude` | altitude above the reference sphere, $H = r - R_p$ |
| $\theta$ | `longitude` | longitude, positive east |
| $\phi$ | `latitude` | geocentric latitude |
| $V$ | `speed` | speed relative to the rotating Earth |
| $\Gamma$ | `flight_path_angle` | flight-path angle of the relative velocity, positive up |
| $\psi$ | `heading` | heading of the relative velocity, from north, clockwise positive |
| $\sigma$ | `bank_angle` | bank angle, positive banking right |
| $R_p$ | `radius` (planet) | planet radius |
| $\mu_E$ | `gravitational_parameter` | Earth's gravitational parameter |
| $\Omega_E$ | `rotation_rate` | Earth's rotation rate |
| $B$ | `ballistic_coefficient` | $B = m/(C_D A)$ |
| $\rho_{sl}$, $H_s$ | `density_sea_level`, `scale_height` | exponential atmosphere |

Units are SI throughout; angles are radians in the library and degrees in the
TOML input and the outputs.
