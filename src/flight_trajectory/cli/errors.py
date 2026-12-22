"""
Error reporting shared by the commands.

Expected failures (a missing or invalid config file, a point that is not
reached, a failed integration) end a command with one line ``error: ...`` on
stderr and exit code 1, not with a traceback.
"""

# --------------------------------------------------
# load necessary modules
# --------------------------------------------------
from __future__ import annotations

import logging
from pathlib import Path
from typing import NoReturn

import typer
from pydantic import ValidationError

# errors that a command reports as one line; anything else is a bug and keeps its traceback.
# These types are broad (a bug can raise a ValueError too): with --verbose, fail_on
# re-raises them with their traceback.
EXPECTED_ERRORS = (ValueError, RuntimeError, OSError)

# the package logger: every module logs to a child of it (logging.getLogger(__name__));
# --verbose sets its level to debug
PACKAGE_LOGGER = "flight_trajectory"


# --------------------------------------------------
# public API
# --------------------------------------------------
def fail(message: str) -> NoReturn:
    """
    Print ``error: <message>`` to stderr and exit with code 1.

    Args:
        message: What went wrong; line breaks are joined into one line.

    Raises:
        typer.Exit: Always, with code 1.
    """
    one_line = "; ".join(part.strip() for part in message.splitlines() if part.strip())
    typer.echo(f"error: {one_line}", err=True)
    raise typer.Exit(1)


def fail_on(error: Exception, config: Path | None = None) -> NoReturn:
    """
    Report an expected error as one line and exit with code 1; with --verbose, re-raise it.

    Args:
        error: The exception caught by the command.
        config: The config file it came from, named in the message.

    Raises:
        Exception: The error itself, with its traceback, when --verbose is on.
        typer.Exit: Otherwise, with code 1.
    """

    # verbose: the full traceback helps to tell a bug from a bad input
    if logging.getLogger(PACKAGE_LOGGER).isEnabledFor(logging.DEBUG):
        raise error

    fail(describe_error(error, config))


def describe_error(error: Exception, config: Path | None = None) -> str:
    """
    One-line description of an expected error.

    A pydantic validation error lists each problem as ``key.path: message``,
    so a misspelled or out-of-range key is named; other errors give their
    message.

    Args:
        error: The exception.
        config: The config file it came from, prefixed to the description.

    Returns:
        The description.
    """

    # validation errors: one "location: message" per problem
    if isinstance(error, ValidationError):
        problems = []
        for item in error.errors():
            location = ".".join(str(part) for part in item["loc"])
            message = item["msg"].removeprefix("Value error, ")
            if location:
                problems.append(f"{location}: {message}")
            else:
                problems.append(message)
        description = "; ".join(problems)
    else:
        description = str(error)

    # name the config file
    if config is not None:
        description = f"{config}: {description}"

    return description
