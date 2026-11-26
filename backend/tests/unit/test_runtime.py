import json
from pathlib import Path

import pytest

from groundcheck.runtime import memory
from groundcheck.runtime.atomic import (
    IntegrityError,
    is_done,
    mark_done,
    marker_path,
    write_text_atomic,
)
from groundcheck.runtime.cache import OutputCache, cache_key, input_hash
from groundcheck.runtime.power import PowerTracker, power_state


def test_atomic_write_and_done_marker(tmp_path: Path) -> None:
    out = tmp_path / "sub" / "result.json"
    assert not is_done(out)
    write_text_atomic(out, '{"a": 1}\n')
    assert not is_done(out)  # written but not marked: not finished
    digest = mark_done(out)
    assert is_done(out)
    assert json.loads(marker_path(out).read_text())["sha256"] == digest
    assert not list(out.parent.glob("*.tmp"))


def test_done_marker_detects_tampering(tmp_path: Path) -> None:
    out = tmp_path / "result.json"
    write_text_atomic(out, "original")
    mark_done(out)
    out.write_text("changed")
    with pytest.raises(IntegrityError):
        is_done(out)


def test_done_marker_without_output_is_an_error(tmp_path: Path) -> None:
    out = tmp_path / "result.json"
    write_text_atomic(out, "x")
    mark_done(out)
    out.unlink()
    with pytest.raises(IntegrityError):
        is_done(out)


def test_cache_key_depends_on_every_part() -> None:
    base = cache_key("m", "d", "p1", "h")
    assert base != cache_key("m2", "d", "p1", "h")
    assert base != cache_key("m", "d2", "p1", "h")
    assert base != cache_key("m", "d", "p2", "h")
    assert base != cache_key("m", "d", "p1", "h2")
    assert input_hash({"b": 1, "a": 2}) == input_hash({"a": 2, "b": 1})


def test_cache_round_trip(tmp_path: Path) -> None:
    cache = OutputCache(tmp_path)
    key = cache_key("m", "d", "p", input_hash("q"))
    assert cache.get(key) is None
    cache.put(key, {"text": "ä"})
    assert key in cache
    assert cache.get(key) == {"text": "ä"}


def test_long_run_refuses_below_minimum(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(memory, "free_gib", lambda: 1.5)
    with pytest.raises(memory.MemoryAbort):
        memory.require_free_for_long_run()
    monkeypatch.setattr(memory, "free_gib", lambda: 2.5)
    assert memory.require_free_for_long_run() == 2.5


def test_step_check_aborts_below_threshold(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(memory, "free_gib", lambda: 0.39)
    with pytest.raises(memory.MemoryAbort):
        memory.check_step()
    monkeypatch.setattr(memory, "free_gib", lambda: 0.41)
    memory.check_step()


def test_guard_aborts_when_threshold_crossed() -> None:
    # A threshold above total RAM guarantees the abort path runs.
    guard = memory.MemoryGuard(abort_below_gib=10_000)
    with pytest.raises(memory.MemoryAbort):
        guard.check()
    report = guard.report().as_dict()
    assert report["peak_process_rss_gib"] > 0


def test_guard_passes_with_zero_threshold() -> None:
    with memory.MemoryGuard(abort_below_gib=0.0) as guard:
        guard.check()
    assert guard.report().lowest_free_gib > 0


def test_power_tracker_labels() -> None:
    tracker = PowerTracker()
    assert tracker.label() == "unknown"
    tracker.samples = ["ac", "ac"]
    assert tracker.as_dict()["latency_quotable"] is True
    tracker.samples = ["ac", "battery"]
    assert tracker.label() == "mixed"
    assert power_state() in {"ac", "battery", "unknown"}


def test_run_guarded_turns_memory_abort_into_the_documented_code() -> None:
    def failing() -> int:
        raise memory.MemoryAbort("free RAM 0.3 GiB is below 0.4 GiB")

    assert memory.run_guarded(failing) == memory.ABORT_EXIT_CODE == 3
    assert memory.run_guarded(lambda: 0) == 0


def test_run_guarded_documents_every_stop() -> None:
    def crash() -> int:
        raise KeyError("boom")

    def failed_check() -> int:
        raise SystemExit("retrieval stage has 3 rows; 20 needed")

    def plain_exit() -> int:
        raise SystemExit(6)

    assert memory.run_guarded(crash) == memory.UNHANDLED_EXIT_CODE == 5
    assert memory.run_guarded(failed_check) == memory.FAILED_CHECK_EXIT_CODE == 7
    with pytest.raises(SystemExit) as info:
        memory.run_guarded(plain_exit)
    assert info.value.code == 6


def test_guard_check_is_cheap_and_still_aborts(monkeypatch: pytest.MonkeyPatch) -> None:
    import time as _time

    guard = memory.MemoryGuard(abort_below_gib=0.0)
    scans = {"n": 0}
    original = guard.sample_runner

    def counted() -> None:
        scans["n"] += 1
        original()

    monkeypatch.setattr(guard, "sample_runner", counted)
    start = _time.perf_counter()
    for _ in range(20):
        guard.check()
    assert scans["n"] == 0  # no process scan per item
    assert (_time.perf_counter() - start) / 20 < 0.05
    guard.abort_below = 10_000 * memory.GIB
    with pytest.raises(memory.MemoryAbort):
        guard.check()
