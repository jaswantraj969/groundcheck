"""Download pinned dataset files with resume and sha256 verification.

The manifest (evals/data/manifest.json) lists each file's URL (with a pinned commit where the
host supports it) and its sha256. A file whose sha256 is still null is downloaded once with
`--record`, and its hash is written to the manifest; every later download must match.

Usage:
  python -m evals.data.download [--record] [name ...]
Files go to data/raw/<name>/<filename> (gitignored, R8).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

import httpx

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = Path(__file__).with_name("manifest.json")
RAW = ROOT / "data" / "raw"


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def fetch(url: str, target: Path, attempts: int = 20) -> None:
    """Resumable download to `target`: a `.part` file grows with Range requests, then is renamed."""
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
                if response.status_code == 416:  # already complete
                    break
                if have and response.status_code == 200:  # server ignored Range: restart
                    have = 0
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


def ensure(name: str, entry: dict[str, Any], record: bool) -> Path:
    target: Path = RAW / name / str(entry["filename"])
    if not target.exists():
        print(f"downloading {name}: {entry['url']}", flush=True)
        fetch(entry["url"], target)
    actual = sha256_of(target)
    expected = entry.get("sha256")
    if expected is None:
        if not record:
            raise SystemExit(f"{name}: no sha256 in manifest; rerun with --record once")
        entry["sha256"] = actual
        print(f"{name}: recorded sha256 {actual}")
    elif actual != expected:
        raise SystemExit(f"{name}: sha256 {actual} does not match manifest {expected}")
    else:
        print(f"{name}: sha256 ok {actual}")
    entry["bytes"] = target.stat().st_size
    return target


def load_manifest() -> dict[str, dict[str, Any]]:
    data: dict[str, dict[str, Any]] = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return data


def path_of(name: str) -> Path:
    """Local path of a verified file; raises if it is missing or altered."""
    entry = load_manifest()[name]
    target: Path = RAW / name / str(entry["filename"])
    if not target.exists():
        raise FileNotFoundError(f"{target} missing; run python -m evals.data.download {name}")
    if sha256_of(target) != entry["sha256"]:
        raise SystemExit(f"{target} does not match the manifest sha256")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("names", nargs="*")
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args(argv)
    manifest = load_manifest()
    for name in args.names or list(manifest):
        ensure(name, manifest[name], args.record)
    if args.record:
        MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8", newline="\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
