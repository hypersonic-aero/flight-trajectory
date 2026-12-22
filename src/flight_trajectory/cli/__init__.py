"""
Command-line interface: ``flight-trajectory init``, ``run``, ``examples``, ``extract`` and ``plot``.

``app.py`` holds the Typer app and its global options, ``callbacks.py`` the
option callbacks, ``errors.py`` the error reporting, and ``cmd_<name>.py`` one
command each.
"""

from flight_trajectory.cli.app import app

__all__ = ["app"]
