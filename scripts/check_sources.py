"""Re-fetch every cited paper page and licence source; log HTTP status and page title or licence.

Usage: backend/.venv/Scripts/python.exe scripts/check_sources.py
Writes docs/progress/logs/sources-check.txt. Network only; reads no dataset.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "progress" / "logs" / "sources-check.txt"

PAPERS = [
    "https://arxiv.org/abs/2402.10978",
    "https://arxiv.org/abs/2110.01052",
    "https://arxiv.org/abs/2208.02814",
    "https://arxiv.org/abs/2306.10193",
    "https://aclanthology.org/2020.acl-main.503/",
    "https://arxiv.org/abs/2405.01563",
    "https://arxiv.org/abs/2406.09714",
    "https://aclanthology.org/2024.naacl-long.210/",
    "https://arxiv.org/abs/2402.03181",
    "https://aclanthology.org/2023.emnlp-main.741/",
    "https://aclanthology.org/2023.emnlp-main.557/",
    "https://aclanthology.org/2024.acl-long.585/",
    "https://arxiv.org/abs/2502.17125",
    "https://arxiv.org/abs/2506.20978",
    "https://openreview.net/forum?id=BYVo4s8AcE",
    "https://arxiv.org/abs/2603.16817",
    "https://arxiv.org/abs/2609.38222",
    "https://arxiv.org/abs/2610.34872",
    "https://proceedings.mlr.press/v306/jiang26f.html",
    "https://arxiv.org/abs/2512.15068",
    "https://arxiv.org/abs/2605.20084",
    "https://arxiv.org/abs/2608.17994",
    "https://arxiv.org/abs/2510.10193",
    "https://arxiv.org/abs/2607.08456",
    "https://arxiv.org/abs/2509.07475",
    "https://arxiv.org/abs/2511.17908",
]

HF_MODELS = [
    "vectara/hallucination_evaluation_model",
    "KRLabsOrg/tinylettuce-ettin-17m-en",
    "KRLabsOrg/tinylettuce-ettin-32m-en",
    "KRLabsOrg/tinylettuce-ettin-68m-en",
    "KRLabsOrg/lettucedect-base-modernbert-en-v1",
    "cross-encoder/nli-deberta-v3-xsmall",
    "cross-encoder/nli-deberta-v3-small",
    "BAAI/bge-small-en-v1.5",
    "cross-encoder/ms-marco-MiniLM-L6-v2",
]

LICENCE_FILES = {
    "RAGTruth LICENSE": "https://raw.githubusercontent.com/ParticleMedia/RAGTruth/main/LICENSE",
    "LettuceDetect LICENSE": "https://raw.githubusercontent.com/KRLabsOrg/LettuceDetect/main/LICENSE",
    "Llama 3.2 LICENSE": "https://raw.githubusercontent.com/meta-llama/llama-models/main/models/llama3_2/LICENSE",
    "kubernetes/website LICENSE": "https://raw.githubusercontent.com/kubernetes/website/main/LICENSE",
}

PAGE_STATEMENTS = {
    "SQuAD 2.0 site": ("https://rajpurkar.github.io/SQuAD-explorer/", r"CC BY-SA 4\.0"),
}


def title_of(html: str) -> str:
    match = re.search(r"<title>(.*?)</title>", html, flags=re.S | re.I)
    return re.sub(r"\s+", " ", match.group(1)).strip() if match else "(no title)"


def main() -> int:
    lines = [f"checked_utc={datetime.now(UTC).isoformat(timespec='seconds')}"]
    failures = 0
    unverified = 0
    with httpx.Client(
        follow_redirects=True, timeout=60, headers={"User-Agent": "source-check"}
    ) as c:
        lines.append("--- papers (status, final url, title)")
        for url in PAPERS:
            try:
                r = c.get(url)
                title = title_of(r.text)
                blocked = "verifying your browser" in title.lower()
                mark = " | UNVERIFIED: bot check, no content" if blocked else ""
                lines.append(f"{r.status_code} {r.url} | {title}{mark}")
                failures += r.status_code != 200
                unverified += blocked
            except httpx.HTTPError as exc:
                lines.append(f"ERROR {url} | {exc!r}")
                failures += 1
        lines.append("--- Hugging Face models (id, sha, lastModified, cardData.license, gated)")
        for model in HF_MODELS:
            try:
                info = c.get(f"https://huggingface.co/api/models/{model}").json()
                card = info.get("cardData") or {}
                lines.append(
                    f"{model} sha={info.get('sha')} modified={info.get('lastModified')} "
                    f"license={card.get('license')} gated={info.get('gated')}"
                )
            except (httpx.HTTPError, json.JSONDecodeError) as exc:
                lines.append(f"ERROR {model} | {exc!r}")
                failures += 1
        lines.append("--- licence files (first non-empty line)")
        for name, url in LICENCE_FILES.items():
            try:
                r = c.get(url)
                first = next((ln.strip() for ln in r.text.splitlines() if ln.strip()), "")
                lines.append(f"{name}: {r.status_code} | {first}")
                failures += r.status_code != 200
            except httpx.HTTPError as exc:
                lines.append(f"ERROR {name} | {exc!r}")
                failures += 1
        lines.append("--- licence statements on pages")
        for name, (url, pattern) in PAGE_STATEMENTS.items():
            try:
                r = c.get(url)
                found = bool(re.search(pattern, r.text))
                lines.append(f"{name}: {r.status_code} statement_found={found}")
                failures += not found
            except httpx.HTTPError as exc:
                lines.append(f"ERROR {name} | {exc!r}")
                failures += 1
    lines.append(f"FAILURES={failures} UNVERIFIED={unverified}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())
