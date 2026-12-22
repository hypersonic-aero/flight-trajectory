# Atmosphere along Trajectories

How much the choice of atmosphere changes the flow along a flight trajectory:
the unit Reynolds number $\mathrm{Re}_1 = \rho V / \mu$ along two trajectories,
with US76 and with CIRA86 at the equator and at 40° north and south, in January
and July. Density and temperature come from the atmosphere at each point, the
viscosity from Sutherland's law for air: the free stream of every run
(`flight_trajectory.freestream.free_stream`, see [Atmosphere](atmosphere.md)).
The points up to 86 km are compared.

The trajectories (time, altitude and velocity) are digitized from the
publications of the two flight experiments; the digitized files are not part
of this repository.

## HIFiRE-1

HIFiRE-1 flight experiment (Kimmel 2007). The trajectory reaches about 276 km;
the figure shows the points up to 86 km, on the ascent and the descent, where
$\mathrm{Re}_1$ (US76) runs from about $1 \times 10^3$ to $5 \times 10^7$ 1/m.

![Unit Reynolds number along the HIFiRE-1 trajectory](figures/re1_hifire1.png)

At the equator CIRA86 is within about −9 to +15 % of US76 in both months. At
40° the difference follows the season and grows towards the top of the compared
range: in winter (January at 40°N, July at 40°S) CIRA86 gives down to −22 and
−29 % at 85 km, in summer up to +17 and +29 %; the sign flips between the
hemispheres, as the density differences of the two models do.

## STORT

STORT flight experiment (Gülhan et al. 2023), up to about 38 km, where
$\mathrm{Re}_1$ (US76) runs from about $8 \times 10^5$ to $3 \times 10^7$ 1/m.

![Unit Reynolds number along the STORT trajectory](figures/re1_stort.png)

At the equator CIRA86 gives up to 24 % more than US76 where the trajectory
crosses the cold tropical tropopause near 15 km (on the ascent and the descent),
and up to 9 % less near the ground. At 40° the difference stays within about
−8 to +9 %.

## Reproducing the figures

```bash
python scripts/re1_along_trajectory.py hifire1 <path>/trajectory_digitized_hifire_1_no_confidence_band.dat
python scripts/re1_along_trajectory.py stort <path>/trajectory_digitized_stort_no_confidence_band.dat
```

The script reads the first zone of a Tecplot point file (t [s], altitude [km],
Mach number, velocity [km/s]; later zones, such as confidence bands, are
skipped), prints the range of $\mathrm{Re}_1$ and of the differences, and
writes `docs/models/figures/re1_<case>.png`. It needs matplotlib
(`pip install "flight-trajectory[plot]"`).
