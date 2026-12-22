# The result file

A run writes one file, `<stem>.json`, where `<stem>` is the case file's name
without `.toml`: `trajectory.toml` gives `trajectory.json`, `route_a.toml`
gives `route_a.json`, so several cases can share a folder. It goes next to the
case file, or into the folder given with `run -o DIR`. With `"dat"` in
`[output] formats`, the run also writes `<stem>.dat`, the time history as a
plot-ready Tecplot file (see [below](#the-tecplot-file-stemdat)). Nothing else
is written: condition files come from [`extract`](index.md#extracting-points),
figures from [`plot`](plot.md).

## Layout

The file is JSON with these top-level keys, in this order:

| key | content |
|---|---|
| `schema_version` | `1`, the version of this layout |
| `generator` | `{"name": "flight-trajectory", "version": ...}` |
| `generated` | when the file was written, UTC, ISO 8601 |
| `case` | `file` (the case file's name), `sha256` (of its bytes) and `text` (its full text) |
| `provenance` | tool version, `git` (commit and dirty flag, see [below](#the-git-entry)), `source_sha256` (SHA-256 over the package's source files: every `.py` file, the template and the example cases, by relative path; the same for a work tree and an installed wheel), input file and SHA-256, dependency versions, model choices with citation keys, integrator settings, events, termination, `provenance_hash`, and the run's start time and duration |
| `summary` | termination, start and end time, event times, peaks, step counts, run time |
| `units` | column name → unit |
| `history` | column name → list of values |

The case text makes the result self-contained: `extract` and `plot --at`
integrate the embedded case again, after checking the text against its
SHA-256, and need no copy of the case file. The `provenance_hash` covers
everything in `provenance` except the run's timing, so two runs of the same
input with the same software have the same hash; condition files carry it in
their `[meta]` table.

### The git entry

`provenance.git` is `{"commit": ..., "dirty": ..., "from": ...}`, the commit
and the dirty flag of the flight-trajectory source that made the result. Git
is asked only when the package runs from flight-trajectory's own work tree: the
top level of the git repository holding the package folder has a
`pyproject.toml` with `[project] name = "flight-trajectory"`, and the package
folder is its `src/flight_trajectory` (a clone with an editable install). Then:

| key | value |
|---|---|
| `commit` | `HEAD`, the full hash |
| `dirty` | `true` if `git status --porcelain` lists any change or untracked file |
| `from` | `"git"` |

Everywhere else the entry comes from the version string that setuptools-scm
wrote at build time, and `from` is `"version"`. This holds for an installed
wheel, also when its virtual environment lies inside some other git
repository (a project's `.venv`), whose commit never enters the result; and for
a work tree when git is not installed.

| version | `commit` | `dirty` |
|---|---|---|
| `0.2.0` (a release) | `null` | `false` |
| `0.2.0+d20261220` | `null` | `true` |
| `0.2.1.dev3+g1a2b3c4` | `"1a2b3c4"` | `false` |
| `0.2.1.dev3+g1a2b3c4.d20261220` | `"1a2b3c4"` | `true` |

A release carries no commit: its version names the release, and
`source_sha256` identifies the source in every case.

A shortened example (the case of `flight-trajectory init`):

```json
{
  "schema_version": 1,
  "generator": {"name": "flight-trajectory", "version": "0.2.0"},
  "generated": "2026-12-21T01:14:41+00:00",
  "case": {"file": "trajectory.toml", "sha256": "bdd31bf3...", "text": "# flight-trajectory case file ..."},
  "provenance": {"tool": "flight-trajectory", "version": "0.2.0", "...": "...", "provenance_hash": "7171..."},
  "summary": {
    "termination": "mach_floor",
    "t_start": 0.0,
    "t_end": 2130.2169581975754,
    "events": {"mach_floor": [2130.2169581975754], "apogee": [317.0573584462948, "..."], "...": []},
    "peaks": {
      "peak_dynamic_pressure": {"time": 160.7888480266954, "value": 87858.28198155282},
      "peak_deceleration": {"time": 160.78884802603747, "value": 6.758329383196325}
    },
    "n_steps": 193,
    "n_rhs_evaluations": 4901,
    "elapsed_s": 0.2032200419344008
  },
  "units": {"time_s": "s", "altitude_m": "m", "...": "..."},
  "history": {
    "time_s": [0.0, 2.0, 4.0, "..."],
    "altitude_m": [80000.0, 79965.08..., "..."]
  }
}
```

The file is indented, with each history column on one line. Peak values are in
SI: the dynamic pressure in Pa, the deceleration $D/m$ in m/s².

## History and units

The history is sampled every `sample_interval` seconds from the dense output of
the integrator, with the start, the end, every event and every detected peak
added as rows. The values are in SI, angles in degrees, and are written with
full precision: they read back bit for bit. The columns and their units:

| column | unit | column | unit |
|---|---|---|---|
| `time_s` | s | `viscosity_pa_s` | Pa s |
| `altitude_m` | m | `unit_reynolds_1_m` | 1/m |
| `speed_m_s` | m/s | `dynamic_pressure_pa` | Pa |
| `flight_path_angle_deg` | deg | `lift_coefficient` | - |
| `heading_deg` | deg | `drag_coefficient` | - |
| `latitude_deg` | deg | `lift_to_drag` | - |
| `longitude_deg` | deg | `bank_angle_deg` | deg |
| `radius_m` | m | `angle_of_attack_deg` | deg |
| `downrange_m` | m | `deceleration_m_s2` | m/s^2 |
| `crossrange_m` | m | `deceleration_g` | g0 |
| `density_kg_m3` | kg/m^3 | `lift_acceleration_m_s2` | m/s^2 |
| `pressure_pa` | Pa | `specific_energy_j_kg` | J/kg |
| `temperature_k` | K | | |
| `sound_speed_m_s` | m/s | | |
| `mach` | - | | |

They are followed by one `<name>_integral` column per integrated path
function (its unit times s). A path function registered from Python with
`record` adds a column `<name>` in the unit it declares, before the
integrals. The built-in path functions are never recorded: their values are
the columns `dynamic_pressure_pa`, `deceleration_g` and `mach` above. No path
function can overwrite a column: one whose `<name>` or `<name>_integral` equals
a column above, or another path function's column, is refused.

Downrange is $R_p$ times the angle along the initial great circle (start point
and initial heading) to the foot of the perpendicular from the point;
crossrange is $R_p$ times the angle off that great circle, positive to the
right of the initial heading. The specific energy is the rotating-frame
(Jacobi) energy of the [equations of motion](../models/equations-of-motion.md#energy).
The deceleration is the drag acceleration $D/m$ (lift not included, as in the
notes' `allen_eggers_deceleration`); in g0 it is divided by $g_0 = 9.80665$ m/s².
On the flat model, downrange is the state $x$, crossrange is zero, and radius,
latitude, longitude and heading are undefined.

**NaN.** JSON has no NaN. Undefined values (the Mach number and L/D in vacuum,
the position on the globe and the heading of the flat model) are written as
`null` and read back as NaN.

## Reading it in Python

```python
from flight_trajectory.results import read_result

result = read_result("trajectory.json")
history = result.history          # column name -> numpy array (null as NaN)
print(result.units["altitude_m"], history["altitude_m"].max())
print(result.summary["termination"], result.provenance["provenance_hash"])
case = result.case()              # the embedded case, validated
```

Without flight-trajectory, any JSON reader does: in Python
`json.load(open("trajectory.json"))["history"]["altitude_m"]` (with `None` for
null), in MATLAB `jsondecode(fileread("trajectory.json")).history.altitude_m`.

## The Tecplot file `<stem>.dat`

With `formats = ["json", "dat"]` in `[output]`, the run also writes the history
as a Tecplot ASCII file: one POINT zone in double precision, UTF-8, with the
variable names and their units, in plotting units:

| variable | history column |
|---|---|
| `t [s]` | `time_s` |
| `H [km]` | `altitude_m` / 1000 |
| `V [km/s]` | `speed_m_s` / 1000 |
| `Γ [deg]` | `flight_path_angle_deg` |
| `ψ [deg]` | `heading_deg` |
| `φ [deg]` | `latitude_deg` |
| `θ [deg]` | `longitude_deg` |
| `downrange [km]` | `downrange_m` / 1000 |
| `crossrange [km]` | `crossrange_m` / 1000 |
| `Mach` | `mach` |
| `q [kPa]` | `dynamic_pressure_pa` / 1000 |
| `deceleration [g]` | `deceleration_g` |
| `Re₁ [1/m]` | `unit_reynolds_1_m` |
| `T [K]` | `temperature_k` |
| `p [Pa]` | `pressure_pa` |
| `ρ [kg/m³]` | `density_kg_m3` |
| `L/D` | `lift_to_drag` |
| `σ [deg]` | `bank_angle_deg` |

followed by the recorded path functions and the integrals in their own units
(`dynamic_pressure_integral [Pa s]`; no brackets for a dimensionless one). Values are written with 11 significant digits.

Tecplot ASCII has no NaN either: undefined values are written as
`-1.0e+30`. A comment line in the header and the dataset auxiliary data
`nan_value` say so; in Tecplot, value blanking (blank where the variable is
less than $-10^{29}$) hides them.

```text
TITLE = "flight-trajectory: example glider"
# undefined values (Mach and L/D in vacuum; position and heading of the flat model) are -1.0e+30: blank them with value blanking
VARIABLES = "t [s]", "H [km]", "V [km/s]", "Γ [deg]", ..., "σ [deg]", "dynamic_pressure [Pa]", "dynamic_pressure_integral [Pa s]"
DATASETAUXDATA nan_value = "-1.0e+30"
ZONE T="trajectory", I=1077, F=POINT, DT=(DOUBLE DOUBLE ...)
0.0000000000e+00 8.0000000000e+01 6.0000000000e+00 -1.0000000000e+00 9.0000000000e+01 ...
```

`flight_trajectory.output.read_dat` reads it back into a dict of arrays.
