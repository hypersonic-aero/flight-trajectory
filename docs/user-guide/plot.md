# Plotting results

`flight-trajectory plot` draws the figures of a [result file](result-file.md),
or of several overlaid:

```bash
flight-trajectory plot [-r FILE ...] [--at quantity=value ...] [--only NAMES] [-o DIR] [--format png|pdf]
```

| option | meaning |
|---|---|
| `-r/--result FILE` | result file (default `trajectory.json`); repeat it to overlay several runs |
| `--at quantity=value` | mark a point, with the syntax of [`extract`](index.md#extracting-points); repeatable |
| `--only NAMES` | comma-separated figures, e.g. `--only hv,loads` (default: all) |
| `-o/--outdir DIR` | folder of the figures (default: the first result file's folder) |
| `--format png\|pdf` | file format (default `png`, at 150 dpi) |

The files are named `<stem>_<name>.png`, `<stem>` being the first result
file's name without `.json`: `trajectory_hv.png`, `trajectory_loads.png`, ...

matplotlib is an optional dependency: install it with
`pip install flight-trajectory[plot]`. Without it, `plot` ends with
`error: plot needs matplotlib: pip install flight-trajectory[plot]`; the
other commands do not need it.

## Style

One run is drawn in blue, several in matplotlib's default color cycle, all
solid, labeled in a legend by the case's `[meta] name` (else the result
file's stem). Points given with `--at` are filled circles, labeled with
symbol, value and unit (`mach=10` as $M = 10$, `altitude=30000` as
$H = 30$ km, `speed=3000` as $V = 3$ km/s, `time=500` as $t = 500$ s; the
number as given, in the label's unit, without trailing zeros) or, for events,
by name (apogee, start, end, peak $q$, peak deceleration). Fonts are Computer Modern with mathtext (no LaTeX installation needed),
widths 6.5 in (full page) or 3.25 in (half page), axis labels in plotting
units (km, km/s, kPa, g, deg).

## The figures

The figures below are those of the case that `flight-trajectory init` writes
(a generic glider launched east along the equator, with a bank schedule),
made with

```bash
flight-trajectory init
flight-trajectory run
flight-trajectory plot --at mach=10 -o figures
```

### `hv`: altitude over speed

$H$ over $V$, full width. Behind the trajectory, thin gray lines of constant
dynamic pressure $q = \rho(H) V^2/2$ (0.1, 1, 10, 100 and 1000 kPa), computed
with the run's own atmosphere model (that of the first result with an
atmosphere when several are overlaid) and labeled in kPa outside the axes. A
vacuum has no lines.

![H over V](figures/trajectory_hv.png)

### `profile`: altitude over downrange

$H$ over the downrange, full width.

![H over downrange](figures/trajectory_profile.png)

### `history`: time histories

$H$, $V$, $\Gamma$ and the Mach number over $t$, four stacked axes sharing
$t$, full width.

![time histories](figures/trajectory_history.png)

### `loads`: dynamic pressure and deceleration

$q$ [kPa] and the deceleration $D/(m g_0)$ [g] over $t$, two stacked axes,
with the peaks of the summary marked by a triangle and their value.

![loads](figures/trajectory_loads.png)

### `re1_mach`: unit Reynolds number over Mach number

$\mathrm{Re}_1$ [1/m], on a log scale, over the Mach number, half width. Left
out when no plotted run has a Mach number (a run in vacuum; `-v` says so).

![Re1 over Mach](figures/trajectory_re1_mach.png)

### `groundtrack`: ground track

Crossrange over downrange [km]; when the downrange exceeds 2000 km, latitude
$\phi$ over longitude $\theta$ [deg] instead, as here. The figure is drawn
only when the largest $|$crossrange$|$ of any plotted run exceeds 1 km;
otherwise it is left out (`-v` says so).

![ground track](figures/trajectory_groundtrack.png)

## Overlays

```bash
flight-trajectory plot -r route_a.json -r route_b.json -o figures
```

draws both runs in each figure, route A in blue and route B in orange, and
names the files after the first one (`route_a_hv.png`, ...).

## Python

```python
from pathlib import Path
from flight_trajectory.plotting import plot_results

written = plot_results([Path("trajectory.json")], specs=["mach=10"], names=["hv", "loads"])
```

`flight_trajectory.plotting.FIGURES` maps each name to the function that
draws it; each takes the runs (`load_runs`) and returns a matplotlib figure.
