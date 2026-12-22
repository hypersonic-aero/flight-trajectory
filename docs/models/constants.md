# Planet constants

All planet constants are in one place, `flight_trajectory.constants`, and come
from one source, the WGS 84 report (`nima_2000`, Table 3.1, p. 3-5, defining
parameters):

| constant | code name | value | source |
|---|---|---|---|
| $R_p$ (WGS 84 semi-major axis $a$) | `EARTH_RADIUS` | 6 378 137.0 m | `nima_2000` Table 3.1; eq. (3-1), p. 3-2 |
| $\Omega_E$ (WGS 84 $\omega$) | `EARTH_ROTATION_RATE` | 7.292115 × 10⁻⁵ rad/s | `nima_2000` Table 3.1; eq. (3-6), p. 3-4 |
| $\mu_E$ (WGS 84 $GM$, atmosphere included) | `EARTH_GRAVITATIONAL_PARAMETER` | 3.986004418 × 10¹⁴ m³/s² | `nima_2000` Table 3.1; eq. (3-3), p. 3-3 |
| mean radius $R_1 = (2a+b)/3$ (not a default) | `EARTH_MEAN_RADIUS` | 6 371 008.7714 m | `nima_2000` Table 3.3, p. 3-6 |
| $g_0$ | `STANDARD_GRAVITY` | 9.80665 m/s² | `noaa_1976` Table 2, p. 2 |

$g_0$ is used only to express accelerations in units of $g_0$ and for the
temperature of the isothermal exponential atmosphere; gravity in the equations
of motion is $\mu_E/r^2$.

!!! note "Radius of the spherical Earth"
    The sphere uses the equatorial radius $a$ by default. The mean radius $R_1$
    is the alternative; it lowers every altitude computed from $r$ by 7.1 km for
    the same $r$. All three values can be set in `[planet]`. Which one the
    project should use by default is an open question for the owner.
