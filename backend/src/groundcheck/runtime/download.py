"""Resumable HTTP download with sha256 verification."""

from __future__ import annotations

import hashlib
from pathlib import Path

import httpx


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(url: str, target: Path, attempts: int = 20) -> None:
    """Download to `target`: a `.part` file grows with Range requests, then is renamed."""
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(target.name + ".part")
    for attempt in range(1, attempts + 1):
        have = part.stat().st_size if part.exists() else 0
        headers = {"Range": f"bytes={have}-"} if have else {}
        try:
            with (
                httpx.Client(follow_redirects=True, timeout=120) as client,
                client.stream("GET", url, headers=headers) as response,
            ):
                if response.status_code == 416:  # nothing left to fetch
                    break
                if have and response.status_code == 200:  # server ignored Range: restart
                    part.unlink(missing_ok=True)
                response.raise_for_status()
                with part.open("ab") as handle:
                    for chunk in response.iter_bytes(1 << 16):
                        handle.write(chunk)
            break
        except httpx.HTTPError as exc:
            print(f"attempt {attempt} failed after {have} bytes: {exc!r}", flush=True)
            if attempt == attempts:
                raise
    part.replace(target)


def fetch_verified(url: str, target: Path, sha256: str | None) -> str:
    """Fetch if missing, then check sha256 (when given). Returns the actual sha256."""
    if not target.exists():
        fetch(url, target)
    actual = sha256_of(target)
    if sha256 is not None and actual != sha256:
        raise RuntimeError(f"{target}: sha256 {actual} does not match pinned {sha256}")
    return actual
