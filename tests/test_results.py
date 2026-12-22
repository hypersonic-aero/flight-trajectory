"""
The result file <stem>.json and the plot-ready <stem>.dat: keys, units, NaN as
null, the round trip, and the .dat's variables and values against the JSON.
"""

import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from flight_trajectory.examples import copy_example
from flight_trajectory.output import DAT_COLUMNS, DAT_NAN, RunOutput, read_dat, run_case
from flight_trajectory.results import SCHEMA_VERSION, TOP_LEVEL_KEYS, read_result
from flight_trajectory.simulate import HISTORY_UNITS

# a glider with two built-in path functions, both integrated (built-ins are never
# recorded: their values are history columns already)
CASE = """
[meta]
name = "result-file glider"

[vehicle]
mass = 1000.0
reference_area = 1.0
nose_radius = 0.034
[vehicle.aero]
ballistic_coefficient = 13000.0
lift_to_drag = 2.6

[initial]
altitude = 50000.0
speed = 5000.0
flight_path_angle = 0.0
heading = 270.0
latitude = 34.0
longitude = -120.0

[[path_functions]]
name = "dynamic_pressure"
integrate = true
integral_scale = 1e8

[[path_functions]]
name = "mach"
integrate = true

[output]
sample_interval = 20.0
formats = ["json", "dat"]
"""


@pytest.fixture(scope="module")
def glider(tmp_path_factory: pytest.TempPathFactory) -> RunOutput:
    """The glider, run with the library into its own folder."""
    folder = tmp_path_factory.mktemp("glider")
    path = folder / "glider.toml"
    path.write_text(CASE)
    return run_case(path)


@pytest.fixture(scope="module")
def vacuum_arc(tmp_path_factory: pytest.TempPathFactory) -> RunOutput:
    """The kepler-arc example: no atmosphere, so Mach is NaN everywhere."""
    folder = tmp_path_factory.mktemp("kepler")
    copy_example("kepler-arc", folder)
    return run_case(folder / "trajectory.toml")


def test_outputs(glider: RunOutput) -> None:
    """A run writes <stem>.json and <stem>.dat next to the case file, nothing else."""
    folder = glider.result_path.parent
    assert sorted(path.name for path in folder.iterdir()) == [
        "glider.dat",
        "glider.json",
        "glider.toml",
    ]
    assert glider.dat_path == folder / "glider.dat"


def test_top_level_keys(glider: RunOutput) -> None:
    """The top-level keys, in order, and their contents."""
    document = json.loads(glider.result_path.read_text())
    assert tuple(document) == TOP_LEVEL_KEYS
    assert document["schema_version"] == SCHEMA_VERSION == 1
    assert document["generator"]["name"] == "flight-trajectory"
    assert document["generated"].endswith("+00:00")

    # the case: name, hash and the text as it is
    case_path = glider.result_path.with_suffix(".toml")
    assert document["case"]["file"] == "glider.toml"
    assert document["case"]["text"] == case_path.read_text()
    assert document["provenance"]["input"]["sha256"] == document["case"]["sha256"]

    # provenance and summary as the run made them (the summary through JSON)
    assert document["provenance"] == glider.provenance
    assert document["summary"]["termination"] == glider.result.termination
    assert document["summary"]["peaks"] == glider.result.peaks


def test_units(glider: RunOutput) -> None:
    """Every history column has a unit: the fixed ones, then the path functions and integrals."""
    document = json.loads(glider.result_path.read_text())
    units = document["units"]
    assert list(units) == list(document["history"])
    for name, unit in HISTORY_UNITS.items():
        assert units[name] == unit
    # the integrals of dynamic pressure [Pa s] and of mach [s]
    extra = {name: unit for name, unit in units.items() if name not in HISTORY_UNITS}
    assert extra == {"dynamic_pressure_integral": "Pa s", "mach_integral": "s"}


def test_units_of_a_path_function_named_like_a_column(tmp_path: Path) -> None:
    """The deceleration_g path function leaves the fixed column deceleration_g as it is, unit g0."""
    path = tmp_path / "decel.toml"
    path_function = '[[path_functions]]\nname = "deceleration_g"\nstop_above = 10.0\n\n'
    path.write_text(CASE.replace("[output]", path_function + "[output]"))
    out = run_case(path)
    units = read_result(out.result_path).units
    assert units["deceleration_g"] == "g0"
    assert list(units).count("deceleration_g") == 1


def test_round_trip(glider: RunOutput) -> None:
    """The history reads back bit for bit: equal to Result.history at the stored times."""
    result_file = read_result(glider.result_path)
    times = result_file.history["time_s"]
    expected = glider.result.history(times)
    assert list(result_file.history) == list(expected)
    for name, values in expected.items():
        np.testing.assert_array_equal(result_file.history[name], values)
    assert result_file.units == glider.result.history_units()
    assert result_file.label() == "result-file glider"
    result_file.verify_case()


def test_nan_as_null(vacuum_arc: RunOutput) -> None:
    """NaN (Mach in vacuum) is null in the file and NaN when read back."""
    document = json.loads(vacuum_arc.result_path.read_text())
    assert all(value is None for value in document["history"]["mach"])
    result_file = read_result(vacuum_arc.result_path)
    assert np.all(np.isnan(result_file.history["mach"]))
    assert np.all(np.isfinite(result_file.history["altitude_m"]))
    # standard JSON only: no NaN literal anywhere
    assert "NaN" not in vacuum_arc.result_path.read_text()


def test_changed_case_text_is_refused(glider: RunOutput, tmp_path: Path) -> None:
    """A result whose embedded case was edited fails the hash check."""
    document = json.loads(glider.result_path.read_text())
    document["case"]["text"] = document["case"]["text"].replace("13000.0", "14000.0")
    edited = tmp_path / "edited.json"
    edited.write_text(json.dumps(document))
    with pytest.raises(ValueError, match="does not match its SHA-256"):
        read_result(edited).verify_case()


def test_not_a_result_file(tmp_path: Path) -> None:
    """Missing keys or another schema version are clear errors."""
    path = tmp_path / "x.json"
    path.write_text(json.dumps({"schema_version": 1}))
    with pytest.raises(ValueError, match="not a flight-trajectory result file"):
        read_result(path)
    document = {key: {} for key in TOP_LEVEL_KEYS}
    document["schema_version"] = 2
    path.write_text(json.dumps(document))
    with pytest.raises(ValueError, match="schema version 2"):
        read_result(path)


def test_dat_variables(glider: RunOutput) -> None:
    """The .dat's variables: the fixed columns with units, then the path functions in their units."""
    text = glider.dat_path.read_text(encoding="utf-8")
    assert text.startswith('TITLE = "flight-trajectory: result-file glider"\n')
    variables = read_dat(glider.dat_path)
    expected = [name for name, _, _ in DAT_COLUMNS]
    expected += ["dynamic_pressure_integral [Pa s]", "mach_integral [s]"]
    assert list(variables) == expected
    assert expected[:4] == ["t [s]", "H [km]", "V [km/s]", "Γ [deg]"]
    assert "ρ [kg/m³]" in expected and "Re₁ [1/m]" in expected
    # double precision in Tecplot, one zone with one row per history row
    assert f"I={variables['t [s]'].size}, F=POINT, DT=(DOUBLE" in text


def test_dat_values(glider: RunOutput) -> None:
    """The .dat's values are the JSON's, converted to plotting units, to the 11 digits written."""
    history = read_result(glider.result_path).history
    variables = read_dat(glider.dat_path)
    for name, column, factor in DAT_COLUMNS:
        np.testing.assert_allclose(variables[name], history[column] * factor, rtol=1e-10, atol=0.0)
    np.testing.assert_allclose(
        variables["dynamic_pressure_integral [Pa s]"],
        history["dynamic_pressure_integral"],
        rtol=1e-10,
    )
    np.testing.assert_allclose(variables["H [km]"], history["altitude_m"] / 1e3, rtol=1e-10)
    np.testing.assert_allclose(
        variables["q [kPa]"], history["dynamic_pressure_pa"] / 1e3, rtol=1e-10
    )


def test_dat_nan(vacuum_arc: RunOutput, tmp_path: Path) -> None:
    """NaN is written as DAT_NAN, a number Tecplot reads, and read back as NaN."""
    case = tmp_path / "trajectory.toml"
    shutil.copy(vacuum_arc.result_path.with_suffix(".toml"), case)
    case.write_text(case.read_text().replace("[output]\n", '[output]\nformats = ["dat"]\n'))
    out = run_case(case)
    text = out.dat_path.read_text(encoding="utf-8")
    assert "nan" not in text.lower().replace("nan_value", "")
    assert f"{DAT_NAN:.10e}" in text
    assert np.all(np.isnan(read_dat(out.dat_path)["Mach"]))
