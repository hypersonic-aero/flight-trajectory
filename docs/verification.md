# Verification

Verification cases 1–5 are pytest tests (`tests/test_case*.py`); each states its
tolerance in its docstring. Run them with

```bash
pytest -q tests
```

Cases 1–3 also ship as the examples `allen-eggers`, `equilibrium-glide` and
`kepler-arc` (`flight-trajectory examples`); `tests/test_examples.py` runs
each one and checks it against the same reference with the same tolerances.

The largest errors below are from `tables/02/verification.py` in the
project workspace, which uses the same set-ups as the tests (flight-trajectory
0.2.0 development version, flowstate 0.8.0, scipy 1.18.1, numpy 2.5.5,
Python 3.14). No tolerance was changed to make a check pass.

## Summary

| case | check | largest error | tolerance |
|---|---|---|---|
| 1 | V(H)/V_ref − 1 (9 cases: B = 100–10 000 kg/m², Γ_E = −5…−60°) | 1.7e-11 | 1e-7 |
| 1 | peak deceleration, relative | 2.3e-12 | 1e-7 |
| 1 | speed at the peak, relative | 2.5e-10 | 1e-6 |
| 1 | altitude of the peak | 3.7e-6 m | 1 m |
| 2 | \|H − H_eq(V)\|, V = 5.0→2.0 km/s, L/D 2.6, B 13 000 kg/m² | 175 m | 200 m |
| 2 | range vs notes eq. `glide_range`, L/D 2.6 | 2.35 % | 5 % |
| 2 | range vs the integral with altitude and descent kept, L/D 2.6 | 0.17 % | 0.5 % |
| 2 | \|H − H_eq(V)\|, L/D 4.0, B 5000 kg/m² | 128 m | 200 m |
| 2 | range vs notes eq. `glide_range`, L/D 4.0 | 2.74 % | 5 % |
| 2 | range vs the integral with altitude and descent kept, L/D 4.0 | 0.16 % | 0.5 % |
| 3 | range angle (12 arcs, V = 3–7 km/s, Γ = 10–85°) | 7.8e-13 rad | 1e-9 rad |
| 3 | apogee altitude | 3.3e-6 m | 1 mm |
| 3 | time of flight | 1.4e-9 s | 1e-6 s |
| 3 | time of apogee | 9.5e-10 s | 1e-6 s |
| 3 | minimum energy, 6100 km: Γ_opt vs numerical minimum of the range equation | 9.6e-9 rad | 1e-5 rad |
| 3 | minimum energy, 6100 km: Q_min vs numerical minimum | 1.1e-16 | 1e-10 |
| 3 | minimum energy, 6100 km: integrated ground range − 6100 km | 4.0e-5 m | 1 m |
| 4 | flat limit ($R_E = 10^{10}$ m): altitude | 0.72 m | 10 m |
| 4 | flat limit: downrange | 7.1 m | 10 m |
| 4 | flat limit: speed | 0.036 m/s | 0.1 m/s |
| 4 | flat limit: flight-path angle | 2.6e-5 rad | 1e-4 rad |
| 4 | energy without drag (spherical, non-rotating), relative to $V_0^2/2$ | 1.9e-14 | 1e-9 |
| 4 | energy without drag (spherical, rotating), relative to $V_0^2/2$ | 1.3e-14 | 1e-9 |
| 4 | path function $f = 1$: integral − $(t - t_0)$ | 2.3e-13 s | 1e-6 s |
| 4 | path function $f = V\sin\Gamma$: integral − $(H - H_0)$ | 7.1e-9 m | 1e-6 m |
| 5 | free stream vs flow-state `solve(altitude, uvel)`: p, T, a, M, μ (0–250 km) | 0 | 1e-13 |
| 5 | free stream vs `solve()`: density below 80 km | 2.2e-16 | 1e-13 |
| 5 | condition files through `flow-state run` (7 points): M, p, T | 0 | 1e-14 |

## Case 1: Allen–Eggers

Flat, non-rotating Earth, exponential atmosphere ($\rho_{sl}$ = 1.225 kg/m³,
$H_s$ = 7200 m), no lift, gravity off, $V_E$ = 7500 m/s. With these switches the
equations of motion reduce exactly to those of the Allen–Eggers solution
([analytic references](models/analytic.md)), so
the integration must reproduce it to the integrator tolerance
(rtol = atol = 1e-12). The run starts at 250 km, where $\hat\rho < 10^{-10}$
in every case. A maximum is flat, so the time of the peak, and with it the
speed and altitude there, is found only to about $\sqrt{\epsilon}$ of the peak
width; hence the looser tolerances on those two.

**Informational rerun with gravity.** With gravity on, the same entries have
higher peaks: 56.5, 57.7 and 59.0 g on the flat Earth with the exponential
atmosphere, and 51.6, 58.4 and 56.4 g at 38.2, 22.9 and 9.7 km on the
spherical Earth with US76, against 50.12 g from Allen–Eggers (figure
`figures/02/allen-eggers.png` in the project workspace). Gravity steepens the
path, so the peak is higher; this is expected and is not a pass/fail check.

## Case 2: Equilibrium glide

Spherical, non-rotating Earth, US76, constant $C_L$, $C_D$, $\sigma = 0$. The
glide starts at 6.5 km/s with $\Gamma = 0$ at the equilibrium-glide altitude,
which starts a phugoid around the equilibrium glide. Comparison window: from
5.0 km/s, where the phugoid has damped to a few hundred metres, down to
2.0 km/s, below which the path steepens and the equilibrium assumption (small,
slowly varying $\Gamma$) fails.

1. $|H(V) - H_{eq}(V)| < 200$ m, where $H_{eq}$ is the altitude at which US76
   has the density of notes eq. `equilibrium_glide` (left equality,
   $g = \mu_E/r^2$). 200 m is 3 % in density.
2. The ground distance between 5.0 and 2.0 km/s against notes eq.
   `glide_range` (with limits $V_i$, $V_f$), within 5 %. The closed form takes
   $g$ and $r$ at the surface (about 1.5 %) and neglects the gravity component
   along the slowly descending path (about 1.5 %).
3. The same integral with those two terms kept: within 0.5 %. The remaining
   0.17 % shows that item 2's explanation is complete.

## Case 3: Kepler arc and minimum-energy trajectory

Spherical, non-rotating Earth, no atmosphere; the vehicle starts at $r = R_E$
and flies back to it.

**TODO(ref).** The standard reference (Bate, Mueller & White 1971, Ch. 6) is
not in the project library, so the closed form is derived here from the
equations of motion (`miele_1989` eqs. (59)–(60) with $\Omega_E = 0$ and no
aerodynamic force).

*Integrals.* Without forces other than gravity, eq. (60a) gives
$\frac{d}{dt}(V^2/2) = -g\dot r$, so the energy $\mathcal E = V^2/2 - \mu/r$ is
constant. Eq. (60b) gives
$\dot\Gamma = (V/r - g/V)\cos\Gamma$; with $\dot r = V\sin\Gamma$ it follows that
$\frac{d}{dt}(rV\cos\Gamma) = 0$, so the angular momentum
$h = rV\cos\Gamma$ is constant. With $\sigma = 0$ and $\Omega_E = 0$ the heading
stays on a great circle (eq. (60c)), so the motion is planar with central
angle $\nu$.

*Orbit.* With $u = 1/r$ and $\dot\nu = h/r^2$ (the horizontal speed
$V\cos\Gamma = r\dot\nu$), the energy equation becomes
$(du/d\nu)^2 + u^2 = 2(\mathcal E + \mu u)/h^2$; differentiating,
$d^2u/d\nu^2 + u = \mu/h^2$, whose solution is the conic

$$
r = \frac{p}{1 + e\cos\nu},\qquad p = \frac{h^2}{\mu},\qquad
e^2 = 1 + \frac{2\mathcal E h^2}{\mu^2}.
$$

With $Q = V^2 r/\mu$ at the start: $p = rQ\cos^2\Gamma$ and
$e^2 = 1 + Q(Q-2)\cos^2\Gamma$; a closed arc needs $Q < 2$.

*Range angle.* At the start, $p/r = 1 + e\cos\nu_0$, so
$\cos\nu_0 = (Q\cos^2\Gamma - 1)/e$, with $\nu_0 \in (0, \pi)$ on the ascending
branch ($\dot r > 0$ needs $\sin\nu_0 > 0$, since $\dot r = (h/p)e\sin\nu$). By
symmetry about apogee ($\nu = \pi$) the return to the same radius is at
$2\pi - \nu_0$, so the range angle is $\Psi = 2(\pi - \nu_0)$, i.e.

$$
\cos\frac{\Psi}{2} = -\cos\nu_0 = \frac{1 - Q\cos^2\Gamma}{\sqrt{1 + Q(Q-2)\cos^2\Gamma}},
$$

the free-flight range equation. Apogee: $r_a = p/(1-e)$.

*Time.* With $a = p/(1-e^2)$, the eccentric anomaly
$\cos E = (e + \cos\nu)/(1 + e\cos\nu)$, the mean anomaly $M = E - e\sin E$ and
$n = \sqrt{\mu/a^3}$, the time from the start to apogee is
$(\pi - M_0)/n$, and the time of flight twice that. (This step uses Kepler's
equation, quoted rather than derived here.)

*Minimum energy.* Solving the range equation for $Q$ and minimizing over
$\Gamma$ gives $\Gamma_{opt} = (\pi - \Psi)/4$ and
$Q_{min} = 2\sin(\Psi/2)/(1 + \sin(\Psi/2))$. The test does not trust this
closed form: it finds the minimum of $Q(\Gamma)$ of the range equation
numerically and compares, then integrates the minimum-energy arc for a
6100 km ground range ($\Psi$ = 6100 km / $R_E$): $\Gamma_{opt}$ = 31.30°,
$V$ = 6276.2 m/s at $r = R_E$, $Q$ = 0.6303.

Test set: $V$ = 3, 5, 7 km/s and $\Gamma$ = 10°, 30°, 60°, 85° (12 arcs),
rtol = atol = 1e-12.

## Case 4: Model consistency

1. **Flat-Earth limit.** The spherical, non-rotating model with
   $R_E = 10^{10}$ m and $\mu_E = g_s R_E^2$ ($g_s$ the WGS 84 surface gravity
   $\mu_E/a^2$) against the flat model, for a 300 km lifting entry in US76. The
   terms that differ are of order $x/R_E$ = 3e-5 (curvature) and
   $V^2/(gR_E)$ = 6e-4 of the gravity term (centrifugal).
2. **Energy without drag.** A banked lifting vehicle with $C_D = 0$ in US76,
   so that lift and all rotation terms act: $E$ of
   [the equations of motion](models/equations-of-motion.md#energy) is constant
   on both spherical models.
3. **Path-function hook.** The integrals of $f = 1$ and $f = V\sin\Gamma$ equal
   $t - t_0$ and $H - H_0$.

## Case 5: Free stream against flow-state

1. Along a trajectory through US76 from 0 to 300 km, pressure, temperature,
   speed of sound, Mach number and viscosity equal flow-state 0.8.0's
   `solve(altitude=H, uvel=V)` exactly. The density is compared only below
   80 km: above 80 km `solve()` returns $\rho = p/(RT)$ with the sea-level
   molecular weight, while US76 (and the drag here) uses the report's
   density. The difference grows from 0 at 80 km to +12 % at 125 km, +35 % at
   196 km and +57 % at 272 km (reported to flow-state).
2. Extracted condition files run through `flow-state run` and reproduce the
   trajectory's Mach number, $p$ and $T$ exactly; their `[meta]` table arrives
   in the flow-state provenance.

**Informational: HTV-2 glide points.** The five route-B glide points of the
owner's reference table (`reference-data/htv2_points.dat`, US76) differ from
this package's free stream by +0.03 to +0.16 % in Mach, −0.32 to 0 % in $T$
and +2.3 to +4.7 % in $p$ and unit Reynolds number. The reason is confirmed:
the table evaluates US76 at *geopotential* altitude equal to the listed
altitude; with that conversion ($z = r_0H/(r_0 - H)$, $r_0$ = 6356.766 km,
`noaa_1976` Table 2) the differences drop to 3.5e-5, the rounding of the
table. This package uses geometric altitude throughout.
