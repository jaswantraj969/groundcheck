"""Long-run orchestrator: pre-flight, keep-awake, heartbeats, per-step and total timeouts, one log.

Plans:
- calibration: SQuAD calibration stages (N questions) and RAGTruth calibration verifier runs,
  then the V3 size choice and the threshold/frontier analysis. Never reads a test split.

Time (calibration, measured where possible): retrieval 81.5 min for 1980 questions
(about 2.5 s each, run of 2026-11-24); generation 268.5 min for 2000 questions with a fresh
model load per request (run of 2026-11-26, ADR-0010); verifiers from 50-item measurements
(MEAN_SECONDS below): RAGTruth about 71 min for the remaining items, SQuAD about 34 min.
With retrieval and generation finished, about 2 h.

Every step is resumable: stage files keep finished rows and are sealed with a sha256 marker, so
rerunning the same command continues where it stopped. Docker runs only for the retrieval step;
Ollama only for generation (ADR-0006).

Usage (from the repository root):
  backend/.venv/Scripts/python.exe scripts/orchestrate.py calibration
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "backend" / "src")]

import httpx

from groundcheck.runtime.memory import (
    ABORT_EXIT_CODE,
    FAILED_CHECK_EXIT_CODE,
    LONG_RUN_MIN_FREE_GIB,
    UNHANDLED_EXIT_CODE,
    free_gib,
)
from groundcheck.runtime.power import power_state

PYTHON = sys.executable
OLLAMA_URL = os.environ.get("GROUNDCHECK_OLLAMA_URL", "http://127.0.0.1:11434")
MODEL = "llama3.2:3b"
MODEL_DIGEST = "a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72"
COMPOSE = ["docker", "compose", "-f", str(ROOT / "infra" / "docker-compose.yml")]
N_SQUAD = 2000
TIMEOUT_EXIT_CODE = 4
SETTINGS_MISMATCH_EXIT_CODE = 6
EXIT_LABELS = {
    2: "PRE-FLIGHT FAILED",
    ABORT_EXIT_CODE: "RAM ABORT",
    TIMEOUT_EXIT_CODE: "TIMEOUT",
    UNHANDLED_EXIT_CODE: "UNHANDLED ERROR",
    SETTINGS_MISMATCH_EXIT_CODE: "SETTINGS MISMATCH",
    FAILED_CHECK_EXIT_CODE: "FAILED CHECK",
}
VM_PROCESS_NAMES = ("vmmem", "vmmemwsl")


class Run:
    def __init__(self, name: str, total_hours: float, single_log: bool = False) -> None:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        logs = ROOT / "docs" / "progress" / "logs"
        existing = sorted(logs.glob(f"run-{name}-*.log")) if single_log else []
        # The final test run keeps one log across resumes (protocol section 6, check 6).
        self.log_path = existing[0] if existing else logs / f"run-{name}-{stamp}.log"
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self.deadline = time.monotonic() + total_hours * 3600
        self.step = "start"
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.env = os.environ | {
            "PYTHONPATH": os.pathsep.join([str(ROOT), str(ROOT / "backend" / "src")]),
            "PYTHONUNBUFFERED": "1",
        }

    def write(self, line: str) -> None:
        """The only writer of the log, so heartbeats and step output never interleave."""
        with self.lock:
            print(line, flush=True)
            with self.log_path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(line + "\n")

    def log(self, message: str) -> None:
        self.write(f"{datetime.now(UTC).isoformat(timespec='seconds')} {message}")

    def heartbeat(self) -> None:
        while not self.stop.wait(60):
            self.log(f"HEARTBEAT step={self.step} free_gib={free_gib():.3f} power={power_state()}")

    def run(self, label: str, args: list[str], timeout_minutes: float) -> None:
        self.step = label
        remaining = self.deadline - time.monotonic()
        if remaining <= 0:
            raise SystemExit(f"TOTAL TIMEOUT before step {label}")
        timeout = min(timeout_minutes * 60, remaining)
        self.log(f"STEP START {label}: {' '.join(args)} (timeout {timeout / 60:.0f} min)")
        start = time.monotonic()
        process = subprocess.Popen(
            args,
            cwd=ROOT,
            env=self.env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        stream = process.stdout

        def pump() -> None:
            if stream is not None:
                for line in stream:
                    self.write(line.rstrip("\n"))

        reader = threading.Thread(target=pump, daemon=True)
        reader.start()
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            process.kill()
            reader.join(10)
            self.log(f"STEP TIMEOUT {label} after {timeout / 60:.0f} min")
            raise SystemExit(TIMEOUT_EXIT_CODE) from None
        reader.join(30)
        self.log(f"STEP END {label}: exit {code} in {(time.monotonic() - start) / 60:.1f} min")
        if code == ABORT_EXIT_CODE:
            self.log(f"RAM ABORT in step {label}: finished rows are kept; rerun to resume")
            raise SystemExit(ABORT_EXIT_CODE)
        if code in EXIT_LABELS:
            self.log(f"{EXIT_LABELS[code]} in step {label} (exit {code})")
            raise SystemExit(code)
        if code != 0:
            # Not one of our codes (e.g. 3221225786 = 0xC000013A: console closed or Ctrl+C).
            self.log(f"step {label} ended with exit {code} (0x{code & 0xFFFFFFFF:08X})")
            raise SystemExit(UNHANDLED_EXIT_CODE)


def check(condition: bool, message: str, failures: list[str]) -> None:
    print(("ok   " if condition else "FAIL ") + message, flush=True)
    if not condition:
        failures.append(message)


def preflight(run: Run) -> None:
    failures: list[str] = []
    status = subprocess.run(
        ["git", "status", "--porcelain", "--untracked-files=no"],
        cwd=ROOT, capture_output=True, text=True, check=False,
    ).stdout.strip()  # fmt: skip
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    ).stdout.strip()
    check(status == "", "working tree has no uncommitted changes to tracked files", failures)
    check(power_state() == "ac", f"on AC power (now: {power_state()})", failures)
    free = free_gib()
    check(
        free >= LONG_RUN_MIN_FREE_GIB,
        f"free RAM {free:.2f} GiB >= {LONG_RUN_MIN_FREE_GIB}",
        failures,
    )
    check(shutil.which("docker") is not None, "docker CLI found", failures)
    from evals.data.download import load_manifest, path_of

    from groundcheck.models import registry

    for name in load_manifest():
        try:
            path_of(name)
            ok = True
        except (FileNotFoundError, SystemExit):
            ok = False
        check(ok, f"dataset {name} present and matches its sha256", failures)
    for name in ("bge-small-en-v1.5", "ms-marco-MiniLM-L6-v2", "nli-deberta-v3-xsmall",
                 "hhem-2.1-open", "flan-t5-base-tokenizer", "tinylettuce-ettin-17m-en",
                 "tinylettuce-ettin-32m-en", "tinylettuce-ettin-68m-en",
                 "nli-deberta-v3-small", "roberta-base-squad2"):  # fmt: skip
        present = all(
            (registry.local_dir(name) / p).exists() for p in registry.MODELS[name].weights
        )
        check(present, f"model files present: {name}", failures)
    run.log(f"PREFLIGHT commit={commit} free_gib={free:.3f} power={power_state()}")
    if failures:
        run.log("PREFLIGHT FAILED: " + "; ".join(failures))
        raise SystemExit(2)
    run.log("PREFLIGHT OK")


def ollama_up() -> bool:
    try:
        return httpx.get(f"{OLLAMA_URL}/api/version", timeout=5).status_code == 200
    except httpx.HTTPError:
        return False


def ensure_ollama(run: Run) -> None:
    if not ollama_up():
        exe = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / "Ollama" / "ollama app.exe"
        run.log(f"starting Ollama: {exe}")
        subprocess.Popen([str(exe)], cwd=ROOT)
        for _ in range(60):
            if ollama_up():
                break
            time.sleep(2)
    if not ollama_up():
        raise SystemExit("Ollama did not start")
    tags = httpx.get(f"{OLLAMA_URL}/api/tags", timeout=30).json()
    digests = {m["name"]: m["digest"] for m in tags.get("models", [])}
    if digests.get(MODEL) != MODEL_DIGEST:
        raise SystemExit(f"{MODEL} digest {digests.get(MODEL)} is not the pinned {MODEL_DIGEST}")
    run.log(f"Ollama up; {MODEL} digest matches")


def unload_model(run: Run, model: str = MODEL) -> None:
    if ollama_up():
        httpx.post(
            f"{OLLAMA_URL}/api/generate", json={"model": model, "keep_alive": 0}, timeout=120
        )
        run.log(f"unloaded {model} (frees RAM and VRAM for the verifiers)")


def docker_up(run: Run) -> None:
    run.run("docker-desktop-start", ["docker", "desktop", "start"], 10)
    run.run("compose-up", [*COMPOSE, "up", "-d", "--wait", "postgres"], 10)
    run.run("migrate", [PYTHON, "-m", "alembic", "-c", str(ROOT / "backend" / "alembic.ini"),
                        "upgrade", "head"], 5)  # fmt: skip


def docker_down(run: Run) -> None:
    run.run("compose-stop", [*COMPOSE, "stop"], 5)
    run.run("docker-desktop-stop", ["docker", "desktop", "stop"], 5)
    wait_for_vm_release(run)


def vm_rss_gib() -> float:
    import psutil

    total = 0
    for process in psutil.process_iter(["name", "memory_info"]):
        name = (process.info.get("name") or "").lower().removesuffix(".exe")
        info = process.info.get("memory_info")
        if info is not None and name in VM_PROCESS_NAMES:
            total += int(info.rss)
    return total / 1024**3


def wait_for_vm_release(run: Run, limit_seconds: int = 180) -> None:
    """After Docker Desktop stops, wait until the WSL VM (vmmem) has given its memory back."""
    deadline = time.monotonic() + limit_seconds
    while time.monotonic() < deadline:
        held = vm_rss_gib()
        if held < 0.3:
            run.log(f"WSL VM released (vmmem {held:.3f} GiB); free RAM {free_gib():.3f} GiB")
            return
        time.sleep(5)
    run.log(
        f"WSL VM still holds {vm_rss_gib():.3f} GiB after {limit_seconds} s; running wsl --shutdown"
    )
    subprocess.run(["wsl", "--shutdown"], cwd=ROOT, check=False, timeout=120)
    time.sleep(10)
    run.log(f"after wsl --shutdown: vmmem {vm_rss_gib():.3f} GiB, free RAM {free_gib():.3f} GiB")


def ram_gate(run: Run, before: str) -> None:
    """Re-check the long-run RAM minimum before a model step; below it, stop with code 3."""
    free = free_gib()
    run.log(f"RAM GATE before {before}: free {free:.3f} GiB (minimum {LONG_RUN_MIN_FREE_GIB})")
    if free < LONG_RUN_MIN_FREE_GIB:
        run.log(f"RAM ABORT before {before}: close other applications and rerun to resume")
        raise SystemExit(ABORT_EXIT_CODE)


def stage_sealed(split: str, name: str, n: int) -> bool:
    from evals.stages import read_rows, stage_path

    from groundcheck.runtime.atomic import IntegrityError, is_done

    path = stage_path(split, name)
    try:
        return is_done(path) and len(read_rows(path)) == n
    except IntegrityError:
        return False


def module(name: str, *args: str) -> list[str]:
    return [PYTHON, "-m", name, *args]


def plan_calibration(run: Run) -> None:
    # Measured 2026-11-24: 1980 questions in 81.5 min (about 2.5 s each), so 180 min allows margin.
    if stage_sealed("calibration", "retrieval", N_SQUAD):
        run.log("retrieve-squad-cal: already sealed with all rows; skipped (Docker not started)")
    else:
        docker_up(run)
        run.run("retrieve-squad-cal",
                module("evals.runners.stage_retrieve", "--split", "calibration",
                       "--n", str(N_SQUAD)), 180)  # fmt: skip
        docker_down(run)

    ram_gate(run, "generate-squad-cal")
    ensure_ollama(run)
    run.run("generate-squad-cal",
            module("evals.runners.stage_generate", "--split", "calibration",
                   "--n", str(N_SQUAD), "--mode", "gpu"), 360)  # fmt: skip
    unload_model(run)

    ram_gate(run, "verifiers")
    for verifier in ("V3-17m", "V3-32m", "V3-68m", "V1", "V2"):
        minutes = step_minutes(RAGTRUTH_ITEMS, MEAN_SECONDS["ragtruth"][verifier])
        run.run(f"ragtruth-cal-{verifier}",
                module("evals.runners.ragtruth_verify", "--split", "ragtruth-cal",
                       "--verifier", verifier), minutes)  # fmt: skip
    run.run(
        "ragtruth-cal-metrics",
        module("evals.runners.verifier_metrics", "--out", "verifiers_ragtruth_cal"),
        10,
    )
    run.run("choose-v3",
            module("evals.runners.choose_v3", "--metrics",
                   str(ROOT / "evals" / "results" / "verifiers_ragtruth_cal.json")), 5)  # fmt: skip
    chosen = json.loads((ROOT / "evals/results/v3_choice.json").read_text())["chosen"]
    run.log(f"V3 size chosen: {chosen}")

    for verifier in ("V1", "V2", chosen):
        minutes = step_minutes(N_SQUAD, MEAN_SECONDS["squad"][verifier])
        run.run(f"verify-squad-cal-{verifier}",
                module("evals.runners.stage_verify", "--split", "calibration",
                       "--n", str(N_SQUAD), "--verifier", verifier), minutes)  # fmt: skip
    run.run(
        "calibrate-squad",
        module("evals.runners.calibrate_squad", "--n", str(N_SQUAD), "--v3", chosen),
        30,
    )


# V4a and V4b (ADR-0012): mean seconds per SQuAD question, measured on 50 calibration questions
# on AC (docs/progress/logs/verifier-throughput-v4.txt). Filled in from that measurement.
V4A_MEAN_SECONDS = 0.1434
V4B_MEAN_SECONDS = 1.3029

# Mean verifier seconds per item, measured on 50 items each on AC (2026-11-26,
# docs/progress/logs/verifier-throughput.txt). One item = one RAGTruth response (all its claims)
# or one SQuAD question (all its claims).
MEAN_SECONDS: dict[str, dict[str, float]] = {
    "ragtruth": {"V1": 3.832, "V2": 13.3437, "V3-17m": 1.1142, "V3-32m": 1.8671, "V3-68m": 4.9792},
    "squad": {
        "V1": 0.084,
        "V2": 0.5352,
        "V3-17m": 0.0558,
        "V3-32m": 0.1593,
        "V3-68m": 0.4145,
        "V4a": V4A_MEAN_SECONDS,
        "V4b": V4B_MEAN_SECONDS,
    },
}
RAGTRUTH_ITEMS = 225  # one response per source (ADR-0007)
MARGIN = 2.0  # at least 50% required; 100% used
LOAD_MINUTES = 5.0  # model load, data loading, sealing


def step_minutes(items: int, mean_seconds: float) -> float:
    """Timeout for a verifier step over all its items (not only the remaining ones)."""
    return max(10.0, round(items * mean_seconds / 60 * MARGIN + LOAD_MINUTES))


def report_progress(run: Run) -> None:
    """What a calibration run would find on disk: sealed stages are skipped or resumed."""
    from evals.stages import read_rows, stage_path

    retrieval_done = stage_sealed("calibration", "retrieval", N_SQUAD)
    run.log(f"DRY RUN retrieval sealed with {N_SQUAD} rows: {retrieval_done} "
            f"({'skipped, Docker not started' if retrieval_done else 'will run'})")  # fmt: skip
    squad = json.loads((ROOT / "evals/splits/squad_v2/calibration.json").read_text())
    squad_order = squad["question_order"][:N_SQUAD]
    ragtruth_file = ROOT / "evals/splits/ragtruth/cal_one_per_source.json"
    ragtruth_order = json.loads(ragtruth_file.read_text())["response_ids"]
    verifiers = ("V1", "V2", "V3-17m", "V3-32m", "V3-68m")
    stages = [
        ("calibration", "retrieval", squad_order),
        ("calibration", "generation_gpu", squad_order),
    ]
    stages += [("calibration", f"verify_{v}", squad_order) for v in (*verifiers, "V4a", "V4b")]
    stages += [
        ("calibration", "generation_glarge", squad_order),
        ("calibration", "reader_V4b", squad_order),
    ]
    stages += [("calibration", f"verify_{v}_glarge", squad_order) for v in ("V2", "V3-17m", "V4a")]
    stages += [("ragtruth-cal", f"verify_{v}", ragtruth_order) for v in verifiers]
    bad = 0
    for split, name, expected in stages:
        rows = read_rows(stage_path(split, name))
        ids = [str(r["qid"]) for r in rows]
        ok = ids == expected[: len(ids)]
        bad += not ok
        extra = ""
        if split == "ragtruth-cal":
            full = {str(r["qid"]) for r in read_rows(stage_path(split, f"{name}_all"))}
            extra = f"; {len(full & set(expected[len(ids) :]))} more reusable from {name}_all"
        run.log(
            f"DRY RUN {split}/{name}: {len(ids)}/{len(expected)} rows; item set matches the "
            f"pre-registered order: {ok}{extra}"
        )
    if bad:
        run.log(f"DRY RUN FAILED CHECK: {bad} stage file(s) hold items outside the expected order")
        raise SystemExit(FAILED_CHECK_EXIT_CODE)


def plan_calibration_v2(run: Run) -> None:
    """ADR-0012: verifiers on the rebuilt GENCFG-3 generation, V4a and V4b, the v2 analysis."""
    if not stage_sealed("calibration", "generation_gpu", N_SQUAD):
        raise SystemExit(FAILED_CHECK_EXIT_CODE)  # generation must be sealed (rebuilt first)
    ram_gate(run, "verifiers")
    chosen = json.loads((ROOT / "evals/results/v3_choice.json").read_text())["chosen"]
    for verifier in ("V1", "V2", chosen, "V4a", "V4b"):
        minutes = step_minutes(N_SQUAD, MEAN_SECONDS["squad"][verifier])
        run.run(f"verify-squad-cal-{verifier}",
                module("evals.runners.stage_verify", "--split", "calibration",
                       "--n", str(N_SQUAD), "--verifier", verifier), minutes)  # fmt: skip
    run.run(
        "calibrate-squad-v2",
        module("evals.runners.calibrate_squad_v2", "--n", str(N_SQUAD), "--v3", chosen),
        30,
    )
    run.run("check-inputs", module("evals.runners.check_inputs"), 10)


# ADR-0013: G-large per-question seconds (fresh load + generation), mean of the first 20
# calibration questions (docs/progress/logs/run-generation-glarge-20.log); reader mean of 50
# (docs/progress/logs/run-reader-throughput-50.log).
GLARGE_ROW_SECONDS = 0.0
READER_MEAN_SECONDS = 1.3118


def plan_calibration_glarge(run: Run) -> None:
    """ADR-0013: G-large generation, reader stage, V2/V3/V4a on G-large, analysis."""
    choice = json.loads((ROOT / "evals/results/dev/glarge_choice.json").read_text())["chosen"]
    if not choice or GLARGE_ROW_SECONDS <= 0:
        raise SystemExit(FAILED_CHECK_EXIT_CODE)  # selection and the 20-question measurement first
    model = str(choice["model"])
    ram_gate(run, "generate-glarge")
    ensure_ollama(run)
    tags = httpx.get(f"{OLLAMA_URL}/api/tags", timeout=30).json()
    digest = {m["name"]: m["digest"] for m in tags.get("models", [])}.get(model)
    if digest != choice["digest"]:
        run.log(f"FAILED CHECK: {model} digest {digest} is not the selected {choice['digest']}")
        raise SystemExit(FAILED_CHECK_EXIT_CODE)
    run.log(f"G-large {model} digest matches the selection ({digest})")
    run.run("generate-glarge",
            module("evals.runners.stage_generate", "--split", "calibration", "--n", str(N_SQUAD),
                   "--mode", "gpu", "--model", model, "--stage", "generation_glarge"),
            step_minutes(N_SQUAD, GLARGE_ROW_SECONDS))  # fmt: skip
    unload_model(run, model)
    ram_gate(run, "reader and verifiers")
    run.run("reader-V4b",
            module("evals.runners.stage_reader", "--split", "calibration", "--n", str(N_SQUAD)),
            step_minutes(N_SQUAD, READER_MEAN_SECONDS))  # fmt: skip
    chosen = json.loads((ROOT / "evals/results/v3_choice.json").read_text())["chosen"]
    for verifier in ("V2", chosen, "V4a"):
        run.run(f"verify-glarge-{verifier}",
                module("evals.runners.stage_verify", "--split", "calibration", "--n", str(N_SQUAD),
                       "--verifier", verifier, "--generation", "generation_glarge",
                       "--tag", "_glarge"),
                step_minutes(N_SQUAD, MEAN_SECONDS["squad"][verifier]))  # fmt: skip
    run.run("calibrate-squad-glarge",
            module("evals.runners.calibrate_squad_glarge", "--n", str(N_SQUAD), "--v3", chosen),
            30)  # fmt: skip


# Final test (docs/evaluation/final-test-protocol.md, section 7). Wall-clock seconds per question,
# measured on calibration on AC: retrieval 81.5 min for 1980 questions including ingest
# (run-calibration-20261124T192243Z.log), generation 268.5 min for 2000 questions with one fresh
# load per request (run-calibration-20261126T101032Z.log). Verifier means: MEAN_SECONDS.
RETRIEVAL_ROW_SECONDS = 81.5 * 60 / 1980
GENERATION_ROW_SECONDS = 268.5 * 60 / 2000
FINAL_VERIFIERS = ("V1", "V2", "V3-17m", "V4a", "V4b")
FINAL_RAGTRUTH_VERIFIERS = ("V1", "V2", "V3-17m")


def final_step_minutes() -> dict[str, float]:
    minutes = {
        "retrieve": step_minutes(N_SQUAD, RETRIEVAL_ROW_SECONDS),
        "generate": step_minutes(N_SQUAD, GENERATION_ROW_SECONDS),
    }
    for v in FINAL_VERIFIERS:
        minutes[f"verify-{v}"] = step_minutes(N_SQUAD, MEAN_SECONDS["squad"][v])
    for v in FINAL_RAGTRUTH_VERIFIERS:
        minutes[f"ragtruth-{v}"] = step_minutes(RAGTRUTH_ITEMS, MEAN_SECONDS["ragtruth"][v])
    minutes |= {"ragtruth-metrics": 10.0, "evaluate": 30.0, "integrity": 10.0}
    return minutes


def expected_final_minutes() -> float:
    """Expected run time without margin (measured means), for the G1 checklist."""
    total = N_SQUAD * (RETRIEVAL_ROW_SECONDS + GENERATION_ROW_SECONDS) / 60
    total += sum(N_SQUAD * MEAN_SECONDS["squad"][v] / 60 for v in FINAL_VERIFIERS)
    total += sum(
        RAGTRUTH_ITEMS * MEAN_SECONDS["ragtruth"][v] / 60 for v in FINAL_RAGTRUTH_VERIFIERS
    )
    return total


def check_ollama_digest(run: Run) -> None:
    tags = httpx.get(f"{OLLAMA_URL}/api/tags", timeout=30).json()
    digest = {m["name"]: m["digest"] for m in tags.get("models", [])}.get(MODEL)
    if digest != MODEL_DIGEST:
        run.log(f"FAILED CHECK: {MODEL} digest {digest} is not the frozen {MODEL_DIGEST}")
        raise SystemExit(FAILED_CHECK_EXIT_CODE)
    run.log(f"{MODEL} digest matches the protocol ({digest})")


def run_final(run: Run, split: str, ragtruth: str, out_dir: str) -> None:
    minutes = final_step_minutes()
    run.log("STEP TIMEOUTS (min): " + ", ".join(f"{k} {v:.0f}" for k, v in minutes.items()))
    run.log(f"EXPECTED RUN TIME without margin: {expected_final_minutes() / 60:.1f} h")
    if stage_sealed(split, "retrieval", N_SQUAD):
        run.log(f"retrieve-{split}: sealed with all rows; skipped (Docker not started)")
    else:
        docker_up(run)
        run.run(f"retrieve-{split}",
                module("evals.runners.stage_retrieve", "--split", split, "--n", str(N_SQUAD)),
                minutes["retrieve"])  # fmt: skip
        docker_down(run)
    if stage_sealed(split, "generation_gpu", N_SQUAD):
        run.log(f"generate-{split}: sealed with all rows; skipped (Ollama not used)")
    else:
        ram_gate(run, f"generate-{split}")
        ensure_ollama(run)
        check_ollama_digest(run)
        run.run(f"generate-{split}",
                module("evals.runners.stage_generate", "--split", split, "--n", str(N_SQUAD),
                       "--mode", "gpu"), minutes["generate"])  # fmt: skip
        unload_model(run)
    for v in FINAL_VERIFIERS:
        if stage_sealed(split, f"verify_{v}", N_SQUAD):
            run.log(f"verify-{split}-{v}: sealed with all rows; skipped")
            continue
        ram_gate(run, f"verify-{split}-{v}")
        run.run(f"verify-{split}-{v}",
                module("evals.runners.stage_verify", "--split", split, "--n", str(N_SQUAD),
                       "--verifier", v), minutes[f"verify-{v}"])  # fmt: skip
    for v in FINAL_RAGTRUTH_VERIFIERS:
        if stage_sealed(ragtruth, f"verify_{v}", RAGTRUTH_ITEMS):
            run.log(f"{ragtruth}-{v}: sealed with all rows; skipped")
            continue
        ram_gate(run, f"{ragtruth}-{v}")
        run.run(f"{ragtruth}-{v}",
                module("evals.runners.ragtruth_verify", "--split", ragtruth, "--verifier", v),
                minutes[f"ragtruth-{v}"])  # fmt: skip
    rt_out = f"{Path(out_dir).name}/{split}_ragtruth_verifiers"
    run.run(f"{ragtruth}-metrics",
            module("evals.runners.verifier_metrics", "--split", ragtruth, "--out", rt_out,
                   "--verifiers", *FINAL_RAGTRUTH_VERIFIERS),
            minutes["ragtruth-metrics"])  # fmt: skip
    run.run("evaluate",
            module("evals.runners.final_test_eval", "--split", split, "--out-dir", out_dir),
            minutes["evaluate"])  # fmt: skip
    run.run("integrity",
            module("evals.runners.final_integrity", "--split", split, "--ragtruth-split", ragtruth,
                   "--out-dir", out_dir), minutes["integrity"])  # fmt: skip


def report_final_plan(run: Run) -> None:
    """Timeouts, expected time and what is already on disk; reads no test data."""
    minutes = final_step_minutes()
    timeouts = ", ".join(f"{k} {v:.0f}" for k, v in minutes.items())
    run.log(f"DRY RUN STEP TIMEOUTS (min): {timeouts}")
    run.log(f"DRY RUN sum of step timeouts {sum(minutes.values()) / 60:.1f} h")
    run.log(f"DRY RUN expected run time without margin {expected_final_minutes() / 60:.1f} h")
    from evals.stages import stage_path

    names = [("test", "retrieval"), ("test", "generation_gpu")]
    names += [("test", f"verify_{v}") for v in FINAL_VERIFIERS]
    names += [("ragtruth-test", f"verify_{v}") for v in FINAL_RAGTRUTH_VERIFIERS]
    for split, name in names:
        path = stage_path(split, name)
        run.log(f"DRY RUN {split}/{name}: {'exists' if path.exists() else 'not started'}")


def plan_final_test(run: Run) -> None:
    """The single test read (owner gate G1). Only this plan sets GROUNDCHECK_FINAL_TEST_READ=1."""
    if (ROOT / "evals/results/final/integrity.json").exists():
        run.log("FAILED CHECK: the final test run has already completed; it is not run twice")
        raise SystemExit(FAILED_CHECK_EXIT_CODE)
    run.env["GROUNDCHECK_FINAL_TEST_READ"] = "1"
    run_final(run, "test", "ragtruth-test", "evals/results/final")


def plan_dryrun_final_test(run: Run) -> None:
    """The same steps on calibration data only (sealed stages skip); never touches test."""
    run.env.pop("GROUNDCHECK_FINAL_TEST_READ", None)
    run_final(run, "calibration", "ragtruth-cal", "evals/results/dryrun")


PLANS: dict[str, tuple[Callable[[Run], None], float]] = {
    "final-test": (plan_final_test, 19.0),
    "dryrun-final-test": (plan_dryrun_final_test, 19.0),
    "calibration-glarge": (plan_calibration_glarge, 14.0),
    "calibration": (plan_calibration, 12.0),
    "calibration-v2": (plan_calibration_v2, 6.0),
}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("plan", choices=sorted(PLANS))
    parser.add_argument("--preflight-only", action="store_true")
    parser.add_argument(
        "--dry-run", action="store_true", help="pre-flight, then report what a run would skip"
    )
    args = parser.parse_args()
    plan, hours = PLANS[args.plan]
    check_only = args.dry_run or args.preflight_only
    if args.plan == "final-test" and check_only:
        # A check of the final plan reads no test data and must not create a final run log.
        run = Run("check-final-test", hours)
    else:
        run = Run(args.plan, hours, single_log=args.plan == "final-test")
    run.log(f"RUN {args.plan} log={run.log_path} total timeout {hours} h")
    keep_awake = None
    if sys.platform == "win32":
        keep_awake = subprocess.Popen(
            ["powershell", "-NoProfile", "-File", str(ROOT / "scripts" / "keep_awake.ps1"),
             "-Minutes", str(int(hours * 60))]
        )  # fmt: skip
        run.log("keep-awake on")
    beat = threading.Thread(target=run.heartbeat, daemon=True)
    beat.start()
    code = 0
    try:
        preflight(run)
        if args.preflight_only:
            run.log("preflight only: no step run")
            return 0
        if args.dry_run and args.plan == "final-test":
            report_final_plan(run)
            return 0
        if args.dry_run:
            report_progress(run)
            return 0
        plan(run)
        run.log(f"RUN {args.plan} FINISHED OK")
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else 1
        if not isinstance(exc.code, int):
            code = FAILED_CHECK_EXIT_CODE
        label = EXIT_LABELS.get(code, "FAILED")
        run.log(f"RUN {args.plan} STOPPED ({label}, exit {code}): {exc.code}")
    except Exception as exc:
        code = UNHANDLED_EXIT_CODE
        run.log(
            f"RUN {args.plan} STOPPED (UNHANDLED ERROR, exit {code}): {type(exc).__name__}: {exc}"
        )
    finally:
        run.stop.set()
        if keep_awake is not None:
            keep_awake.terminate()
    return code


if __name__ == "__main__":
    sys.exit(main())
