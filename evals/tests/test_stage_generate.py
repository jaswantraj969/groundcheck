import math
from typing import Any, cast

import httpx
import pytest

from evals.runners import check_stage_settings, stage_generate
from evals.selective import Record, g0, g2, summarise_at
from groundcheck.runtime import ollama_control


class FakeGenerator:
    """Fails with a timeout `failures` times, then returns a fixed generation."""

    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.calls = 0
        self.cache = None
        self.timeout = 60.0

    def options(self) -> dict[str, Any]:
        return {"temperature": 0}

    def generate(self, question: str, passages: list[tuple[str, str]]) -> str:
        self.calls += 1
        if self.calls <= self.failures:
            raise httpx.ReadTimeout("timed out")
        return "ok"


@pytest.fixture
def no_ollama(monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    counts = {"restart": 0, "load": 0}
    monkeypatch.setattr(stage_generate, "unload", lambda base, model: None)

    def load(base: str, options: dict[str, Any], mode: str) -> dict[str, Any]:
        counts["load"] += 1
        return {"vram_fraction": 1.0}

    def restart(base: str) -> list[str]:
        counts["restart"] += 1
        return ["ollama.exe"]

    monkeypatch.setattr(stage_generate, "load_checked", load)
    monkeypatch.setattr(ollama_control, "restart", restart)
    return counts


def test_timeout_is_retried_after_a_restart(no_ollama: dict[str, int]) -> None:
    generator = FakeGenerator(failures=1)
    log: list[str] = []
    result, attempts, reason = stage_generate.generate_with_retries(
        cast(Any, generator),
        "http://x",
        "gpu",
        "q",
        [("c", "t")],
        log,
    )
    assert result == "ok" and attempts == 2 and reason is None
    assert no_ollama["restart"] == 1
    assert no_ollama["load"] == 2  # a fresh load before each attempt
    assert "ReadTimeout" in log[0]


def test_repeated_failure_becomes_a_counted_failure(no_ollama: dict[str, int]) -> None:
    generator = FakeGenerator(failures=99)
    log: list[str] = []
    result, attempts, reason = stage_generate.generate_with_retries(
        cast(Any, generator),
        "http://x",
        "gpu",
        "q",
        [("c", "t")],
        log,
    )
    assert result is None
    assert attempts == stage_generate.MAX_RETRIES + 1 == 3
    assert no_ollama["restart"] == stage_generate.MAX_RETRIES == 2
    assert reason is not None and "ReadTimeout" in reason
    assert len(log) == 3


def test_summary_counts_failures_and_truncation() -> None:
    ok = {
        "answerable": True, "cached": False, "schema_valid": True, "claims": [],
        "atomic_claims": [], "stats": {"wall_seconds": 1.0, "eval_count": 30},
        "done_reason": "stop", "generation_failed": False,
    }  # fmt: skip
    truncated = ok | {"done_reason": "length", "stats": {"wall_seconds": 6.0, "eval_count": 256}}
    failed = ok | {"generation_failed": True, "schema_valid": False, "stats": {}}
    summary = stage_generate.summarise([ok, truncated, failed])
    assert summary["generation_failed"] == 1
    assert summary["truncated_at_num_predict"] == 1
    assert summary["output_tokens_max"] == 256


def test_settings_check_flags_old_rows_and_accepts_current() -> None:
    old = {"stats": {"digest": "d", "prompt_version": "GEN-1", "options": {"temperature": 0}}}
    current = {
        "generation_config": {
            "version": check_stage_settings.CURRENT["version"],
            "model_digest": "d",
            "prompt_version": check_stage_settings.CURRENT["prompt_version"],
            "options": check_stage_settings.CURRENT["options"],
            "mode": "gpu",
            "isolation": "fresh-load-per-request",
        }
    }
    assert not check_stage_settings.matches_current(check_stage_settings.settings_of(old))
    assert check_stage_settings.matches_current(check_stage_settings.settings_of(current))
    groups = check_stage_settings.groups([old, old, current])
    assert [members for _, members in groups] == [[1, 2], [3]]
    assert check_stage_settings.ranges([1, 2, 3, 7, 9, 10]) == "1-3, 7, 9-10"


def test_generation_failure_abstains_in_every_system_and_is_counted() -> None:
    failed = Record("f", "T", True, ["Paris"], [], 2.0, {"V1": []}, generation_failed=True)
    fine = Record("a", "T", True, ["Paris"], ["It is Paris."], 2.0, {"V1": [0.9]})
    records = [failed, fine]
    for system in (g0(records), g2(records, "V1")):
        assert math.isinf(system.scores[0])
        out = summarise_at(system, records, 0.5 if system.name != "G0" else -math.inf)
        assert out["answered"] == 1 and out["generation_failures"] == 1


def test_full_set_rows_are_reused_only_for_the_same_verifier_and_version() -> None:
    from evals.runners.ragtruth_verify import reusable_row

    rows = {"r1": {"qid": "r1", "verifier": "V3-a", "verifier_version": "1", "claims": []}}
    assert reusable_row(rows, "r1", "V3-a", "1") is rows["r1"]
    assert reusable_row(rows, "r1", "V3-a", "2") is None
    assert reusable_row(rows, "r1", "V3-b", "1") is None
    assert reusable_row(rows, "r2", "V3-a", "1") is None


def _carry_case(text: str) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    config = {"version": "GENCFG-3", "prompt_version": "GEN-2", "model_digest": "d",
              "options": {"temperature": 0, "num_predict": 256}, "mode": "gpu",
              "isolation": "fresh-load-per-request"}  # fmt: skip
    old = config | {"version": "GENCFG-2", "prompt_version": "GEN-1"}
    row = {"qid": "q", "question": "Who built it?", "chunks": [{"chunk_id": "c", "text": text}]}
    source = {"qid": "q", "generation_config": old, "raw": "{}", "claims": [],
              "generation_failed": False}  # fmt: skip
    return source, row, config


def test_carry_over_only_byte_identical_requests() -> None:
    source, row, config = _carry_case("Built by Gustave Eiffel in 1889.")
    carried = stage_generate.carry_over(source, row, config)
    assert carried is not None and carried["generation_config"] == config
    assert carried["carried_over"]["from_prompt_version"] == "GEN-1"
    assert len(carried["carried_over"]["request_sha256"]) == 64

    source, row, config = _carry_case("Built by Eiffel & Co.")  # GEN-1 escaped the &
    assert stage_generate.carry_over(source, row, config) is None

    source, row, config = _carry_case("Plain text.")
    source["generation_config"] = source["generation_config"] | {"options": {"temperature": 1}}
    assert stage_generate.carry_over(source, row, config) is None  # other settings differ

    source, row, config = _carry_case("Plain text.")
    source["generation_failed"] = True
    assert stage_generate.carry_over(source, row, config) is None
    assert stage_generate.carry_over(None, row, config) is None
