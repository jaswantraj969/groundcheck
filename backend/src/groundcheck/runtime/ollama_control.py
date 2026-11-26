"""Start, restart and check the local Ollama server (Windows app or plain `ollama serve`)."""

from __future__ import annotations

import contextlib
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import httpx
import psutil

OLLAMA_PROCESS_NAMES = ("ollama app.exe", "ollama.exe", "llama-server.exe", "ollama")


def is_up(base_url: str) -> bool:
    try:
        return httpx.get(f"{base_url.rstrip('/')}/api/version", timeout=5).status_code == 200
    except httpx.HTTPError:
        return False


def _start_command() -> list[str]:
    if sys.platform == "win32":
        app = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama app.exe"
        if app.exists():
            return [str(app)]
    exe = shutil.which("ollama")
    if exe is None:
        raise RuntimeError("ollama executable not found")
    return [exe, "serve"]


def start(base_url: str, wait_seconds: int = 120) -> None:
    if is_up(base_url):
        return
    subprocess.Popen(  # noqa: S603 - fixed path to the installed Ollama
        _start_command(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
    )
    deadline = time.monotonic() + wait_seconds
    while time.monotonic() < deadline:
        if is_up(base_url):
            return
        time.sleep(2)
    raise RuntimeError(f"Ollama did not come up within {wait_seconds} s")


def stop(wait_seconds: int = 30) -> list[str]:
    """Terminate the Ollama app, server and model runner. Returns the names stopped."""
    stopped: list[str] = []
    victims = [
        p
        for p in psutil.process_iter(["name"])
        if (p.info.get("name") or "").lower() in OLLAMA_PROCESS_NAMES
    ]
    for process in victims:
        try:
            process.terminate()
            stopped.append(str(process.info.get("name")))
        except psutil.Error:
            pass
    _gone, alive = psutil.wait_procs(victims, timeout=wait_seconds)
    for process in alive:
        with contextlib.suppress(psutil.Error):
            process.kill()
    return stopped


def restart(base_url: str) -> list[str]:
    stopped = stop()
    time.sleep(2)
    start(base_url)
    return stopped
