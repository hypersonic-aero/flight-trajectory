# Analytic references

`flight_trajectory.analytic` holds the closed-form solutions used by the
verification cases. They are references for the tests, not models of the
trajectory tool.

## Allen–Eggers ballistic entry

Lecture notes, Part I, *Ballistic Trajectories*: eqs. `allen_eggers_x`,
`allen_eggers_velocity`, `allen_eggers_deceleration`, `peak_deceleration` and
the altitude of the peak (unnumbered, same subsection); the results are also in
`allen_1958`, pp. 223–224. Drag only, no gravity, straight flight path,
exponential atmosphere, with $B = m/(C_D A)$:

$$
\hat\rho = \frac{\rho_{sl} H_s\, e^{-H/H_s}}{B\,|\sin\Gamma_E|},\qquad
V = V_E\, e^{-\hat\rho/2},\qquad
-\frac{dV}{dt} = \frac{V_E^2 |\sin\Gamma_E|}{2H_s}\,\hat\rho\, e^{-\hat\rho}.
$$

The peak deceleration is at $\hat\rho = 1$:
$-\dot V_{max} = V_E^2|\sin\Gamma_E|/(2eH_s)$, at $V = V_E e^{-1/2}$ and
$H = H_s \ln(\rho_{sl} H_s/(B|\sin\Gamma_E|))$.

Functions: `allen_eggers_rho_hat`, `allen_eggers_velocity`,
`allen_eggers_deceleration`, `allen_eggers_peak`.

## Equilibrium glide

Lecture notes, Part I, *Lifting and Gliding Trajectories*: eqs.
`equilibrium_glide`, `glide_deceleration`, `glide_range`. The density of the
equilibrium glide (left equality of `equilibrium_glide`, without the
approximation $H \ll R_p$, with bank):

$$
\tfrac12 \rho V^2 C_L A\cos\sigma = m g\left(1 - \frac{V^2}{g r}\right),\qquad g = \mu_E/r^2,\ r = R_p + H,
$$

and the range between two speeds, from the integral of
$dX = -(L/D)\,V\,dV/(g_0(1 - V^2/V_c^2))$ (notes, between eqs.
`glide_deceleration` and `glide_range`):

$$
X = \frac{L}{D}\frac{R_p}{2}\ln\frac{1 - V_f^2/V_c^2}{1 - V_i^2/V_c^2},
$$

which is eq. `glide_range` for $V_f = 0$. Functions:
`equilibrium_glide_density`, `equilibrium_glide_altitude`, `glide_range`.

## Kepler arc and minimum-energy trajectory

TODO(ref): Bate, Mueller & White, *Fundamentals of Astrodynamics* (1971),
Ch. 6, is not in the project library. The derivation is on the
[verification page](../verification.md#case-3-kepler-arc-and-minimum-energy-trajectory).
Functions: `kepler_arc`, `kepler_state_at_radius`, `range_equation_q`,
`minimum_energy`.
