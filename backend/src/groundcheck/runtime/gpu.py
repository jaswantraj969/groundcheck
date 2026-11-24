"""GPU state: Ollama's GPU/CPU split for a loaded model, and VRAM use from nvidia-smi."""

from __future__ import annotations

import shutil
import subprocess
from typing import Any

import httpx
import psutil


def ollama_split(base_url: str, model: str) -> dict[str, Any] | None:
    """From /api/ps: total size, size in VRAM and the VRAM fraction; None if not loaded."""
    data = httpx.get(f"{base_url.rstrip('/')}/api/ps", timeout=30).json()
    for entry in data.get("models", []):
        if entry.get("name") == model or entry.get("model") == model:
            size = int(entry.get("size") or 0)
            vram = int(entry.get("size_vram") or 0)
            return {
                "model": model,
                "digest": entry.get("digest"),
                "size_bytes": size,
                "size_vram_bytes": vram,
                "vram_fraction": round(vram / size, 4) if size else 0.0,
                "context_length": entry.get("context_length"),
            }
    return None


def preload(base_url: str, model: str, options: dict[str, Any], keep_alive: str = "30m") -> None:
    """Load the model with the given options (an empty prompt only loads it)."""
    httpx.post(
        f"{base_url.rstrip('/')}/api/generate",
        json={"model": model, "prompt": "", "options": options, "keep_alive": keep_alive},
        timeout=600,
    ).raise_for_status()


def unload(base_url: str, model: str) -> None:
    httpx.post(
        f"{base_url.rstrip('/')}/api/generate",
        json={"model": model, "prompt": "", "keep_alive": 0},
        timeout=120,
    ).raise_for_status()


def vram_used_mib() -> int | None:
    """Used VRAM on GPU 0 in MiB, or None without nvidia-smi."""
    exe = shutil.which("nvidia-smi")
    if exe is None:
        return None
    try:
        out = subprocess.run(  # noqa: S603 - fixed arguments
            [exe, "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        ).stdout
        return int(out.strip().splitlines()[0])
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None


def runner_rss_gib() -> float:
    """Resident memory of Ollama's model runner (llama-server), in GiB; 0 when none runs."""
    total = 0
    for process in psutil.process_iter(["name", "memory_info"]):
        name = (process.info.get("name") or "").lower()
        info = process.info.get("memory_info")
        if info is not None and "llama-server" in name:
            total += int(info.rss)
    return total / 1024**3
