# Installation

## User install

```bash
pip install flight-trajectory
```

The package requires Python 3.11 or later and installs `flowstate>=0.9.0`,
`atmosphere-models>=0.1.1`, `gas-models>=0.1.0`, `numpy`, `scipy`, `pydantic`
and `typer`.

Figures (`flight-trajectory plot`) need matplotlib, an optional dependency:

```bash
pip install "flight-trajectory[plot]"
```

Without it, every command but `plot` works, and `plot` ends with
`error: plot needs matplotlib: pip install flight-trajectory[plot]`.

## Development install

```bash
git clone https://github.com/hypersonic-aero/flight-trajectory.git
cd flight-trajectory
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev,docs]"
pytest -q
ruff check src tests
zensical build --strict
```
