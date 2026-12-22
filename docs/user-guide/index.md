# User guide

## Commands

| command | what it does |
|---|---|
| `flight-trajectory init [-o FILE] [--force]` | writes a case file with every key, documented (default `trajectory.toml`); it runs as it is |
| `flight-trajectory run [-c FILE] [-o DIR]` | integrates a case (default `trajectory.toml`) and writes its [result file](result-file.md) `<stem>.json` |
| `flight-trajectory examples [NAME] [--force]` | lists the example cases, or copies one into the current folder |
| `flight-trajectory extract [-r FILE] --at quantity=value ... [-o DIR] [--force]` | writes a flow-state condition folder per point of a finished run |
| `flight-trajectory plot [-r FILE ...] [--at quantity=value ...] [--only NAMES] [-o DIR] [--format png\|pdf]` | draws the figures of one or more result files ([plotting](plot.md)) |

Global options go before the command: `--version/-V` prints the version,
`--verbose/-v` prints debug output of flight-trajectory (not of other
packages) on stderr, e.g. `flight-trajectory -v run`. An expected failure (a
missing file, an unknown or out-of-range key, a point that is not reached) is
one line `error: ...` on stderr with exit code 1; `init`, `examples` and
`extract` never overwrite without `--force`.

Paths given on the command line are relative to the current folder. A run
writes `<stem>.json` next to the case file, `<stem>` being the case file's
name without `.toml`, so `flight-trajectory run -c cases/glide.toml` writes
`cases/glide.json` from any folder, and `route_a.toml` and `route_b.toml` can
share a folder.

## Running a case

A case is a TOML file (see the [input reference](input.md)). The case that
`init` writes flies a generic glider (B = 13 000 kg/m², L/D = 2.6) from 80 km
and 6 km/s eastward along the equator over the rotating Earth:

```bash
flight-trajectory init
flight-trajectory run
```

```text
Wrote trajectory.json
Wrote trajectory.dat
  termination: mach_floor at t = 2130.217 s
  peak_dynamic_pressure: 87858.3 at t = 160.789 s
  peak_deceleration: 6.75833 at t = 160.789 s
```

The peak values are in SI (Pa, m/s²). With `-o DIR` the files go into `DIR`
instead of next to the case file. The template lists `formats = ["json",
"dat"]`, so this run also writes the Tecplot file `trajectory.dat`; with the
default `["json"]` only `trajectory.json` is written.

## Examples

The analytic verification cases ship as examples, each a folder with a
`trajectory.toml` whose first line describes it:

```bash
flight-trajectory examples
```

```text
allen-eggers       Allen-Eggers ballistic entry: flat Earth, exponential atmosphere, no gravity, no lift (verification case 1)
equilibrium-glide  Equilibrium glide: L/D 2.6 over a spherical, non-rotating Earth in US76 (verification case 2)
kepler-arc         Vacuum ballistic arc (Kepler): 5 km/s at 30 deg from the surface back to it (verification case 3)
```

`flight-trajectory examples kepler-arc` copies the case into the current
folder (it refuses, writing nothing, if a file of it exists, unless `--force`),
and `flight-trajectory run` then runs it. The header of each file names its
reference; the test suite runs every example and checks it against that
reference with the tolerances of its [verification](../verification.md) case.

## Outputs

| file | content |
|---|---|
| `<stem>.json` | the [result file](result-file.md): the case (name, SHA-256, text), provenance, summary, units and the time history |
| `<stem>.dat` | the time history as a plot-ready Tecplot file, if `[output] formats` includes `"dat"` |

Nothing else: no copy of the case (the result file holds its text), no
condition files (they come from `extract`), no figures (they come from
[`plot`](plot.md)). The [result file page](result-file.md) lists the history
columns and their units.

## Extracting points

Points are given as `quantity=value`, with `quantity` one of `time`,
`altitude`, `speed`, `mach` or `event`. A value that the trajectory crosses
several times gives one point per crossing, labelled
`<quantity>_<value>_<k>_<ascent|descent>`. Events are `start`, `end`,
`termination`, a peak (`peak_dynamic_pressure`, `peak_deceleration`) or an event
name of the summary (first occurrence).

```bash
flight-trajectory extract --at mach=10 --at event=peak_dynamic_pressure
```

```text
Wrote mach_10pt00_re1_01pt34e6_t0_0240pt82_k/flow_config.toml
Wrote mach_18pt59_re1_01pt91e6_t0_0245pt58_k/flow_config.toml
```

`extract` reads the result file (`-r/--result`, default `trajectory.json`),
checks the embedded case text against its SHA-256, integrates that case again
(the integration is deterministic, and a point's state must be exact: event
times are found by root finding, not interpolated in the stored history),
checks that it ends the same way, and writes one folder per point into the
result file's folder (or `-o DIR`). A folder that exists is refused, and
nothing is written, unless `--force`; two points at the same conditions are
an error. A point in vacuum (above the top of the atmosphere with
`above_top = "vacuum"`) gets no folder; a warning names it, and when every
point is in vacuum `extract` ends with an error.

The folder is named by the conditions at the point:

| part | meaning | example |
|---|---|---|
| `mach_` | Mach number, two decimals, at least two integer digits | `mach_08pt00` |
| `re1_` | unit Reynolds number in units of $10^6$ 1/m, two decimals, at least two integer digits, then `e6` | `re1_04pt52e6` |
| `t0_` | free-stream static temperature [K], two decimals, at least four integer digits, then `_k` | `t0_0226pt51_k` |

with `pt` for the decimal point: `mach_08pt00_re1_04pt52e6_t0_0226pt51_k`.
The unit Reynolds number is the trajectory's (`unit_reynolds_1_m` of the
history, with the atmosphere model's density).

## Condition files

Each folder holds `flow_config.toml`, the file `flow-state run` reads by
default, with the free stream as `mach`, `pres` [Pa], `temp` [K] and `lref`
[m], and a `[meta]` table that flow-state carries into its provenance:

```toml
mach = 10.000000000000817
pres = 461.06628542257346
temp = 240.81907222503173
lref = 0.05

[meta]
source = "flight-trajectory"
point = "mach_10"
point_spec = "mach=10"
time = 1431.3900668127458
altitude = 36555.10846040305
speed = 3110.9322764345548
flight_path_angle_deg = 1.8392127489886507
...
atmosphere_model = "ussa76"
case = "example glider"
provenance_hash = "717198d8..."
history_file = "trajectory.json"
history_row = 722
history_row_time = 1432.0
```

`case` is the case's `[meta] name` (else the case file's stem),
`provenance_hash` that of the result, and `history_row` the nearest row of the
result's history (0-based). `lref` is `[output] lref`, else
`[vehicle] reference_length`, else `[vehicle] nose_radius`, else 1 m. The
altitude is not a flow-state input; it is in `[meta]` only. Run the file with

```bash
cd mach_10pt00_re1_01pt34e6_t0_0240pt82_k && flow-state run
```

## Python API

```python
from flight_trajectory.case import read_case, build_trajectory

case = read_case("trajectory.toml")
trajectory, initial = build_trajectory(case)
result = trajectory.run(initial)
print(result.summary()["termination"])
history = result.history(result.fine_times())   # dict of numpy arrays
```

Running a case file and reading the result back:

```python
from flight_trajectory.output import extract, run_case
from flight_trajectory.results import read_result

out = run_case("trajectory.toml")               # writes trajectory.json
result = read_result(out.result_path)           # history, units, summary, provenance, case
paths = extract(out.result_path, ["mach=10"])   # condition folders
```

A user-defined path function $f(t, \text{state}, \text{conditions})$ is passed
as `build_trajectory(case, extra_path_functions=[...])`; see
[path functions](../models/path-functions.md).
