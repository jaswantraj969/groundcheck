from typing import Any

import pytest

from groundcheck.runtime import gpu


class FakeResponse:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload

    def json(self) -> dict[str, Any]:
        return self.payload


def test_split_reads_size_and_vram(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {
        "models": [
            {"name": "other:1b", "size": 10, "size_vram": 0},
            {"name": "llama3.2:3b", "digest": "abc", "size": 2000, "size_vram": 1500,
             "context_length": 4096},
        ]
    }  # fmt: skip
    monkeypatch.setattr(gpu.httpx, "get", lambda *a, **k: FakeResponse(payload))
    split = gpu.ollama_split("http://x", "llama3.2:3b")
    assert split is not None
    assert split["vram_fraction"] == 0.75
    assert split["digest"] == "abc"


def test_split_none_when_not_loaded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gpu.httpx, "get", lambda *a, **k: FakeResponse({"models": []}))
    assert gpu.ollama_split("http://x", "llama3.2:3b") is None


def test_cpu_only_model_has_zero_fraction(monkeypatch: pytest.MonkeyPatch) -> None:
    payload = {"models": [{"name": "m", "size": 100, "size_vram": 0}]}
    monkeypatch.setattr(gpu.httpx, "get", lambda *a, **k: FakeResponse(payload))
    split = gpu.ollama_split("http://x", "m")
    assert split is not None and split["vram_fraction"] == 0.0
