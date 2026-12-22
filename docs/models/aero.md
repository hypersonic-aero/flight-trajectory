# Aerodynamics

An aero model is any object with a `reference_area` [m²] and a call

```python
cl, cd = aero(mach, alpha, *, reynolds=None, altitude=None)
```

(`flight_trajectory.aero.AeroModel`, a runtime-checkable protocol). `alpha` is
in radians; `reynolds` is the unit Reynolds number [1/m] and `altitude` [m],
both passed by the trajectory for models that need them. Lift and drag are
$L = \tfrac12\rho V^2 C_L A$ and $D = \tfrac12\rho V^2 C_D A$, with the speed
relative to the rotating Earth. The angle of attack is a constant of the
vehicle (`[vehicle] angle_of_attack`); the control is the bank angle.

## Implementations

| class | TOML | model |
|---|---|---|
| `ConstantAero(lift_coefficient, drag_coefficient, reference_area)` | `model = "constant"` | constant $C_L$, $C_D$ |
| `ConstantAero.from_ballistic(mass, reference_area, B, L/D)` | `ballistic_coefficient`, `lift_to_drag` | $C_D = m/(BA)$, $C_L = (L/D)\,C_D$, with $B = m/(C_D A)$ |
| `TableAero(mach, alpha, lift_coefficient, drag_coefficient, reference_area)` | `model = "table"` | bilinear interpolation in (Mach, α); held at the table edges outside it |

A Mach–α table is the interface for coefficients from flow-inviscid or another
code; the coupling itself is not part of this release. Only generic vehicle
models are used in this project.

In vacuum (Mach undefined) the coefficients of the constant model are still
defined; the forces are zero because the density is zero.
