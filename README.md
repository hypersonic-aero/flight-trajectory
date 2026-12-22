# flight-trajectory

3-DOF point-mass trajectories over a spherical, rotating Earth, for the
hypersonic-aero toolchain: equations of motion after Miele et al. (1989), WGS 84
constants, US76/CIRA86 atmospheres from atmosphere-models, constant or tabulated
aerodynamics, bank control, path functions, terminal events; one JSON result
file per run, flow-state condition folders at points of it, and figures.

[![Test](https://github.com/hypersonic-aero/flight-trajectory/actions/workflows/test.yml/badge.svg)](https://github.com/hypersonic-aero/flight-trajectory/actions/workflows/test.yml)
[![PyPI](https://img.shields.io/pypi/v/flight-trajectory)](https://pypi.org/project/flight-trajectory/)
[![Docs](https://img.shields.io/badge/docs-zensical-blue)](https://hypersonic-aero.github.io/flight-trajectory/)
[![License](https://img.shields.io/badge/license-GPL--3.0--or--later-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-%E2%89%A53.11-blue.svg)](https://www.python.org/downloads/)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)

## Install

Requires Python 3.11 or later.

```bash
pip install flight-trajectory            # run, extract, init, examples
pip install "flight-trajectory[plot]"    # the same, with matplotlib for flight-trajectory plot
```

Without the `[plot]` extra everything but `plot` works; `plot` then ends with
`error: plot needs matplotlib: pip install flight-trajectory[plot]`.

## Quick Start

### CLI

```bash
flight-trajectory init                      # writes trajectory.toml: every key, documented (a generic glider)
flight-trajectory run                       # reads trajectory.toml (or -c FILE), writes trajectory.json
flight-trajectory plot --at mach=10         # trajectory_hv.png, _profile, _history, _loads, _re1_mach, _groundtrack
flight-trajectory extract --at mach=10      # one flow-state condition folder per point
```

A run writes one result file, `<stem>.json`: the case (name, SHA-256, text),
provenance, summary, units and the time history; with `"dat"` in
`[output] formats` also `<stem>.dat`, a plot-ready Tecplot file. `plot` draws
the figures of one or more results. `extract` writes a flow-state condition
folder per point, named by its conditions (here
`mach_10pt00_re1_01pt34e6_t0_0240pt82_k/flow_config.toml`); `flow-state run`
started in that folder computes the flow there. The input is TOML; see the
input reference in the docs.

`flight-trajectory examples` lists the example cases (the analytic
verification cases); `flight-trajectory examples allen-eggers` copies one into
the current folder, ready for `flight-trajectory run`. The global options
`--version/-V` and `--verbose/-v` (debug output) go before the command.

### Python API

```python
from flight_trajectory.case import read_case, build_trajectory

trajectory, initial = build_trajectory(read_case("trajectory.toml"))
result = trajectory.run(initial)
print(result.termination, result.peaks)
```

## Development

```bash
pip install -e ".[dev]"   # includes the [plot] extra
pytest tests/ -q
ruff check src/ tests/
zensical build --strict
```

## Documentation

Project documentation is built with Zensical and published at:

https://hypersonic-aero.github.io/flight-trajectory/

What the tool has been verified and validated against, and its limits (point
mass, constant or tabulated aerodynamics, no thrust, no guidance), is on the
docs page *Verification and validation* (`docs/validation.md`).

## Versioning & Releasing

This project uses [Semantic Versioning](https://semver.org/) (`vMAJOR.MINOR.PATCH`).

To publish a new version to PyPI:

1. Commit and push to `main`
2. Tag and push:
	```bash
	git tag -a vMAJOR.MINOR.PATCH -m "Release vMAJOR.MINOR.PATCH"
	git push origin vMAJOR.MINOR.PATCH
	```

The GitHub Actions workflow will build and publish to PyPI via Trusted Publishing.

## License

GNU General Public License v3.0 or later. See [LICENSE](LICENSE) for the
complete license terms.