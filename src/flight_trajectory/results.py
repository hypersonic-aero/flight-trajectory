"""
The result file ``<stem>.json``: what a run writes, and how it is read back.

One JSON file holds everything a run produces (``<stem>`` is the case file's
name without ``.toml``):

- ``schema_version`` (``SCHEMA_VERSION``), ``generator`` (name, version) and
  ``generated`` (UTC, ISO 8601)
- ``case``: the case file's name, its SHA-256 and its full text, so the result
  is self-contained: ``extract`` and ``plot`` need no copy of the case
- ``provenance``: versions, input hash, model choices with citation keys,
  integrator settings, termination and run time, with ``provenance_hash``
- ``summary``: termination, events, peaks, step counts
- ``units``: column name -> unit
- ``history``: column name -> list of values, in SI (angles in degrees)

JSON has no NaN: NaN (Mach number and L/D in vacuum, the position on the
globe and the heading of the flat model) is written as ``null`` and read back
as NaN (as is an infinite value, which JSON does not have either).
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
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from flight_trajectory import __version__
from flight_trajectory.case import CaseConfig, parse_case

# package logger (debug output; the CLI's --verbose switches it on)
logger = logging.getLogger(__name__)

# version of the layout below; a reader refuses other versions. A change of the
# keys or of their meaning needs a new version (adding a history column does not).
SCHEMA_VERSION = 1

# top-level keys, in the order they are written
TOP_LEVEL_KEYS = (
    "schema_version",
    "generator",
    "generated",
    "case",
    "provenance",
    "summary",
    "units",
    "history",
)

# default name of a result file: what `run` writes for trajectory.toml
DEFAULT_RESULT = "trajectory.json"


# --------------------------------------------------
# the result file in memory
# --------------------------------------------------
@dataclass(slots=True)
class ResultFile:
    """
    A result file read back (``read_result``).

    Attributes:
        path: The file.
        schema_version: Layout version.
        generator: {"name", "version"} of the program that wrote it.
        generated: When it was written (UTC, ISO 8601).
        case_file: Name of the case file that was run.
        case_sha256: SHA-256 of the case file's bytes.
        case_text: Full text of the case file.
        provenance: The provenance record (with "provenance_hash").
        summary: Termination, events, peaks, step counts.
        units: Column name -> unit.
        history: Column name -> values (null read back as NaN).
    """

    path: Path
    schema_version: int
    generator: dict
    generated: str
    case_file: str
    case_sha256: str
    case_text: str
    provenance: dict
    summary: dict
    units: dict[str, str]
    history: dict[str, np.ndarray]

    @property
    def stem(self) -> str:
        """File name without .json (the first part of the plot file names)."""
        return self.path.stem

    def case(self) -> CaseConfig:
        """
        The embedded case, validated (as ``read_case`` would read the file).

        Returns:
            The case.

        Raises:
            ValueError: The text is not a valid case (it was valid when it ran).
        """
        case = parse_case(self.case_text)
        return case

    def label(self) -> str:
        """
        Label of the run in plots: [meta] name of the case, else the file's stem.

        Returns:
            The label.
        """
        meta = self.case().meta or {}
        label = str(meta.get("name", self.stem))
        return label

    def verify_case(self) -> None:
        """
        Check the embedded case text against its SHA-256.

        Raises:
            ValueError: The text was changed after the run.
        """
        digest = hashlib.sha256(self.case_text.encode("utf-8")).hexdigest()
        if digest != self.case_sha256:
            raise ValueError(f"{self.path}: the embedded case text does not match its SHA-256")


# --------------------------------------------------
# write
# --------------------------------------------------
def result_document(
    case_path: Path,
    provenance: dict,
    summary: dict,
    columns: dict[str, np.ndarray],
    units: dict[str, str],
) -> dict:
    """
    The result file as a JSON-ready dict, keys in ``TOP_LEVEL_KEYS`` order.

    Args:
        case_path: The case file (its name, hash and text are embedded).
        provenance: The provenance record (``output.provenance``).
        summary: ``Result.summary()``.
        columns: The time history, column name -> values.
        units: Column name -> unit, the same columns.

    Returns:
        The document; numpy values are Python values, NaN is None.

    Raises:
        OSError: The case file cannot be read.
        ValueError: A history column has no unit.
    """

    # check: every column has a unit
    missing = [name for name in columns if name not in units]
    if missing:
        raise ValueError(f"history columns without a unit: {missing}")

    # the case: name, hash of the bytes and the text (decoding keeps the bytes exactly)
    case_bytes = Path(case_path).read_bytes()
    case_entry = {
        "file": Path(case_path).name,
        "sha256": hashlib.sha256(case_bytes).hexdigest(),
        "text": case_bytes.decode("utf-8"),
    }

    # history: plain lists of floats, NaN as None
    history = {name: _json_column(values) for name, values in columns.items()}

    # assemble in the documented order
    document = {
        "schema_version": SCHEMA_VERSION,
        "generator": {"name": "flight-trajectory", "version": __version__},
        "generated": datetime.datetime.now(datetime.UTC).isoformat(timespec="seconds"),
        "case": case_entry,
        "provenance": provenance,
        "summary": summary,
        "units": {name: units[name] for name in columns},
        "history": history,
    }
    return document


def write_result(document: dict, path: Path) -> None:
    """
    Write a result document as JSON: indented, one history column per line.

    Each column on one line keeps the file short and its head readable; the
    values are written with ``repr`` precision, so they read back bit for bit.

    Args:
        document: From ``result_document``.
        path: File to write.
    """

    # everything but the history, indented as usual
    head = {key: value for key, value in document.items() if key != "history"}
    text = json.dumps(head, indent=2, allow_nan=False)

    # the history: one line per column, appended before the closing brace
    lines = []
    for name, values in document["history"].items():
        line = f"    {json.dumps(name)}: {json.dumps(values, allow_nan=False)}"
        lines.append(line)
    history_block = '  "history": {\n' + ",\n".join(lines) + "\n  }"

    # splice: drop the head's closing brace, add the history block, close again
    head_open = text.rstrip().removesuffix("}").rstrip()
    text = head_open + ",\n" + history_block + "\n}\n"

    # write
    path.write_text(text)

    # debug output for devs
    logger.debug("wrote result file %s", path)


def _json_column(values: np.ndarray) -> list[float | None]:
    """A history column as a list of Python floats, NaN and infinity as None."""
    column = []
    for value in np.asarray(values, dtype=float).tolist():
        if math.isfinite(value):
            column.append(value)
        else:
            column.append(None)
    return column


# --------------------------------------------------
# read
# --------------------------------------------------
def read_result(path: str | Path) -> ResultFile:
    """
    Read a result file.

    Args:
        path: The ``<stem>.json`` written by ``run``.

    Returns:
        The result, with the history as float arrays (null as NaN).

    Raises:
        OSError: The file cannot be read.
        ValueError: It is not JSON, not a flight-trajectory result file, or of
            another schema version.
    """

    # read (json.JSONDecodeError is a ValueError)
    path = Path(path)
    document = json.loads(path.read_text())

    # check: the keys and the version
    if not isinstance(document, dict):
        raise ValueError(f"{path} is not a flight-trajectory result file")
    missing = [key for key in TOP_LEVEL_KEYS if key not in document]
    if missing:
        raise ValueError(
            f"{path} is not a flight-trajectory result file (missing {', '.join(missing)})"
        )
    if document["schema_version"] != SCHEMA_VERSION:
        raise ValueError(
            f"{path} has schema version {document['schema_version']}; "
            f"this flight-trajectory reads version {SCHEMA_VERSION}"
        )

    # history: None -> NaN through the float conversion
    history = {}
    for name, values in document["history"].items():
        history[name] = np.array(values, dtype=float)

    # the case entry
    case_entry: dict[str, Any] = document["case"]
    result_file = ResultFile(
        path=path,
        schema_version=document["schema_version"],
        generator=document["generator"],
        generated=document["generated"],
        case_file=case_entry["file"],
        case_sha256=case_entry["sha256"],
        case_text=case_entry["text"],
        provenance=document["provenance"],
        summary=document["summary"],
        units=document["units"],
        history=history,
    )

    # debug output for devs
    logger.debug("read result file %s: %d history columns", path, len(history))

    return result_file
