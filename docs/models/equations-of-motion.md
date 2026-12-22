# Equations of motion

Point mass of constant mass, no thrust, no side force. Three planet models:

| `[planet] model` | state | equations |
|---|---|---|
| `spherical-rotating` | $(r, \theta, \phi, V, \Gamma, \psi)$ | Miele et al. (1989), eqs. (59a)–(60c) |
| `spherical-nonrotating` | $(r, \theta, \phi, V, \Gamma, \psi)$ | the same with $\Omega_E = 0$ |
| `flat-nonrotating` | $(x, H, V, \Gamma)$ | lecture notes, Part I, eqs. `eom_lift_*` with $R_p \to \infty$ (check model) |

## Spherical, rotating Earth

Source: `miele_1989`, eqs. (59a)–(59c) and (60a)–(60c), p. 29, written in an
Earth-fixed frame: $V$, $\Gamma$ and $\psi$ are the speed, flight-path angle
and heading of the velocity **relative to the rotating Earth**. Gravity is the
spherical case of Miele's gravity model (eqs. (63a), (64a), pp. 30–31, with
$J_2 = J_3 = J_4 = 0$): no latitudinal component and the inverse-square radial
component $g = \mu_E / r^2$.

**Heading convention.** Miele's heading $\chi$ is measured in the local
horizontal plane from east, positive toward south (eq. (59b):
$\dot\phi = -V\cos\gamma\sin\chi/r$). This package uses $\psi$ from north,
clockwise positive (90° = east), as set by the project:
$\psi = \chi + \pi/2$, so $\cos\chi = \sin\psi$ and $\sin\chi = -\cos\psi$.
Vinh's convention could not be checked (Vinh, Busemann & Culp is not in the
project library); the convention here is the one stated, not Vinh's by
assumption.

**Bank angle.** $\sigma$ is Miele's $\mu$, positive banked to the right
(`miele_1989`, p. 11): a positive bank turns the trajectory to the right.

With these substitutions:

$$
\begin{aligned}
\dot r &= V\sin\Gamma \\
\dot\theta &= \frac{V\cos\Gamma\sin\psi}{r\cos\phi} \\
\dot\phi &= \frac{V\cos\Gamma\cos\psi}{r} \\
\dot V &= -\frac{D}{m} - g\sin\Gamma + \Omega_E^2 r\cos\phi\,(\sin\Gamma\cos\phi - \cos\Gamma\cos\psi\sin\phi) \\
\dot\Gamma &= \frac{L\cos\sigma}{mV} + \left(\frac{V}{r} - \frac{g}{V}\right)\cos\Gamma + 2\Omega_E\sin\psi\cos\phi
  + \frac{\Omega_E^2 r}{V}\cos\phi\,(\cos\Gamma\cos\phi + \sin\Gamma\cos\psi\sin\phi) \\
\dot\psi &= \frac{L\sin\sigma}{mV\cos\Gamma} + \frac{V}{r}\cos\Gamma\sin\psi\tan\phi
  + 2\Omega_E(\sin\phi - \tan\Gamma\cos\psi\cos\phi)
  + \frac{\Omega_E^2 r}{V}\,\frac{\sin\psi\sin\phi\cos\phi}{\cos\Gamma}
\end{aligned}
$$

with $L = \tfrac12\rho V^2 C_L A$, $D = \tfrac12\rho V^2 C_D A$ evaluated with the
relative speed. The equations are singular at the poles ($\cos\phi = 0$) and
for vertical flight ($\cos\Gamma = 0$).

## Flat, non-rotating Earth (check model)

The planar equations of the lecture notes (Part I, *Hypersonic Flight
Mechanics*, eqs. `eom_lift_tangential`, `eom_lift_normal`,
`eom_lift_altitude`) without the centrifugal term $V^2\cos\Gamma/(R_p+H)$, i.e.
the limit $R_p \to \infty$, plus the downrange:

$$
\dot x = V\cos\Gamma,\quad \dot H = V\sin\Gamma,\quad
\dot V = -\frac{D}{m} - g\sin\Gamma,\quad
\dot\Gamma = \frac{L\cos\sigma}{mV} - \frac{g\cos\Gamma}{V}.
$$

## Gravity

Inverse-square in all models, $g = \mu_E/(R_p + H)^2$, or zero with
`[planet] gravity = false`. Constants: [planet constants](constants.md).

## Energy

Without drag the rotating-frame (Jacobi) energy

$$
E = \frac{V^2}{2} - \frac{\mu_E}{r} - \frac{\Omega_E^2 r^2\cos^2\phi}{2}
$$

is constant: from eq. (60a) with $D = 0$ and eqs. (59),
$\frac{d}{dt}\frac{V^2}{2} = -g\dot r + \Omega_E^2 r\cos\phi\,(\dot r\cos\phi - r\dot\phi\sin\phi)
= \frac{d}{dt}\left[\frac{\mu_E}{r} + \frac{\Omega_E^2 r^2\cos^2\phi}{2}\right]$;
lift does no work in the rotating frame. On the flat model
$E = V^2/2 - \mu_E/(R_p + H)$. The history column `specific_energy_j_kg` is
$E$; verification case 4 checks its conservation.

## Code

`flight_trajectory.eom`: `Planet`, `spherical_rhs`, `flat_rhs`,
`specific_energy`.
