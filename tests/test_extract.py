"""
extract: condition folders named by their conditions, the flow_config.toml in
them, flow-state accepting it as it is, refusal of existing folders.
"""

import json
import subprocess
import tomllib
from pathlib import Path

import pytest
from typer.testing import CliRunner

from flight_trajectory.cli import app
from flight_trajectory.examples import copy_example
from flight_trajectory.output import RunOutput, condition_folder_name, extract, run_case

runner = CliRunner()

# a glider through Mach 8 and Mach 12 once each
CASE = """
[meta]
name = "extract glider"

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

[planet]
model = "spherical-nonrotating"

[output]
sample_interval = 20.0
"""


@pytest.fixture
def glider(tmp_path: Path) -> RunOutput:
    """The glider, run into tmp_path."""
    path = tmp_path / "glider.toml"
    path.write_text(CASE)
    return run_case(path)


def test_folder_name() -> None:
    """The owner's convention: two decimals, fixed integer digits, 'pt' for the point."""
    assert condition_folder_name(8.0, 4.52e6, 226.51) == "mach_08pt00_re1_04pt52e6_t0_0226pt51_k"
    assert (
        condition_folder_name(12.345, 0.1234e6, 1234.567)
        == "mach_12pt35_re1_00pt12e6_t0_1234pt57_k"
    )
    assert (
        condition_folder_name(7.999999999999998, 1.6749e6, 233.05196)
        == "mach_08pt00_re1_01pt67e6_t0_0233pt05_k"
    )


def test_folder_and_file(glider: RunOutput) -> None:
    """One folder per point next to the result file, named by its conditions, with flow_config.toml."""
    paths = extract(glider.result_path, ["mach=8"])
    assert len(paths) == 1
    path = paths[0]
    assert path.name == "flow_config.toml"
    assert path.parent.parent == glider.result_path.parent

    # the file: flow-state keys and the [meta] table
    config = tomllib.loads(path.read_text())
    assert set(config) == {"mach", "pres", "temp", "lref", "meta"}
    assert config["mach"] == pytest.approx(8.0, rel=1e-12)
    assert config["lref"] == 0.034
    meta = config["meta"]
    assert meta["case"] == "extract glider"
    assert meta["point"] == "mach_8"
    assert meta["point_spec"] == "mach=8"
    assert meta["provenance_hash"] == glider.provenance["provenance_hash"]
    assert meta["history_file"] == "glider.json"

    # the folder is named by the state at the point
    row = glider.result.history([meta["time"]])
    expected = condition_folder_name(
        row["mach"][0], row["unit_reynolds_1_m"][0], row["temperature_k"][0]
    )
    assert path.parent.name == expected
    assert config["pres"] == row["pressure_pa"][0]
    assert config["temp"] == row["temperature_k"][0]


def test_flow_state_accepts_it(glider: RunOutput, flow_state_exe: str) -> None:
    """flow-state run, started in the folder without arguments, reads the file as it is."""
    (path,) = extract(glider.result_path, ["event=peak_dynamic_pressure"])
    proc = subprocess.run(
        [flow_state_exe, "run", "-q"], cwd=path.parent, capture_output=True, text=True
    )
    assert proc.returncode == 0, proc.stderr
    state = json.loads((path.parent / "flow_conditions.json").read_text())
    config = tomllib.loads(path.read_text())
    assert state["mach"][0] == pytest.approx(config["mach"], rel=1e-14)
    assert state["provenance"]["meta"]["point"] == "event_peak_dynamic_pressure"


def test_outdir_and_refusal(glider: RunOutput, tmp_path: Path) -> None:
    """-o puts the folders elsewhere; an existing folder is refused, writing nothing, unless force."""
    target = tmp_path / "conditions"
    first = extract(glider.result_path, ["mach=8"], target)
    assert first[0].parent.parent == target

    # refused: neither the existing nor the new point is written
    first[0].write_text("changed")
    with pytest.raises(FileExistsError):
        extract(glider.result_path, ["mach=12", "mach=8"], target)
    assert first[0].read_text() == "changed"
    assert len(list(target.iterdir())) == 1

    # force: both written
    paths = extract(glider.result_path, ["mach=12", "mach=8"], target, force=True)
    assert len(paths) == 2
    assert first[0].read_text() != "changed"


def test_same_point_twice_is_an_error(glider: RunOutput) -> None:
    """Two specs at the same conditions would share a folder: an error, nothing written."""
    with pytest.raises(ValueError, match="both give the folder"):
        extract(glider.result_path, ["mach=8", "mach=8"])
    assert not any(path.is_dir() for path in glider.result_path.parent.iterdir())


def test_changed_case_is_refused(glider: RunOutput) -> None:
    """extract checks the embedded case against its hash before integrating."""
    document = json.loads(glider.result_path.read_text())
    document["case"]["text"] = document["case"]["text"].replace("13000.0", "12000.0")
    glider.result_path.write_text(json.dumps(document))
    with pytest.raises(ValueError, match="SHA-256"):
        extract(glider.result_path, ["mach=8"])


def test_vacuum_point(tmp_path: Path) -> None:
    """A point in vacuum gets no folder; extract with only such points is one error line."""
    copy_example("kepler-arc", tmp_path)
    out = run_case(tmp_path / "trajectory.toml")
    assert extract(out.result_path, ["event=apogee"]) == []
    result = runner.invoke(app, ["extract", "-r", str(out.result_path), "--at", "event=apogee"])
    assert result.exit_code == 1
    assert result.output.endswith("error: no condition file written: every point is in vacuum\n")
