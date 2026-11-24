"""Atomic writes and done-markers.

A reader, or a resumed run, sees either the old file or the complete new one: text goes to a
temporary file in the same directory, is fsynced, then renamed over the target with os.replace.

A done-marker `<name>.done` holds the sha256 of the finished output. A resumed run treats an
output as finished only when the marker exists and the hash matches; a mismatch is an error,
never a silent skip or a silent redo.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import tempfile
from pathlib import Path


class IntegrityError(RuntimeError):
    """An output does not match its done-marker."""


def write_bytes_atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(
        dir=path.parent, prefix=f".{path.name}.", suffix=".tmp"
    )
    try:
        with os.fdopen(descriptor, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(temporary)
        raise


def write_text_atomic(path: Path, text: str) -> None:
    write_bytes_atomic(path, text.encode("utf-8"))


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def marker_path(output: Path) -> Path:
    return output.with_name(output.name + ".done")


def mark_done(output: Path) -> str:
    """Write the done-marker for a finished output. Returns the output's sha256."""
    digest = sha256_file(output)
    write_text_atomic(marker_path(output), json.dumps({"sha256": digest}) + "\n")
    return digest


def is_done(output: Path) -> bool:
    """True when the output is finished and intact; False when not started or partial.

    Raises IntegrityError when a marker exists but the output is missing or altered.
    """
    marker = marker_path(output)
    if not marker.exists():
        return False
    expected = json.loads(marker.read_text(encoding="utf-8"))["sha256"]
    if not output.exists():
        raise IntegrityError(f"{output} has a done-marker but no file")
    actual = sha256_file(output)
    if actual != expected:
        raise IntegrityError(f"{output} sha256 {actual} does not match marker {expected}")
    return True
