"""Resumable stage files for the end-to-end evaluation.

Each stage writes one JSON object per question to <stage dir>/<split>/<stage>.jsonl, in the
split's frozen question order. A row is appended and flushed only when complete; a partial last
line (a crash mid-write) is detected and dropped on resume. Resuming checks that the existing
rows are exactly the first rows of the expected order, then continues; it never recomputes a
finished row and never skips one. `seal` writes a done-marker with the file's sha256 once the
file holds the first `n` questions.

Splits allowed before G1: calibration only. The test split is opened only by the final test
script, which sets GROUNDCHECK_FINAL_TEST_READ=1 (P8).
"""

from __future__ import annotations

import json
import os
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from groundcheck.runtime.atomic import is_done, mark_done, marker_path, write_text_atomic

ROOT = Path(__file__).resolve().parents[1]
STAGES = ROOT / "evals" / "cache" / "stages"


class StageError(RuntimeError):
    pass


CALIBRATION_SPLITS = ("calibration", "ragtruth-cal")
TEST_SPLITS = ("test", "ragtruth-test")


def check_split(split: str) -> None:
    if split in CALIBRATION_SPLITS:
        return
    if split in TEST_SPLITS and os.environ.get("GROUNDCHECK_FINAL_TEST_READ") == "1":
        return
    raise StageError(f"split {split!r} is not readable here (test is read only at G1)")


def stage_path(split: str, stage: str, root: Path = STAGES) -> Path:
    return root / split / f"{stage}.jsonl"


def read_rows(path: Path) -> list[dict[str, Any]]:
    """Complete rows only. A truncated final line (no newline) is dropped."""
    if not path.exists():
        return []
    raw = path.read_bytes()
    lines = raw.split(b"\n")
    complete = lines[:-1]  # the last element is b"" for a clean file, or a partial line
    if lines[-1]:
        write_text_atomic(path, b"\n".join(complete).decode("utf-8") + ("\n" if complete else ""))
    return [json.loads(line) for line in complete if line.strip()]


class StageWriter:
    def __init__(self, path: Path, order: Sequence[str]) -> None:
        self.path = path
        self.order = list(order)
        self.rows = read_rows(path)
        done = [row["qid"] for row in self.rows]
        if done != self.order[: len(done)]:
            raise StageError(f"{path}: existing rows are not a prefix of the expected order")
        path.parent.mkdir(parents=True, exist_ok=True)

    @property
    def remaining(self) -> list[str]:
        return self.order[len(self.rows) :]

    def append(self, row: dict[str, Any]) -> None:
        # A file sealed at a smaller n is being extended: its done-marker no longer describes it.
        marker_path(self.path).unlink(missing_ok=True)
        expected = self.order[len(self.rows)]
        if row["qid"] != expected:
            raise StageError(f"out of order: got {row['qid']}, expected {expected}")
        with self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        self.rows.append(row)


def seal(path: Path, n: int) -> str:
    rows = read_rows(path)
    if len(rows) < n:
        raise StageError(f"{path}: {len(rows)} rows, {n} needed")
    if len(rows) > n:
        raise StageError(f"{path}: {len(rows)} rows, more than the {n} being sealed")
    return mark_done(path)


def sealed_rows(path: Path, n: int) -> list[dict[str, Any]]:
    """Rows of a sealed stage file, checked against its done-marker."""
    if not is_done(path):
        raise StageError(f"{path} is not sealed")
    rows = read_rows(path)
    if len(rows) != n:
        raise StageError(f"{path}: sealed with {len(rows)} rows, {n} expected")
    return rows
