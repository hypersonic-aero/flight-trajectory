"""CLI tests: global options, init, run, extract, plot, and the one-line errors."""

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from flight_trajectory import __version__
from flight_trajectory.case import case_template, parse_case
from flight_trajectory.cli import app

runner = CliRunner()

CASE = """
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
formats = ["json", "dat"]
"""


def test_cli_help() -> None:
    """The CLI exposes help with its five commands."""
    result = runner.invoke(app, ["--help"])
    assert result.exit_code == 0
    for command in ("init", "run", "examples", "extract", "plot"):
        assert command in result.output


def test_cli_version() -> None:
    """-V and --version print the version and exit."""
    for flag in ("-V", "--version"):
        result = runner.invoke(app, [flag])
        assert result.exit_code == 0
        assert __version__ in result.output


def test_cli_run_and_extract(tmp_path: Path) -> None:
    """run -c -o writes <stem>.json and <stem>.dat into the folder, nothing else; extract adds condition folders."""
    case = tmp_path / "glide.toml"
    case.write_text(CASE)
    out = tmp_path / "run"

    # run: the outputs, named after the case file
    result = runner.invoke(app, ["run", "-c", str(case), "-o", str(out)])
    assert result.exit_code == 0, result.output
    assert sorted(path.name for path in out.iterdir()) == ["glide.dat", "glide.json"]
    document = json.loads((out / "glide.json").read_text())
    prov = document["provenance"]
    assert prov["termination"] == "ground_impact"
    assert prov["models"]["planet"]["model"] == "spherical-nonrotating"
    assert len(prov["provenance_hash"]) == 64
    assert document["case"]["file"] == "glide.toml"
    assert document["case"]["text"] == CASE

    # extract: one folder per point, next to the result file
    result = runner.invoke(
        app,
        [
            "extract",
            "-r",
            str(out / "glide.json"),
            "--at",
            "mach=8",
            "--at",
            "event=peak_dynamic_pressure",
        ],
    )
    assert result.exit_code == 0, result.output
    folders = sorted(path.name for path in out.iterdir() if path.is_dir())
    assert len(folders) == 2
    assert all(name.startswith("mach_") and name.endswith("_k") for name in folders)
    assert all((out / name / "flow_config.toml").is_file() for name in folders)

    # a second extract is refused, writing nothing; --force overwrites
    result = runner.invoke(app, ["extract", "-r", str(out / "glide.json"), "--at", "mach=8"])
    assert result.exit_code == 1
    assert result.output.startswith("error: ")
    assert "--force" in result.output
    result = runner.invoke(
        app, ["extract", "-r", str(out / "glide.json"), "--at", "mach=8", "--force"]
    )
    assert result.exit_code == 0, result.output


def test_cli_run_default_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """run without -c reads trajectory.toml and writes trajectory.json next to it; extract reads that by default."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "trajectory.toml").write_text(CASE)
    result = runner.invoke(app, ["run"])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "trajectory.json").is_file()
    assert (tmp_path / "trajectory.dat").is_file()

    # extract with the default result file, into -o
    result = runner.invoke(app, ["extract", "--at", "mach=10", "-o", "points"])
    assert result.exit_code == 0, result.output
    assert len(list((tmp_path / "points").glob("mach_10pt00_re1_*_k/flow_config.toml"))) == 1


def test_cli_two_cases_share_a_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """route_a.toml and route_b.toml in one folder give route_a.json and route_b.json."""
    monkeypatch.chdir(tmp_path)
    for name in ("route_a", "route_b"):
        (tmp_path / f"{name}.toml").write_text(CASE)
        result = runner.invoke(app, ["run", "-c", f"{name}.toml"])
        assert result.exit_code == 0, result.output
    for name in ("route_a", "route_b"):
        assert (tmp_path / f"{name}.json").is_file()


def test_cli_extract_missing_result(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """extract without a result file is one error line."""
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["extract", "--at", "mach=8"])
    assert result.exit_code == 1
    assert result.output == "error: result file trajectory.json not found\n"


def test_cli_old_points_key(tmp_path: Path) -> None:
    """A case file with the removed [output] points fails with one line naming the key."""
    case = tmp_path / "old.toml"
    case.write_text(CASE + 'points = ["mach=12"]\n')
    result = runner.invoke(app, ["run", "-c", str(case)])
    assert result.exit_code == 1
    assert result.output.count("\n") == 1
    assert result.output.startswith(f"error: {case}: output: points is not an [output] key")
    assert "flight-trajectory extract" in result.output


def test_cli_old_record_key(tmp_path: Path) -> None:
    """A case file with the removed [[path_functions]] record fails with one line naming the key and the column."""
    case = tmp_path / "old.toml"
    case.write_text(CASE + '\n[[path_functions]]\nname = "dynamic_pressure"\nrecord = true\n')
    result = runner.invoke(app, ["run", "-c", str(case)])
    assert result.exit_code == 1
    assert result.output == (
        f"error: {case}: path_functions.0: record is not a [[path_functions]] key: "
        "the value of dynamic_pressure is in the history as dynamic_pressure_pa\n"
    )


def test_cli_init_template(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """init writes the documented template, refuses to overwrite it, and the template runs."""
    monkeypatch.chdir(tmp_path)

    # write, then refuse
    result = runner.invoke(app, ["init"])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "trajectory.toml").read_text() == case_template()
    result = runner.invoke(app, ["init"])
    assert result.exit_code == 1
    assert result.output.startswith("error: ")
    result = runner.invoke(app, ["init", "--force"])
    assert result.exit_code == 0

    # -o, and the template runs as it is
    result = runner.invoke(app, ["init", "-o", "other/case.toml"])
    assert result.exit_code == 0
    result = runner.invoke(app, ["run", "-c", "other/case.toml"])
    assert result.exit_code == 0, result.output
    assert sorted(path.name for path in (tmp_path / "other").iterdir()) == [
        "case.dat",
        "case.json",
        "case.toml",
    ]


def test_template_has_every_key() -> None:
    """Every key of the schema appears in the template, set or commented out."""
    from flight_trajectory import case as schema

    # every field of every table model, by name
    text = case_template()
    models = [
        schema.VehicleConfig,
        schema.AeroConfig,
        schema.InitialConfig,
        schema.PlanetConfig,
        schema.AtmosphereConfig,
        schema.ControlConfig,
        schema.IntegratorConfig,
        schema.EventsConfig,
        schema.PathFunctionConfig,
        schema.OutputConfig,
    ]
    # sub-tables appear as headers
    subtables = {
        "aero": "[vehicle.aero]",
        "atmosphere": "[planet.atmosphere]",
        "events": "[integrator.events]",
    }
    missing = [header for header in subtables.values() if header not in text]
    for model in models:
        for key in model.model_fields:
            if key in subtables:
                continue
            if f"\n{key} = " not in text and f"\n# {key} = " not in text:
                missing.append(f"{model.__name__}.{key}")
    assert not missing

    # the template is valid as it is
    parse_case(text)


def test_cli_missing_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A missing config file is one error line and exit code 1."""
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(app, ["run"])
    assert result.exit_code == 1
    assert result.output == "error: config file trajectory.toml not found\n"


def test_cli_bad_input(tmp_path: Path) -> None:
    """A typo in the case file is one error line that names the key."""
    case = tmp_path / "bad.toml"
    case.write_text(CASE.replace("lift_to_drag", "lift_to_dreg"))
    result = runner.invoke(app, ["run", "-c", str(case), "-o", str(tmp_path / "x")])
    assert result.exit_code == 1
    assert result.output.startswith("error: ")
    assert "vehicle.aero.lift_to_dreg" in result.output
    assert result.output.count("\n") == 1


def test_cli_verbose(tmp_path: Path) -> None:
    """-v gives debug output of the package's loggers."""
    case = tmp_path / "glide.toml"
    case.write_text(CASE)
    result = runner.invoke(app, ["-v", "run", "-c", str(case), "-o", str(tmp_path / "run")])
    assert result.exit_code == 0, result.output
    assert "flight_trajectory.simulate: integration ended by ground_impact" in result.output
