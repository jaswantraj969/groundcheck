"""Memory guard for every model step and every long run.

Two rules (from the project brief):
- any LLM or model step aborts cleanly when free system RAM is below 0.4 GiB;
- a long run refuses to start when free system RAM is below 2 GiB.

`MemoryGuard` samples on a background thread. Callers check `guard.check()` between items; it
raises `MemoryAbort`, which the caller turns into a clean stop (no partial result written).
Peak figures are reported for this process and for the Ollama runner, if one is running.
"""

from __future__ import annotations

import sys
import threading
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass

import psutil

GIB = 1024**3
STEP_ABORT_BELOW_GIB = 0.4
LONG_RUN_MIN_FREE_GIB = 2.0
RUNNER_NAMES = ("ollama", "llama-server")


# Documented exit code of every runner that stops because free RAM fell below a gate (the
# orchestrator reports it as "RAM ABORT"). Finished rows are kept; a rerun resumes.
ABORT_EXIT_CODE = 3
# Exit codes of every runner and of the orchestrator (docs/evaluation/exit-codes.md):
# 0 finished, 2 pre-flight failed, 3 RAM abort, 4 timeout, 5 unhandled error,
# 6 settings mismatch in a stage file, 7 a precondition check failed.
UNHANDLED_EXIT_CODE = 5
FAILED_CHECK_EXIT_CODE = 7


class MemoryAbort(RuntimeError):
    """Raised when free RAM falls below the abort threshold."""


def free_gib() -> float:
    return float(psutil.virtual_memory().available) / GIB


def require_free_for_long_run(minimum_gib: float = LONG_RUN_MIN_FREE_GIB) -> float:
    """Refuse to start a long run below `minimum_gib` of free RAM. Returns the free amount."""
    available = free_gib()
    if available < minimum_gib:
        raise MemoryAbort(
            f"refusing to start: {available:.3f} GiB free, at least {minimum_gib:.3f} GiB needed"
        )
    return available


def check_step(minimum_gib: float = STEP_ABORT_BELOW_GIB) -> None:
    """One-off check before a model step."""
    available = free_gib()
    if available < minimum_gib:
        raise MemoryAbort(f"free RAM {available:.3f} GiB is below {minimum_gib:.3f} GiB")


@dataclass
class MemoryReport:
    peak_process_rss_gib: float
    peak_runner_rss_gib: float
    lowest_free_gib: float
    total_gib: float
    abort_below_gib: float

    def as_dict(self) -> dict[str, float]:
        return {
            "peak_process_rss_gib": round(self.peak_process_rss_gib, 3),
            "peak_runner_rss_gib": round(self.peak_runner_rss_gib, 3),
            "lowest_free_gib": round(self.lowest_free_gib, 3),
            "total_gib": round(self.total_gib, 3),
            "abort_below_gib": round(self.abort_below_gib, 3),
        }


class MemoryGuard(threading.Thread):
    """Background sampler. Use as a context manager around a run."""

    def __init__(
        self,
        interval: float = 0.5,
        abort_below_gib: float = STEP_ABORT_BELOW_GIB,
        runner_interval: float = 5.0,
    ) -> None:
        super().__init__(daemon=True)
        self.interval = interval
        self.runner_interval = runner_interval
        self.abort_below = abort_below_gib * GIB
        self._stop_event = threading.Event()
        self._lock = threading.Lock()
        self.peak_process = 0
        self.peak_runner = 0
        self.lowest_available = int(psutil.virtual_memory().available)
        self.abort_reason: str | None = None
        self.sample()

    def sample_free(self) -> None:
        """Cheap (well under a millisecond): free RAM and this process. Decides the abort."""
        rss = int(psutil.Process().memory_info().rss)
        available = int(psutil.virtual_memory().available)
        with self._lock:
            self.peak_process = max(self.peak_process, rss)
            self.lowest_available = min(self.lowest_available, available)
            if available < self.abort_below and self.abort_reason is None:
                self.abort_reason = (
                    f"free RAM {available / GIB:.3f} GiB fell below "
                    f"{self.abort_below / GIB:.3f} GiB"
                )

    def sample_runner(self) -> None:
        """Expensive (about 0.5 s with 270 processes): scans every process for the model
        runner. Reporting only; run on the background thread at most every runner_interval."""
        runner = 0
        for process in psutil.process_iter(["name", "memory_info"]):
            name = (process.info.get("name") or "").lower()
            info = process.info.get("memory_info")
            if info is not None and any(n in name for n in RUNNER_NAMES):
                runner = max(runner, int(info.rss))
        with self._lock:
            self.peak_runner = max(self.peak_runner, runner)

    def sample(self) -> None:
        self.sample_free()
        self.sample_runner()

    def run(self) -> None:
        last_runner = time.monotonic()
        while not self._stop_event.wait(self.interval):
            self.sample_free()
            if time.monotonic() - last_runner >= self.runner_interval:
                self.sample_runner()
                last_runner = time.monotonic()

    def check(self) -> None:
        """Raise MemoryAbort if the abort threshold was crossed since the run started.

        Reads free RAM only, so it can run once per item: the earlier version scanned every
        process here and cost about 0.5 s per item (docs/progress/logs/verifier-throughput.txt).
        """
        self.sample_free()
        if self.abort_reason is not None:
            raise MemoryAbort(self.abort_reason)

    def report(self) -> MemoryReport:
        self.sample()
        with self._lock:
            return MemoryReport(
                peak_process_rss_gib=self.peak_process / GIB,
                peak_runner_rss_gib=self.peak_runner / GIB,
                lowest_free_gib=self.lowest_available / GIB,
                total_gib=float(psutil.virtual_memory().total) / GIB,
                abort_below_gib=self.abort_below / GIB,
            )

    def __enter__(self) -> MemoryGuard:
        self.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop_event.set()


def run_guarded(main: Callable[[], int]) -> int:
    """Run a command-line main so every way of stopping has a documented code and one clear line:
    MemoryAbort -> 3, SystemExit with a message -> 7, any other exception -> 5 (with traceback)."""
    try:
        return main()
    except MemoryAbort as exc:
        print(f"RAM ABORT (exit {ABORT_EXIT_CODE}): {exc}", file=sys.stderr, flush=True)
        return ABORT_EXIT_CODE
    except SystemExit as exc:
        if exc.code is None or isinstance(exc.code, int):
            raise
        print(
            f"STOPPED (FAILED CHECK, exit {FAILED_CHECK_EXIT_CODE}): {exc.code}",
            file=sys.stderr,
            flush=True,
        )
        return FAILED_CHECK_EXIT_CODE
    except Exception as exc:
        traceback.print_exc()
        print(
            f"STOPPED (UNHANDLED ERROR, exit {UNHANDLED_EXIT_CODE}): {type(exc).__name__}: {exc}",
            file=sys.stderr,
            flush=True,
        )
        return UNHANDLED_EXIT_CODE
