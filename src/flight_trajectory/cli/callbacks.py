"""
Callbacks of the global options ``--version/-V`` and ``--verbose/-v``.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

import logging
import sys

import typer

from flight_trajectory import __version__
from flight_trajectory.cli.errors import PACKAGE_LOGGER

# name of the handler --verbose adds, so a second call reuses it
_HANDLER_NAME = "flight_trajectory.cli"


# --------------------------------------------------
# callbacks
# --------------------------------------------------
def version_callback(value: bool) -> None:
    """
    Print the version and exit (``--version/-V``).

    Args:
        value: True if the option was given.

    Raises:
        typer.Exit: After printing the version.
    """
    if value:
        typer.echo(f"flight-trajectory {__version__}")
        raise typer.Exit()


def verbose_callback(value: bool) -> None:
    """
    Debug output of flight-trajectory on stderr (``--verbose/-v``).

    Sets debug level on the package logger only: not on the root logger
    (third-party libraries would bury the messages) and not on other packages.

    Args:
        value: True if the option was given.
    """
    if value:
        logger = logging.getLogger(PACKAGE_LOGGER)
        logger.setLevel(logging.DEBUG)

        # one handler on the current stderr (tests replace sys.stderr between calls)
        handler = None
        for existing in logger.handlers:
            if existing.name == _HANDLER_NAME:
                handler = existing
                break
        if handler is None:
            handler = logging.StreamHandler(sys.stderr)
            handler.set_name(_HANDLER_NAME)
            handler.setFormatter(logging.Formatter("%(name)s: %(message)s"))
            logger.addHandler(handler)
        else:
            handler.setStream(sys.stderr)
