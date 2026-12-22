"""
Run a case and write its outputs; condition files at points of a finished run.

A run writes, next to the case file (or into the output folder):

- ``<stem>.json``: the result file (``results``): the case, provenance,
  summary, units and the time history
- ``<stem>.dat``, if ``[output] formats`` includes "dat": the time history as
  a plot-ready Tecplot ASCII file

``extract`` integrates the case embedded in a result file again and writes one
condition folder per point, named by its conditions, with a flow-state
``flow_config.toml``.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

import datetime
import hashlib
import json
import logging
import math
import platform
import re
import subprocess
import tomllib
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from importlib.metadata import PackageNotFoundError, version
from pathlib import Path
from typing import Any

import numpy as np

from flight_trajectory import __version__
from flight_trajectory.case import CaseConfig, build_trajectory, read_case
from flight_trajectory.constants import CITATIONS
from flight_trajectory.pathfunctions import PathFunction
from flight_trajectory.results import ResultFile, read_result, result_document, write_result
from flight_trajectory.simulate import HISTORY_UNITS, Result

# package logger (debug output; the CLI's --verbose switches it on)
logger = logging.getLogger(__name__)

# quantities a point can be given in: quantity=value
POINT_QUANTITIES = ("time", "altitude", "speed", "mach", "event")

# name of the condition file in each condition folder: the file `flow-state run` reads by default
CONDITION_FILE = "flow_config.toml"

# the files of the package that the source hash covers: every .py file, and the
# package data. The package-data patterns are those of [tool.setuptools.package-data]
# in pyproject.toml (a test keeps the two equal), so the hash is the same for a
# work tree and for an installed wheel.
SOURCE_PATTERNS = (
    "**/*.py",
    "templates/*.toml",
    "examples/*/*.toml",
    "examples/*/*.dat",
    "examples/*/*.csv",
)


# --------------------------------------------------
# versions and git state
# --------------------------------------------------
def _package_version(name: str) -> str | None:
    """Installed version of a distribution, or None."""

    # read the installed metadata
    try:
        installed = version(name)
    except PackageNotFoundError:
        installed = None

    return installed


def git_state(package_dir: str | Path | None = None, version_string: str | None = None) -> dict:
    """
    Git commit and dirty flag of the flight-trajectory source.

    Git is asked only when the package runs from flight-trajectory's own work
    tree: the top level of the git repository holding the package folder has a
    ``pyproject.toml`` whose ``[project] name`` is ``flight-trajectory``, and
    the package folder is that top level's ``src/flight_trajectory``. Then the
    commit is ``HEAD``, dirty means ``git status --porcelain`` lists anything,
    and ``"from"`` is ``"git"``.

    In every other case (an installed wheel, also one in a virtual environment
    inside some other git repository; no git; no repository) the state comes
    from the setuptools-scm version string, ``"from"`` is ``"version"``: the
    commit from ``+g<hash>``, dirty from ``.d<date>`` in the local part. A
    release version without a local part (``0.2.0``) carries no commit:
    ``"commit": None, "dirty": False``; the version identifies the release and
    ``source_sha256`` the source.

    Args:
        package_dir: The package folder (default: the one this module runs from).
        version_string: The package version (default: ``__version__``).

    Returns:
        A dict with "commit" (str or None), "dirty" (bool) and "from"
        ("git" or "version").
    """

    # default to the running package and its installed version
    if package_dir is None:
        package_dir = Path(__file__).parent
    if version_string is None:
        version_string = __version__

    # convert to Path object, without symlinks, so path comparisons are exact
    source = Path(package_dir).resolve()

    # git's answer counts only for flight-trajectory's own work tree
    if _is_own_work_tree(source):
        state = _state_from_git(source)
    else:
        state = None

    # git not usable there (no commit yet, git failed): fall back to the version string
    if state is None:
        state = _state_from_version(version_string)

    return state


def _is_own_work_tree(source: Path) -> bool:
    """
    True if ``source`` is ``src/flight_trajectory`` of a flight-trajectory work tree.

    A virtual environment inside any other git repository (a user's project
    with a ``.venv``, or a clone of flight-trajectory with a non-editable
    install) puts the package folder inside that repository too; the checks of
    the top level's project name and of the package folder's place in it keep
    git's answer for that repository out of the provenance.
    """
    own_tree = False

    # ask git for the top level of the repository holding the package folder
    try:
        toplevel_text = subprocess.run(
            ["git", "-C", str(source), "rev-parse", "--show-toplevel"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        # no git, or the folder is in no repository
        toplevel_text = ""

    # check the place of the package folder and the project name
    if toplevel_text:
        toplevel = Path(toplevel_text).resolve()
        expected_source = toplevel / "src" / "flight_trajectory"
        pyproject = toplevel / "pyproject.toml"
        if expected_source == source and pyproject.is_file():
            # read the project name; an unreadable pyproject.toml is not ours
            try:
                project = tomllib.loads(pyproject.read_text(encoding="utf-8")).get("project", {})
                project_name = project.get("name")
            except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError):
                project_name = None
            own_tree = project_name == "flight-trajectory"

    # debug output for devs
    logger.debug(
        "package folder %s; git top level %r; own work tree: %s", source, toplevel_text, own_tree
    )

    return own_tree


def _state_from_git(source: Path) -> dict | None:
    """Commit and dirty flag from git for a work tree, or None if git fails."""

    # ask git for HEAD and for changed or untracked files
    try:
        commit = subprocess.run(
            ["git", "-C", str(source), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout.strip()
        status = subprocess.run(
            ["git", "-C", str(source), "status", "--porcelain"],
            capture_output=True,
            text=True,
            timeout=10,
            check=True,
        ).stdout
        state = {"commit": commit, "dirty": bool(status.strip()), "from": "git"}
    except (OSError, subprocess.SubprocessError):
        # e.g. a repository without a commit yet
        state = None

    return state


def _state_from_version(version_string: str) -> dict:
    """
    Commit and dirty flag from a setuptools-scm version string.

    Examples: ``0.2.1.dev3+g1a2b3c4.d20261220`` (commit 1a2b3c4, dirty),
    ``0.2.0+d20261220`` (dirty release tag, no commit), ``0.2.0`` (release:
    no commit, clean).
    """

    # the local part follows "+"; a release has none
    if "+" in version_string:
        local = version_string.split("+", 1)[1]
    else:
        local = ""

    # commit: g<hash> in the local part
    match = re.search(r"(?:^|\.)g([0-9a-f]+)", local)
    if match:
        commit = match.group(1)
    else:
        commit = None

    # dirty: d<date> in the local part
    dirty = re.search(r"(?:^|\.)d[0-9]{8}", local) is not None

    state = {"commit": commit, "dirty": dirty, "from": "version"}

    return state


def file_hash(path: str | Path) -> str:
    """SHA-256 of a file's bytes."""
    digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    return digest


def source_sha256(package_dir: str | Path | None = None) -> str:
    """
    SHA-256 over the source files of the flight_trajectory package.

    The files are those of ``SOURCE_PATTERNS`` under the package folder (every
    ``.py`` file and the package data; caches such as ``__pycache__`` are not
    matched), sorted by their path relative to the package folder. For each
    file, its relative path (POSIX form), its size in bytes and its bytes enter
    the hash, each followed by a zero byte, so a renamed or moved file changes
    the hash as well as an edited one. The package folder of a work tree
    (``src/flight_trajectory``) and of an installed wheel give the same hash for
    the same source.

    Args:
        package_dir: The package folder (default: the one this module runs from).

    Returns:
        The hex digest.
    """

    # default: the package this module belongs to
    if package_dir is None:
        package_dir = Path(__file__).resolve().parent
    root = Path(package_dir)

    # collect: the files of every pattern, once each, by relative path
    files = {}
    for pattern in SOURCE_PATTERNS:
        for path in root.glob(pattern):
            if path.is_file():
                relative = path.relative_to(root).as_posix()
                files[relative] = path

    # hash: path, size and bytes of each file, in sorted order
    digest = hashlib.sha256()
    for relative in sorted(files):
        data = files[relative].read_bytes()
        digest.update(relative.encode("utf-8") + b"\0")
        digest.update(str(len(data)).encode("ascii") + b"\0")
        digest.update(data + b"\0")
    source_hash = digest.hexdigest()

    return source_hash


# --------------------------------------------------
# JSON-safe values
# --------------------------------------------------
def _json_dict(value: dict) -> dict:
    """Dict with string keys and JSON-safe values."""
    converted = {str(k): _jsonable(v) for k, v in value.items()}
    return converted


def _json_list(value: list | tuple) -> list:
    """List of JSON-safe values."""
    converted = [_jsonable(v) for v in value]
    return converted


def _json_float(value: float | np.floating) -> float | None:
    """Python float; None (JSON null) for NaN and infinity, which JSON does not have."""
    number = float(value)
    if math.isfinite(number):
        converted = number
    else:
        converted = None
    return converted


def _json_int(value: np.integer) -> int:
    """Python int."""
    converted = int(value)
    return converted


def _json_bool(value: np.bool_) -> bool:
    """Python bool."""
    converted = bool(value)
    return converted


# (types, converter), checked in this order; other values are kept as they are
_JSON_CONVERTERS: tuple[tuple[type | tuple[type, ...], Callable[[Any], Any]], ...] = (
    (dict, _json_dict),
    ((list, tuple), _json_list),
    ((np.floating, float), _json_float),
    (np.integer, _json_int),
    (np.bool_, _json_bool),
)


def _jsonable(value: Any) -> Any:
    """Copy of a value with numpy types and non-finite floats made JSON-safe."""

    # first converter whose types match; containers recurse through _jsonable
    converted = value
    for types, convert in _JSON_CONVERTERS:
        if isinstance(value, types):
            converted = convert(value)
            break

    return converted


# --------------------------------------------------
# provenance
# --------------------------------------------------


def provenance(result: Result, case_path: Path | None, started: str) -> dict:
    """
    Provenance of a run (JSON-ready), with its hash.

    The hash covers everything except the timing fields, so two runs of the same
    input with the same software have the same hash. The software is named by
    its version, its git state and ``source_sha256``, the hash of the package's
    source files, which also tells an edited work tree or install from the
    release.

    Args:
        result: The integrated trajectory.
        case_path: The case file (None for a model built in Python).
        started: Start time of the run (ISO 8601, UTC).

    Returns:
        The provenance record, with "provenance_hash" and the timing in "run".
    """

    # input file and its hash
    if case_path:
        input_file = str(case_path)
        input_hash = file_hash(case_path)
    else:
        input_file = None
        input_hash = None

    # record: everything that determines the result
    model = result.model
    record = {
        "tool": "flight-trajectory",
        "version": __version__,
        "git": git_state(),
        "source_sha256": source_sha256(),
        "input": {
            "file": input_file,
            "sha256": input_hash,
        },
        "dependencies": {
            "flowstate": _package_version("flowstate"),
            "gas-models": _package_version("gas-models"),
            "atmosphere-models": _package_version("atmosphere-models"),
            "numpy": np.__version__,
            "scipy": _package_version("scipy"),
            "python": platform.python_version(),
        },
        "models": {
            "planet": model.planet.describe(),
            "atmosphere": model.atmosphere.describe(),
            "vehicle": model.vehicle.describe(),
            "control": model.control.describe(),
            "path_functions": [pf.describe() for pf in model.path_functions],
            "free_stream": {
                "gas": "gas_models PerfectGas.air() (gamma 1.4, R = R*/M0)",
                "viscosity": "gas_models Sutherland.air()",
            },
            "citations": {
                "equations_of_motion": model.planet.describe()["citation_equations"],
                "earth_constants": CITATIONS["earth_constants"],
                "standard_gravity": CITATIONS["standard_gravity"],
                "atmosphere": getattr(model.atmosphere, "citation", ""),
                "aero_forces": "miele_1989 eqs (61a), (61c), p. 30",
            },
        },
        "integrator": model.integrator.describe(),
        "events": model.events.describe(),
        "termination": result.termination,
    }

    # hash of the canonical JSON, then the timing (not hashed)
    record = _jsonable(record)
    canonical = json.dumps(record, sort_keys=True, separators=(",", ":"))
    record["provenance_hash"] = hashlib.sha256(canonical.encode()).hexdigest()
    record["run"] = {
        "started_utc": started,
        "integration_s": result.elapsed,
    }
    return record


# --------------------------------------------------
# sampling and points
# --------------------------------------------------
def parse_point(spec: str) -> tuple[str, str | float]:
    """
    Parse 'quantity=value' (time, altitude, speed, mach, event).

    Args:
        spec: The point, e.g. "mach=10" or "event=apogee".

    Returns:
        (quantity, value): the value is a float, or the event name for "event".

    Raises:
        ValueError: The spec has no "=", an unknown quantity, or a value that is not a number.
    """

    # check
    if "=" not in spec:
        raise ValueError(f"point '{spec}': use quantity=value, e.g. mach=10")
    name_part, value_part = spec.split("=", 1)
    name = name_part.strip()
    text = value_part.strip()
    if name not in POINT_QUANTITIES:
        raise ValueError(f"point '{spec}': quantity must be one of {POINT_QUANTITIES}")

    # events are names, the other quantities numbers
    if name == "event":
        value = text
    else:
        value = float(text)

    return name, value


@dataclass(slots=True)
class Point:
    """An extracted point."""

    label: str
    spec: str
    time: float


def find_points(result: Result, specs: list[str]) -> list[Point]:
    """
    Points of a result for the specs; a value crossed several times gives several points.

    A point's label is its spec in lowercase with other characters replaced by
    "_" ("mach=10" gives mach_10); a value crossed several times gets the number
    of the crossing and the branch ("altitude_30000_2_ascent").

    Args:
        result: The integrated trajectory.
        specs: Points as quantity=value.

    Returns:
        The points, in the order of the specs and, per spec, in time.

    Raises:
        ValueError: A spec is malformed or its point is not reached in this run.
    """
    points = []
    for spec in specs:
        # parse
        name, value = parse_point(spec)

        # times of the point: the event's time, or every crossing of the value
        if name == "event":
            times = [result.event_time(value)]
        else:
            times = result.crossings(name, value)

        # check: reached
        if not times:
            raise ValueError(f"point '{spec}' is not reached in this run")

        # base of the label: the event name as it is, numbers in short form (mach_10)
        if name == "event":
            base = f"{name}_{value}"
        else:
            base = f"{name}_{value:g}"

        # label each crossing; ascent or descent from the sign of Gamma there
        for k, t in enumerate(times):
            gamma = result.history([t])["flight_path_angle_deg"][0]
            if gamma > 0:
                branch = "ascent"
            else:
                branch = "descent"
            label = re.sub(r"[^a-z0-9_.-]", "_", base.lower())
            if len(times) > 1:
                label += f"_{k + 1}_{branch}"
            points.append(Point(label, spec, float(t)))
    return points


def sample_times(result: Result, interval: float, extra: Iterable[float] = ()) -> np.ndarray:
    """
    Output times: every interval, the end, the events, the peaks and the extra times.

    Args:
        result: The integrated trajectory.
        interval: Time between regular samples [s].
        extra: More times, e.g. those of the extracted points [s].

    Returns:
        The sorted times [s].
    """

    # regular samples from the start, and the end
    t0, t1 = result.t_start, result.t_end
    times = list(np.arange(t0, t1, interval)) + [t1]

    # event times inside the run, the peaks and the extra times
    for values in result.events.values():
        times += [t for t in values if t0 <= t <= t1]
    times += [p["time"] for p in result.peaks.values()]
    times += list(extra)

    # sort, drop duplicates
    times = np.unique(np.asarray(times, dtype=float))
    # merge times closer than 1 microsecond
    keep = np.concatenate([[True], np.diff(times) > 1e-6])
    merged = times[keep]

    return merged


# --------------------------------------------------
# the plot-ready Tecplot file <stem>.dat
# --------------------------------------------------
# columns of the .dat: (variable name with unit, history column, factor from the
# history's SI unit to the plotting unit). Path functions and their integrals
# follow in their own units. A new column needs its history column in
# simulate.HISTORY_UNITS.
DAT_COLUMNS = (
    ("t [s]", "time_s", 1.0),
    ("H [km]", "altitude_m", 1e-3),
    ("V [km/s]", "speed_m_s", 1e-3),
    ("Γ [deg]", "flight_path_angle_deg", 1.0),
    ("ψ [deg]", "heading_deg", 1.0),
    ("φ [deg]", "latitude_deg", 1.0),
    ("θ [deg]", "longitude_deg", 1.0),
    ("downrange [km]", "downrange_m", 1e-3),
    ("crossrange [km]", "crossrange_m", 1e-3),
    ("Mach", "mach", 1.0),
    ("q [kPa]", "dynamic_pressure_pa", 1e-3),
    ("deceleration [g]", "deceleration_g", 1.0),
    ("Re₁ [1/m]", "unit_reynolds_1_m", 1.0),
    ("T [K]", "temperature_k", 1.0),
    ("p [Pa]", "pressure_pa", 1.0),
    ("ρ [kg/m³]", "density_kg_m3", 1.0),
    ("L/D", "lift_to_drag", 1.0),
    ("σ [deg]", "bank_angle_deg", 1.0),
)

# Tecplot ASCII has no NaN: undefined values (Mach and L/D in vacuum, the
# position on the globe and the heading of the flat model) are written as this number, which
# value blanking in Tecplot hides (blank where the variable is < -1e29)
DAT_NAN = -1.0e30


def dat_columns(columns: dict[str, np.ndarray], units: dict[str, str]) -> dict[str, np.ndarray]:
    """
    The .dat's columns from the time history: plotting units, names with units.

    Args:
        columns: Time history, column name -> values in SI (``Result.history``
            or ``ResultFile.history``).
        units: Column name -> unit (``Result.history_units``).

    Returns:
        Variable name ("H [km]") -> values, in the order of ``DAT_COLUMNS``,
        then the path-function columns ("dynamic_pressure [Pa]"; no brackets for
        a dimensionless one).
    """

    # the fixed columns, converted
    variables = {}
    for name, column, factor in DAT_COLUMNS:
        variables[name] = np.asarray(columns[column], dtype=float) * factor

    # path functions and their integrals: every column that is not a fixed history column
    for column, values in columns.items():
        if column in HISTORY_UNITS:
            continue
        unit = units[column]
        if unit == "-":
            name = column
        else:
            name = f"{column} [{unit}]"
        variables[name] = np.asarray(values, dtype=float)

    return variables


def write_dat(
    columns: dict[str, np.ndarray], units: dict[str, str], path: Path, title: str
) -> None:
    """
    The plot-ready Tecplot ASCII file: one POINT zone, double precision, UTF-8.

    Args:
        columns: Time history, column name -> values in SI.
        units: Column name -> unit.
        path: File to write.
        title: Title of the Tecplot file.
    """

    # the variables in plotting units; NaN as DAT_NAN
    variables = dat_columns(columns, units)
    names = list(variables)
    rows = np.column_stack([variables[n] for n in names])
    rows = np.where(np.isfinite(rows), rows, DAT_NAN)

    # header: title, a comment on undefined values, the variables and the zone
    lines = [
        f'TITLE = "{title}"',
        f"# undefined values (Mach and L/D in vacuum; position and heading of the flat model) are "
        f"{DAT_NAN:.1e}: blank them with value blanking",
        "VARIABLES = " + ", ".join(f'"{n}"' for n in names),
        f'DATASETAUXDATA nan_value = "{DAT_NAN:.1e}"',
        f'ZONE T="trajectory", I={rows.shape[0]}, F=POINT, DT=('
        + " ".join(["DOUBLE"] * len(names))
        + ")",
    ]

    # one row per time, 11 significant digits
    for row in rows:
        lines.append(" ".join(f"{x:.10e}" for x in row))

    # write
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    # debug output for devs
    logger.debug("wrote Tecplot file %s: %d variables, %d rows", path, len(names), rows.shape[0])


def read_dat(path: str | Path) -> dict[str, np.ndarray]:
    """
    Read a .dat written by ``write_dat`` back (DAT_NAN as NaN).

    Args:
        path: The file.

    Returns:
        Variable name -> values.

    Raises:
        OSError: The file cannot be read.
        ValueError: A data line is not numbers, or rows and variables do not match.
    """

    # header lines: the variable names; data lines: numbers
    names: list[str] = []
    rows = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("VARIABLES"):
            names = re.findall(r'"([^"]*)"', line)
        elif line and (line[0].isdigit() or line[0] in "+-."):
            rows.append([float(x) for x in line.split()])

    # columns, the sentinel back to NaN
    table = np.array(rows, dtype=float).reshape(-1, len(names))
    table[table <= DAT_NAN * 0.1] = np.nan
    variables = {name: table[:, k] for k, name in enumerate(names)}

    return variables


# --------------------------------------------------
# condition files (flow-state) of points
# --------------------------------------------------
def _toml_bool(value: bool) -> str:
    """TOML boolean."""
    if value:
        literal = "true"
    else:
        literal = "false"
    return literal


def _toml_int(value: int | np.integer) -> str:
    """TOML integer."""
    literal = str(int(value))
    return literal


def _toml_float(value: float | np.floating) -> str:
    """TOML float; repr gives the shortest string that reads back to the same float."""
    literal = repr(float(value))
    return literal


# (types, writer), checked in this order: bool before int, because a bool is an int
_TOML_WRITERS: tuple[tuple[type | tuple[type, ...], Callable[[Any], str]], ...] = (
    (bool, _toml_bool),
    ((int, np.integer), _toml_int),
    ((float, np.floating), _toml_float),
)


def _toml_value(value: Any) -> str:
    """A TOML literal for a string, bool, int or float; anything else is written as a string."""

    # default: a quoted string (JSON string escapes are valid TOML)
    literal = json.dumps(str(value))

    # first writer whose types match
    for types, write in _TOML_WRITERS:
        if isinstance(value, types):
            literal = write(value)
            break

    return literal


def condition_folder_name(mach: float, unit_reynolds: float, temperature: float) -> str:
    """
    Folder name of a condition, in the owner's convention.

    ``mach_08pt00_re1_04pt52e6_t0_0226pt51_k``: the Mach number with two
    decimals and at least two integer digits, the unit Reynolds number in units
    of 1e6 the same way, and the static temperature [K] with two decimals and at
    least four integer digits; "pt" is the decimal point.

    Args:
        mach: Free-stream Mach number.
        unit_reynolds: Unit Reynolds number [1/m].
        temperature: Static temperature [K].

    Returns:
        The folder name.
    """

    # fixed-width numbers, the point spelled "pt"
    mach_text = f"{mach:05.2f}".replace(".", "pt")
    re1_text = f"{unit_reynolds / 1e6:05.2f}".replace(".", "pt")
    temp_text = f"{temperature:07.2f}".replace(".", "pt")

    name = f"mach_{mach_text}_re1_{re1_text}e6_t0_{temp_text}_k"
    return name


def condition_file(
    result: Result, point: Point, row: dict[str, np.ndarray], lref: float, meta_extra: dict
) -> str:
    """
    A flow-state condition file (TOML) for a point: mach, pres, temp, lref and a
    [meta] table. No altitude: flow-state would recompute p and T from its own
    atmosphere.

    Args:
        result: The integrated trajectory.
        point: The point.
        row: ``result.history([point.time])``, the state at the point.
        lref: Reference length of the condition file [m].
        meta_extra: More entries of the [meta] table (they override the defaults).

    Returns:
        The file's text.
    """

    # state at the point
    mach, pres, temp = row["mach"][0], row["pressure_pa"][0], row["temperature_k"][0]

    # [meta]: where the point is and where it came from
    model = result.model
    meta = {
        "source": "flight-trajectory",
        "point": point.label,
        "point_spec": point.spec,
        "time": point.time,
        "altitude": row["altitude_m"][0],
        "speed": row["speed_m_s"][0],
        "flight_path_angle_deg": row["flight_path_angle_deg"][0],
        "heading_deg": row["heading_deg"][0],
        "latitude_deg": row["latitude_deg"][0],
        "longitude_deg": row["longitude_deg"][0],
        "density": row["density_kg_m3"][0],
        "nose_radius": model.vehicle.nose_radius,
        "reference_area": model.vehicle.aero.reference_area,
        "atmosphere_model": model.atmosphere.name,
    }
    meta.update(meta_extra)

    # flow-state keys, then the [meta] table without missing values
    lines = [
        "# flow-state condition file written by flight-trajectory " + __version__,
        f"# point {point.label} ({point.spec}) at t = {point.time:.6f} s",
        f"mach = {_toml_value(mach)}",
        f"pres = {_toml_value(pres)}",
        f"temp = {_toml_value(temp)}",
        f"lref = {_toml_value(lref)}",
        "",
        "[meta]",
    ]
    for key, value in meta.items():
        if value is None or (isinstance(value, float) and not math.isfinite(value)):
            continue
        lines.append(f"{key} = {_toml_value(value)}")

    text = "\n".join(lines) + "\n"
    return text


def in_vacuum(row: dict[str, np.ndarray]) -> bool:
    """
    Whether flow-state has nothing to compute at a point: no Mach number, no pressure.

    Args:
        row: ``result.history([t])``, the state at the point.

    Returns:
        True in vacuum.
    """
    mach, pres, temp = row["mach"][0], row["pressure_pa"][0], row["temperature_k"][0]
    vacuum = not (np.isfinite(mach) and pres > 0.0 and np.isfinite(temp))
    return vacuum


def write_conditions(
    result: Result,
    points: list[Point],
    outdir: Path,
    lref: float,
    meta_extra: dict,
    history_times: np.ndarray,
    force: bool = False,
) -> list[Path]:
    """
    One condition folder per point in outdir, named by its conditions, with a ``flow_config.toml``.

    Points in vacuum get no folder (a warning names them). Nothing is written
    if a folder exists (unless force) or two points give the same folder name.

    Args:
        result: The integrated trajectory.
        points: The points.
        outdir: Where the folders go (created).
        lref: Reference length of the condition files [m].
        meta_extra: More entries of their [meta] tables.
        history_times: Times of the rows of the result's history [s]; each
            file records the nearest row.
        force: Overwrite the file of a folder that exists.

    Returns:
        The files written.

    Raises:
        FileExistsError: A folder exists and force is off.
        ValueError: Two points give the same folder name.
    """

    # the file of each point, keyed by its folder (vacuum points skipped)
    planned: dict[str, tuple[Point, str]] = {}
    for point in points:
        row = result.history([point.time])
        if in_vacuum(row):
            logger.warning(
                "warning: point %s (t = %.3f s) is in vacuum: no condition file",
                point.spec,
                point.time,
            )
            continue
        nearest_row = int(np.argmin(np.abs(history_times - point.time)))
        meta = dict(meta_extra)
        meta["history_row"] = nearest_row
        meta["history_row_time"] = float(history_times[nearest_row])
        text = condition_file(result, point, row, lref, meta)
        folder = condition_folder_name(
            row["mach"][0], row["unit_reynolds_1_m"][0], row["temperature_k"][0]
        )

        # check: one folder per point
        if folder in planned:
            raise ValueError(
                f"points {planned[folder][0].label} and {point.label} both give the folder {folder}"
            )
        planned[folder] = (point, text)

    # check: no folder exists (before anything is written)
    existing = [name for name in planned if (outdir / name).exists()]
    if existing and not force:
        raise FileExistsError(f"{', '.join(str(outdir / name) for name in existing)} exists")

    # write
    paths = []
    for folder, (point, text) in planned.items():
        path = outdir / folder / CONDITION_FILE
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        paths.append(path)

    # debug output for devs
    logger.debug("wrote %d condition folders to %s", len(paths), outdir)

    return paths


# --------------------------------------------------
# run a case
# --------------------------------------------------
@dataclass(slots=True)
class RunOutput:
    """What a run wrote."""

    result: Result
    result_path: Path
    dat_path: Path | None
    provenance: dict


def case_title(case: CaseConfig, case_path: Path) -> str:
    """
    Title of a case: [meta] name, else the file name without .toml.

    Args:
        case: The validated case.
        case_path: Its file (only the name is used).

    Returns:
        The title.
    """
    meta = case.meta or {}
    title = str(meta.get("name", case_path.stem))
    return title


def default_lref(case: CaseConfig) -> float:
    """
    lref of the condition files: [output] lref, else reference_length, else nose radius, else 1 m.

    Args:
        case: The validated case.

    Returns:
        The reference length [m].
    """
    lref = case.output.lref or case.vehicle.reference_length or case.vehicle.nose_radius or 1.0
    return lref


def run_case(
    case_path: str | Path,
    outdir: str | Path | None = None,
    extra_path_functions: list[PathFunction] | None = None,
) -> RunOutput:
    """
    Run a TOML case and write its result file ``<stem>.json`` (and ``<stem>.dat`` if asked for).

    Args:
        case_path: The case file.
        outdir: Folder of the outputs (created); default: the case file's folder.
        extra_path_functions: Path functions registered from Python.

    Returns:
        The result, the files written and the provenance.

    Raises:
        OSError: The case file cannot be read or the outputs not written.
        ValueError: The case is invalid (pydantic.ValidationError and
            tomllib.TOMLDecodeError are ValueErrors).
        RuntimeError: The integration failed.
    """

    # read and build
    case_path = Path(case_path)
    if outdir is None:
        outdir = case_path.parent
    outdir = Path(outdir)
    case = read_case(case_path)
    model, initial = build_trajectory(case, extra_path_functions)

    # integrate
    started = datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds")
    result = model.run(initial)

    # the time history at the output times
    times = sample_times(result, case.output.sample_interval)
    columns = result.history(times)
    units = result.history_units()

    # write: the result file, always
    outdir.mkdir(parents=True, exist_ok=True)
    prov = provenance(result, case_path, started)
    summary = _jsonable(result.summary())
    document = result_document(case_path, prov, summary, columns, units)
    result_path = outdir / f"{case_path.stem}.json"
    write_result(document, result_path)

    # write: the plot-ready Tecplot file, if asked for
    dat_path = None
    if "dat" in case.output.formats:
        dat_path = outdir / f"{case_path.stem}.dat"
        write_dat(columns, units, dat_path, f"flight-trajectory: {case_title(case, case_path)}")

    # debug output for devs
    logger.debug("wrote %s: %d history rows", result_path, times.size)

    run_output = RunOutput(result, result_path, dat_path, prov)
    return run_output


# --------------------------------------------------
# points of a finished run
# --------------------------------------------------
def rerun(result_file: ResultFile) -> Result:
    """
    Integrate the case embedded in a result file again.

    The integration is deterministic, so the dense output is that of the
    recorded run; points need it, because their state must be exact (event times
    by root finding), not interpolated in the stored history. Path functions
    registered from Python are not part of the case; for those use the library
    (``find_points``, ``write_conditions``).

    Args:
        result_file: From ``read_result``.

    Returns:
        The integrated trajectory.

    Raises:
        ValueError: The embedded case text does not match its hash, or the
            repeated integration ended differently.
    """

    # check: the case is the one that was run
    result_file.verify_case()

    # integrate again
    model, initial = build_trajectory(result_file.case())
    result = model.run(initial)

    # check: the same ending
    if result.termination != result_file.provenance["termination"]:
        raise ValueError(
            f"{result_file.path}: the repeated integration ended differently from the recorded run"
        )

    return result


def extract(
    result_path: str | Path,
    specs: list[str],
    outdir: str | Path | None = None,
    force: bool = False,
) -> list[Path]:
    """
    Condition folders at points of a finished run.

    Args:
        result_path: The result file ``<stem>.json``.
        specs: Points as quantity=value.
        outdir: Where the folders go (default: the result file's folder).
        force: Overwrite the files of folders that exist.

    Returns:
        The condition files written (``<folder>/flow_config.toml``).

    Raises:
        OSError: The result file cannot be read.
        FileExistsError: A condition folder exists and force is off.
        ValueError: The result file is not valid, its case was changed, the
            repeated integration ended differently, or a point is malformed or
            not reached.
    """

    # read the result and integrate its case again
    result_path = Path(result_path)
    result_file = read_result(result_path)
    result = rerun(result_file)
    case = result_file.case()

    # points
    points = find_points(result, specs)

    # [meta]: the case, the run it belongs to and the row of its history
    meta_extra = {
        "case": case_title(case, Path(result_file.case_file)),
        "provenance_hash": result_file.provenance["provenance_hash"],
        "history_file": result_path.name,
    }
    if outdir is None:
        target = result_path.parent
    else:
        target = Path(outdir)
    paths = write_conditions(
        result, points, target, default_lref(case), meta_extra, result_file.history["time_s"], force
    )

    return paths
