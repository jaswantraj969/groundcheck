"""Content-addressed cache for model outputs.

Key = sha256 over (model, model digest, prompt version, input hash). One JSON file per entry,
written atomically, so an interrupted run leaves either a complete entry or none. A cached entry
is reused as-is; it is never recomputed, and a missing entry is never silently skipped.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from groundcheck.runtime.atomic import write_text_atomic


def input_hash(payload: Any) -> str:
    """Stable hash of any JSON-serialisable input."""
    text = json.dumps(payload, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def cache_key(model: str, model_digest: str, prompt_version: str, input_sha: str) -> str:
    raw = "\x1f".join((model, model_digest, prompt_version, input_sha))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class OutputCache:
    def __init__(self, root: Path) -> None:
        self.root = root

    def _path(self, key: str) -> Path:
        return self.root / key[:2] / f"{key}.json"

    def get(self, key: str) -> dict[str, Any] | None:
        path = self._path(key)
        if not path.exists():
            return None
        entry: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
        return entry

    def put(self, key: str, entry: dict[str, Any]) -> None:
        write_text_atomic(self._path(key), json.dumps(entry, ensure_ascii=False, sort_keys=True))

    def __contains__(self, key: str) -> bool:
        return self._path(key).exists()
