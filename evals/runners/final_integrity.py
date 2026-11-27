"""Integrity check of the final test run (docs/evaluation/final-test-protocol.md, section 6).

PASS requires: (1) every stage file sealed with a matching sha256; (2) rows exactly the frozen
input order; (3) one generation setting (GENCFG-3, the pinned digest) and the expected verifier
name and version per file; (4) the frozen-threshold sha256 equal to the protocol's, and every
threshold in the results equal to the frozen one; (5) every output file present with a matching
done-marker; (6) on test, exactly one final run log, at a commit whose protocol file is unchanged
since it was frozen. AC power is reported per stage; rows off AC make latency not quotable but do
not fail the check.

Usage: python -m evals.runners.final_integrity --split test --out-dir evals/results/final
       (dry run: --split calibration --ragtruth-split ragtruth-cal --out-dir evals/results/dryrun)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

from evals.final import VERIFIERS
from evals.stages import read_rows, stage_path
from groundcheck.runtime.atomic import IntegrityError, is_done, mark_done, write_text_atomic
from groundcheck.runtime.memory import FAILED_CHECK_EXIT_CODE, run_guarded

ROOT = Path(__file__).resolve().parents[2]
PROTOCOL = ROOT / "docs" / "evaluation" / "final-test-protocol.md"
FROZEN = ROOT / "evals" / "frozen" / "final_thresholds.json"
PROTOCOL_COMMIT = "977bdfd1778328efcc1fc197a52e7d14db6d9ee2"
DIGEST = "a80c4f17acd55265feec403c7aef86be0c25983ab279d83f3bcd3abbcb5b8b72"
EXPECTED_VERIFIERS = {
    "V1": ("V1-nli-deberta-v3-xsmall", "2"),
    "V2": ("V2-hhem-2.1-open", "1"),
    "V3-17m": ("V3-tinylettuce-ettin-17m-en", "1"),
    "V4a": ("V4a-qnli-deberta-v3-small", "1"),
    "V4b": ("V4b-roberta-base-squad2-noanswer", "1"),
}
RAGTRUTH_VERIFIERS = ("V1", "V2", "V3-17m")
N = 2000


def git_ok(*args: str) -> bool:
    cmd = ["git", *args]
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, check=False).returncode == 0  # noqa: S603


def frozen_thresholds(entry: dict[str, Any]) -> dict[str, float | str]:
    out: dict[str, float | str] = {}
    for a, v in entry.get("alpha", {}).items():
        out[f"alpha {a}"] = v["threshold"]
    for c, v in entry.get("fixed_coverage", {}).items():
        out[f"coverage {c}"] = v["threshold"]
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", required=True)
    parser.add_argument("--ragtruth-split", default="ragtruth-test")
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args(argv)
    out_dir = ROOT / args.out_dir
    checks: list[dict[str, Any]] = []

    def check(name: str, ok: bool, detail: str) -> None:
        checks.append({"check": name, "pass": ok, "detail": detail})

    squad_order = json.loads((ROOT / "evals/splits/squad_v2" / f"{args.split}.json").read_text())[
        "question_order"
    ][:N]
    rt_file = "test" if args.ragtruth_split == "ragtruth-test" else "cal"
    rt_order = json.loads(
        (ROOT / "evals/splits/ragtruth" / f"{rt_file}_one_per_source.json").read_text()
    )["response_ids"]
    stages: list[tuple[str, str, list[str], str | None]] = [
        (args.split, "retrieval", squad_order, None),
        (args.split, "generation_gpu", squad_order, None),
    ]
    stages += [(args.split, f"verify_{v}", squad_order, v) for v in VERIFIERS]
    stages += [(args.ragtruth_split, f"verify_{v}", rt_order, v) for v in RAGTRUTH_VERIFIERS]
    power: dict[str, dict[str, int]] = {}
    for split, name, expected, verifier in stages:
        path = stage_path(split, name)
        label = f"{split}/{name}"
        try:
            sealed = is_done(path)
            detail = "sealed, sha256 matches" if sealed else "not sealed"
        except IntegrityError as exc:
            sealed, detail = False, str(exc)
        check(f"1 sealed {label}", sealed, detail)
        rows = read_rows(path)
        ids = [str(r["qid"]) for r in rows]
        check(f"2 order {label}", ids == expected, f"{len(ids)} rows, expected {len(expected)}")
        if name == "generation_gpu":
            configs = Counter(json.dumps(r.get("generation_config"), sort_keys=True) for r in rows)
            cfg = json.loads(next(iter(configs))) if len(configs) == 1 else {}
            ok = len(configs) == 1 and cfg.get("version") == "GENCFG-3" and cfg.get(
                "model_digest") == DIGEST  # fmt: skip
            check(f"3 settings {label}", ok, f"{len(configs)} setting(s); {cfg.get('version')}")
        if verifier:
            names = {(r["verifier"], r["verifier_version"]) for r in rows}
            ok = names == {EXPECTED_VERIFIERS[verifier]}
            check(f"3 verifier {label}", ok, f"{sorted(names)}")
        if rows and "power" in rows[0]:
            power[label] = dict(Counter(str(r.get("power")) for r in rows))

    protocol_text = PROTOCOL.read_text(encoding="utf-8")
    stated = re.search(r"sha256\s+([0-9a-f]{64})", protocol_text)
    frozen_text = FROZEN.read_text(encoding="utf-8")
    actual = hashlib.sha256(frozen_text.encode()).hexdigest()
    stated_sha = stated.group(1) if stated else None
    check(
        "4 frozen thresholds sha256", stated_sha == actual, f"file {actual}, protocol {stated_sha}"
    )
    frozen = json.loads(frozen_text)["systems"]
    results_path = out_dir / f"{args.split}_squad_selective.json"
    if results_path.exists():
        results = json.loads(results_path.read_text())
        changed = []
        for system in results["systems"]:
            want = frozen_thresholds(frozen.get(system["name"], {}))
            got: dict[str, float | str] = {}
            for a, v in system.get("alpha", {}).items():
                got[f"alpha {a}"] = v["threshold"]
            for c, v in system.get("fixed_coverage", {}).items():
                got[f"coverage {c}"] = v["threshold"]
            for key, value in want.items():
                used = got.get(key)
                same = used == value or (
                    value == "inf" and isinstance(used, float) and math.isinf(used)
                )
                if not same:
                    changed.append(f"{system['name']} {key}")
        check("4 thresholds used equal frozen", not changed, ", ".join(changed) or "all equal")
        recorded = results.get("frozen_thresholds_sha256", "")
        check("4 results record the frozen sha256", recorded == actual, recorded)
    rt_name = (
        "test_ragtruth_verifiers.json"
        if args.split == "test"
        else f"{args.split}_ragtruth_verifiers.json"
    )
    outputs = [
        f"{args.split}_squad_selective.json",
        f"{args.split}_squad_sensitivity_f1.json",
        rt_name,
    ]
    for name in outputs:
        path = out_dir / name
        try:
            ok = is_done(path)
        except IntegrityError:
            ok = False
        check(
            f"5 output {name}", ok, "present, done-marker matches" if ok else "missing or altered"
        )
    figure = out_dir / "figures" / f"{args.split}_frontier.png"
    check("5 output figure", figure.exists(), str(figure.relative_to(ROOT)))

    if args.split == "test":
        logs = sorted((ROOT / "docs/progress/logs").glob("run-final-test-*.log"))
        check("6 exactly one final run log", len(logs) == 1, ", ".join(p.name for p in logs))
        text = logs[0].read_text(encoding="utf-8") if logs else ""
        commits = sorted(set(re.findall(r"PREFLIGHT commit=([0-9a-f]{40})", text)))
        rel = PROTOCOL.relative_to(ROOT).as_posix()
        unchanged = bool(commits) and all(
            git_ok("diff", "--quiet", PROTOCOL_COMMIT, c, "--", rel) for c in commits
        )
        commit = ", ".join(commits)
        check("6 protocol unchanged at the run's commit", unchanged, f"run commit {commit or '?'}")
    else:
        check("6 run log", True, f"dry run on {args.split}: not applicable")

    passed = all(c["pass"] for c in checks)
    report = {"split": args.split, "pass": passed, "checks": checks, "power_per_stage": power,
              "frozen_thresholds_sha256": actual}  # fmt: skip
    out = out_dir / "integrity.json"
    write_text_atomic(out, json.dumps(report, indent=1) + "\n")
    mark_done(out)
    lines = [f"{'PASS' if c['pass'] else 'FAIL'}  {c['check']}: {c['detail']}" for c in checks]
    lines += [f"power {k}: {v}" for k, v in power.items()]
    lines.append(f"INTEGRITY={'PASS' if passed else 'FAIL'}")
    log = ROOT / "docs/progress/logs" / ("final-integrity.txt" if args.split == "test"
                                         else f"dryrun-integrity-{args.split}.txt")  # fmt: skip
    log.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))
    return 0 if passed else FAILED_CHECK_EXIT_CODE


if __name__ == "__main__":
    sys.exit(run_guarded(main))
