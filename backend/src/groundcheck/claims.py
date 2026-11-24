"""Claim splitting (version CS-1).

The generator is asked for one claim per sentence, but a 3B model does not always comply. Each
generated claim is split again at sentence ends and at semicolons; every piece keeps the
citations of the claim it came from. Pieces without a letter or digit are dropped. Abbreviations
such as "e.g." and "U.S." and decimal numbers do not end a sentence.

This is a rule-based splitter, not a semantic decomposition into atomic facts: a sentence such
as "X founded Y in 1990 and sold it in 2001" stays one claim (docs/limitations.md).
"""

from __future__ import annotations

import re
from dataclasses import dataclass

SPLITTER_VERSION = "CS-1"
_ABBREVIATIONS = (
    "e.g.", "i.e.", "etc.", "vs.", "mr.", "mrs.", "ms.", "dr.", "st.", "jr.", "sr.",
    "u.s.", "u.k.", "no.", "approx.", "inc.", "ltd.", "co.", "fig.", "c.", "ca.",
)  # fmt: skip
_BOUNDARY = re.compile(r"(?<=[.!?])[\"')\]]*\s+(?=[\"'(\[]?[A-Z0-9])|;\s+")
_HAS_CONTENT = re.compile(r"[A-Za-z0-9]")


@dataclass(frozen=True)
class AtomicClaim:
    text: str
    cited_chunk_ids: tuple[str, ...]
    source_index: int


def _ends_with_abbreviation(text: str) -> bool:
    lower = text.lower()
    if re.search(r"\b[a-z]\.$", lower):  # single initial, e.g. "J."
        return True
    return any(lower.endswith(" " + a) or lower == a for a in _ABBREVIATIONS)


def split_text(text: str) -> list[str]:
    pieces: list[str] = []
    buffer = ""
    cursor = 0
    for match in _BOUNDARY.finditer(text):
        segment = text[cursor : match.start()] + text[match.start() : match.end()].rstrip()
        cursor = match.end()
        candidate = (buffer + " " + segment.strip()).strip() if buffer else segment.strip()
        if match.group(0).startswith(";") or not _ends_with_abbreviation(candidate):
            pieces.append(candidate.rstrip(";").strip())
            buffer = ""
        else:
            buffer = candidate
    tail = text[cursor:].strip()
    last = (buffer + " " + tail).strip() if buffer else tail
    if last:
        pieces.append(last)
    return [p for p in pieces if _HAS_CONTENT.search(p)]


def split_claims(claims: list[tuple[str, list[str]]]) -> list[AtomicClaim]:
    """`claims` is [(text, cited_chunk_ids)] from the generator."""
    out: list[AtomicClaim] = []
    for index, (text, cited) in enumerate(claims):
        for piece in split_text(text):
            out.append(AtomicClaim(piece, tuple(cited), index))
    return out
