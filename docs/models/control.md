# Bank control

The control is the bank angle $\sigma$, positive banking right (`miele_1989`,
p. 11; see [equations of motion](equations-of-motion.md)). It rotates the lift
vector about the relative velocity: $L\cos\sigma$ acts in the vertical plane,
$L\sin\sigma$ turns the heading.

| `[control] variable` | $\sigma$ |
|---|---|
| `constant` | `bank`, a number [deg] |
| `time` | linear interpolation of `bank` over `points` [s] |
| `mach` | linear interpolation of `bank` over `points` (Mach) |

`points` must be strictly increasing; outside them the end values hold. On the
flat model only $\cos\sigma$ enters. In vacuum a Mach schedule uses its value at
the lowest Mach number (the lift is zero there in any case).

Code: `flight_trajectory.control.BankSchedule`.
