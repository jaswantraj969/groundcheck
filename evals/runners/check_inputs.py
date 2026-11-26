"""Check every input file of the calibration analysis and of the RAGTruth verifier metrics.

For each stage file used by evals.runners.calibrate_squad (SQuAD calibration) and by
evals.runners.verifier_metrics (ragtruth-cal): sealed with a matching sha256, the expected
number of rows, rows exactly in the pre-registered order (frozen SQuAD question order; RAGTruth
one-response-per-source subsample), one verifier name and version per file, one generation
setting (GENCFG-2) for every generation row, and no full-set (`_all`) file among the inputs.

Usage: python -m evals.runners.check_inputs
Writes docs/progress/logs/input-check-calibration.txt; exits 7 if any check fails.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from pathlib import Path

from evals.stages import read_rows, stage_path
from groundcheck.runtime.atomic import IntegrityError, is_done
from groundcheck.runtime.memory import FAILED_CHECK_EXIT_CODE, run_guarded

ROOT = Path(__file__).resolve().parents[2]
N = 2000


def main(argv: list[str] | None = None) -> int:
    squad = json.loads((ROOT / "evals/splits/squad_v2/calibration.json").read_text())
    squad_order = squad["question_order"][:N]
    subsample = json.loads((ROOT / "evals/splits/ragtruth/cal_one_per_source.json").read_text())
    rt_order = subsample["response_ids"]
    v3 = json.loads((ROOT / "evals/results/v3_choice.json").read_text())["chosen"]
    files = [
        ("calibration", "retrieval", squad_order),
        ("calibration", "generation_gpu", squad_order),
    ]
    squad_verifiers = ["V1", "V2", v3] + [
        v for v in ("V4a", "V4b") if stage_path("calibration", f"verify_{v}").exists()
    ]
    files += [("calibration", f"verify_{v}", squad_order) for v in squad_verifiers]
    files += [
        ("ragtruth-cal", f"verify_{v}", rt_order)
        for v in ("V1", "V2", "V3-17m", "V3-32m", "V3-68m")
    ]
    lines: list[str] = []
    failures = 0
    for split, name, expected in files:
        path = stage_path(split, name)
        problems: list[str] = []
        try:
            sealed = is_done(path)
        except IntegrityError as exc:
            sealed = False
            problems.append(str(exc))
        if not sealed:
            problems.append("not sealed")
        rows = read_rows(path)
        ids = [str(r["qid"]) for r in rows]
        if ids != expected:
            problems.append(f"rows are not exactly the pre-registered order ({len(ids)} rows)")
        if name.endswith("_all"):
            problems.append("full-set file used as input")
        extra = ""
        if name.startswith("verify_"):
            names = Counter((r["verifier"], r["verifier_version"]) for r in rows)
            if len(names) != 1:
                problems.append(f"mixed verifiers/versions {dict(names)}")
            extra = f"; verifier {next(iter(names))}"
            if split == "ragtruth-cal":
                reused = sum("reused_from" in r for r in rows)
                extra += f"; rows copied from the full-set file: {reused}"
        if name == "generation_gpu":
            configs = Counter(json.dumps(r.get("generation_config"), sort_keys=True) for r in rows)
            if len(configs) != 1:
                problems.append(f"{len(configs)} different generation settings")
            cfg = json.loads(next(iter(configs)))
            carried = sum("carried_over" in r for r in rows)
            extra = (
                f"; settings {cfg.get('version')} for all rows ({carried} carried over with "
                "a byte-identical request)"
                if cfg
                else "; no settings"
            )
        if name == "retrieval":
            versions = Counter(r["retrieval_version"] for r in rows)
            extra = f"; retrieval_version {dict(versions)}"
        failures += bool(problems)
        status = "OK" if not problems else "FAIL: " + "; ".join(problems)
        lines.append(
            f"{split}/{name}: {len(rows)}/{len(expected)} rows, sealed={sealed}{extra} -> {status}"
        )
    lines.append(f"V3 size used for SQuAD: {v3} (evals/results/v3_choice.json)")
    lines.append(f"INPUT_CHECK_FAILURES={failures}")
    out = ROOT / "docs/progress/logs/input-check-calibration.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))
    return FAILED_CHECK_EXIT_CODE if failures else 0


if __name__ == "__main__":
    sys.exit(run_guarded(main))
