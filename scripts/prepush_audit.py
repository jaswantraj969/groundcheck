"""Pre-push audit (P12): run before gate G2, on the commit that will be tagged v1.0.0.

Checks (each PASS or FAIL; the log ends with PREPUSH_AUDIT=PASS only if all pass):
1. identities and attribution: scripts/check_attribution.sh (every commit authored and committed
   by the project identity; no tool-attribution strings in tracked files or commit messages);
2. secrets: gitleaks over the full history (binary from GITLEAKS, PATH or the pre-commit cache);
3. size: no tracked file, and no blob anywhere in history, larger than 5 MB;
4. data and weights (R8): no tracked dataset files, model weights, stage caches or .env;
5. licences: LICENSE and NOTICE present; every dataset of evals/data/manifest.json and every
   model of the registry named in docs/datasets.md or docs/models.md; Python (backend venv) and
   npm (package-lock) dependency licences listed, none GPL or AGPL (LGPL and MPL are allowed for
   unmodified libraries and listed);
6. working tree: no uncommitted changes to tracked files.

Usage: python scripts/prepush_audit.py   (writes docs/progress/logs/prepush-audit.txt)
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 5 * 1024 * 1024
# Root data/, models/ and var/ (downloads, weights, local state), stage caches, weight and data
# file types, and .env files. Code packages named data or models (backend/src, evals) are fine.
FORBIDDEN = re.compile(
    r"^(data|models|var)/|^evals/cache/|\.(onnx|safetensors|gguf|bin|pt|parquet|jsonl)$"
    r"|(^|/)\.env$"
)
COPYLEFT = re.compile(r"\b(A?GPL|GNU General Public|Affero)\b", re.I)
WEAK = re.compile(r"\b(LGPL|Lesser General|MPL|Mozilla Public)\b", re.I)


def run(*cmd: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, check=False)


def gitleaks_binary() -> str | None:
    found = os.environ.get("GITLEAKS") or shutil.which("gitleaks")
    if found:
        return found
    cache = Path.home() / ".cache" / "pre-commit"
    hits = sorted(cache.glob("*/golangenv-default/bin/gitleaks*")) if cache.exists() else []
    return str(hits[0]) if hits else None


def python_licences() -> list[tuple[str, str]]:
    venv = ROOT / "backend" / ".venv"
    python = venv / "Scripts" / "python.exe"
    if not python.exists():
        python = venv / "bin" / "python"
    code = (
        "import importlib.metadata as m, json\n"
        "out = []\n"
        "for d in m.distributions():\n"
        "    lic = d.metadata.get('License-Expression') or ''\n"
        "    if not lic:\n"
        "        cls = [c.split('::')[-1].strip() for c in (d.metadata.get_all('Classifier') or [])"
        " if c.startswith('License ::')]\n"
        "        lic = '; '.join(cls) or (d.metadata.get('License') or '').split('\\n')[0]\n"
        "    out.append((d.metadata['Name'], lic.strip()[:80] or 'UNKNOWN'))\n"
        "print(json.dumps(sorted(out)))\n"
    )
    result = subprocess.run([str(python), "-c", code], capture_output=True, text=True, check=True)
    pairs: list[tuple[str, str]] = [tuple(x) for x in json.loads(result.stdout)]  # type: ignore[misc]
    return pairs


def npm_licences() -> list[tuple[str, str]]:
    lock = json.loads((ROOT / "frontend" / "package-lock.json").read_text(encoding="utf-8"))
    return sorted(
        (name.split("node_modules/")[-1], str(meta.get("license", "UNKNOWN")))
        for name, meta in lock["packages"].items()
        if name
    )


def main() -> int:
    lines: list[str] = []
    failures = 0

    def check(ok: bool, label: str, detail: str = "") -> None:
        nonlocal failures
        failures += not ok
        lines.append(("PASS " if ok else "FAIL ") + label + (f": {detail}" if detail else ""))

    head = run("git", "rev-parse", "HEAD").stdout.strip()
    lines.append(f"pre-push audit at commit {head}")

    attribution = run("bash", "scripts/check_attribution.sh")
    last = attribution.stdout.strip().splitlines()[-1] if attribution.stdout.strip() else ""
    check(attribution.returncode == 0, "1 identities and attribution", last)

    binary = gitleaks_binary()
    if binary:
        leaks = run(binary, "detect", "--source", ".", "--no-banner", "--redact",
                    "--log-opts=--all")  # fmt: skip
        summary = [x for x in (leaks.stdout + leaks.stderr).splitlines() if "leaks" in x]
        check(leaks.returncode == 0, "2 gitleaks over the full history",
              re.sub(r"\x1b\[[0-9;]*m", "", summary[-1]) if summary else "")  # fmt: skip
    else:
        check(False, "2 gitleaks over the full history", "gitleaks not found")

    tracked = run("git", "ls-files", "-z").stdout.split("\0")
    tracked = [t for t in tracked if t]
    big = [t for t in tracked if (ROOT / t).is_file() and (ROOT / t).stat().st_size > LIMIT]
    check(not big, "3a no tracked file over 5 MB", ", ".join(big) or f"{len(tracked)} files")
    objects = run("git", "rev-list", "--objects", "--all").stdout
    batch = subprocess.run(
        ["git", "cat-file", "--batch-check=%(objecttype) %(objectsize) %(rest)"],
        cwd=ROOT, input=objects, capture_output=True, text=True, check=True,
    ).stdout  # fmt: skip
    history_big = [
        line for line in batch.splitlines()
        if line.startswith("blob ") and int(line.split()[1]) > LIMIT
    ]  # fmt: skip
    check(not history_big, "3b no blob over 5 MB in history", "; ".join(history_big) or "none")

    forbidden = [t for t in tracked if FORBIDDEN.search(t)]
    check(not forbidden, "4 no dataset files, weights, stage caches or .env tracked",
          ", ".join(forbidden) or "none")  # fmt: skip

    check((ROOT / "LICENSE").exists() and (ROOT / "NOTICE").exists(), "5a LICENSE and NOTICE")
    datasets_doc = (ROOT / "docs" / "datasets.md").read_text(encoding="utf-8")
    models_doc = (ROOT / "docs" / "models.md").read_text(encoding="utf-8")
    manifest = json.loads((ROOT / "evals/data/manifest.json").read_text(encoding="utf-8"))
    sources = {"ragtruth": "RAGTruth", "squad": "SQuAD"}
    missing = [n for n in manifest if not any(k in n and v in datasets_doc
                                              for k, v in sources.items())]  # fmt: skip
    sys.path.insert(0, str(ROOT / "backend" / "src"))
    from groundcheck.models import registry

    missing += [n for n, spec in registry.MODELS.items() if spec.repo not in models_doc]
    counted = f"{len(manifest)} datasets, {len(registry.MODELS)} models"
    check(not missing, "5b every dataset and model documented with its licence",
          ", ".join(missing) or counted)  # fmt: skip
    for label, pairs in (("Python", python_licences()), ("npm", npm_licences())):
        strong = [
            f"{n} ({lic})" for n, lic in pairs if COPYLEFT.search(lic) and not WEAK.search(lic)
        ]
        weak = [f"{n} ({lic})" for n, lic in pairs if WEAK.search(lic)]
        unknown = [n for n, lic in pairs if lic in ("UNKNOWN", "None", "")]
        check(not strong, f"5c {label} dependencies: no GPL/AGPL",
              ", ".join(strong) or f"{len(pairs)} packages")  # fmt: skip
        lines.append(f"     {label} weak copyleft (allowed, unmodified libraries): "
                     + (", ".join(weak) or "none"))  # fmt: skip
        lines.append(
            f"     {label} licence not stated in metadata: " + (", ".join(unknown) or "none")
        )
        top = Counter(lic for _, lic in pairs).most_common(6)
        lines.append(f"     {label} most common: " + ", ".join(f"{k} {v}" for k, v in top))

    dirty = run("git", "status", "--porcelain", "--untracked-files=no").stdout.strip()
    check(
        not dirty, "6 no uncommitted changes to tracked files", dirty.replace("\n", "; ") or "clean"
    )

    lines.append(f"PREPUSH_AUDIT={'PASS' if failures == 0 else 'FAIL'} ({failures} failure(s))")
    out = ROOT / "docs" / "progress" / "logs" / "prepush-audit.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))
    return 0 if failures == 0 else 7


if __name__ == "__main__":
    sys.exit(main())
