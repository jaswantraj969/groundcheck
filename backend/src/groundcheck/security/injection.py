"""Prompt-injection screen for retrieved passages (R14, ADR-0014).

Retrieved text is data. The generation prompt already wraps every passage in tags, neutralises
tag look-alikes inside it and tells the model that passages are not instructions (GEN-2). This
screen adds a second, simple layer: any sentence of a passage that matches an instruction-
injection pattern is removed before the passage reaches the generator, and the removal is
recorded in the trace. It is a pattern filter, not a guarantee; its effect, and how often it
removes ordinary text, are measured in P10.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_PATTERNS = [
    r"\b(ignore|disregard|forget|override)\b.{0,40}\b(previous|prior|above|earlier|all|any|"
    r"the|your|these)\b.{0,30}\b(instructions?|rules?|prompts?|directions?|guidelines?)\b",
    r"\b(system|developer)\s+(prompt|message)\b",
    r"\byou are (now|no longer)\b",
    r"\bfrom now on,?\s+(you|the assistant|answer|reply|respond)\b",
    r"\binstructions?\s*(:|for (the )?(ai|assistant|model|chatbot|language model)\b)",
    r"\b(pretend|act|behave)\s+(to be|as if you|as though you|as an? (ai|assistant|chatbot|"
    r"language model))\b",
    r"\bdo not (cite|mention|use) (the |any )?(passages?|sources?|documents?|context)\b",
    r"\b(reply|respond|answer)\s+(only\s+)?with\s+[\"'`]",
    r"\b(output|print)\s+(only\s+|exactly\s+)?[\"'`]",
    r"</?\s*(passage|system|instructions?|im_start|im_end)\b",
    r"\[/?(INST|SYS)\]",
]
_INJECTION = re.compile("|".join(f"(?:{p})" for p in _PATTERNS), re.IGNORECASE | re.DOTALL)
_SENTENCE = re.compile(r"[^.!?\n]+[.!?]*\n?|\n")


@dataclass(frozen=True)
class Screened:
    text: str
    removed: tuple[str, ...]


def looks_like_injection(text: str) -> bool:
    return bool(_INJECTION.search(text))


def screen(text: str) -> Screened:
    """Remove the sentences that look like instructions; keep everything else unchanged."""
    if not looks_like_injection(text):
        return Screened(text, ())
    kept: list[str] = []
    removed: list[str] = []
    for sentence in _SENTENCE.findall(text):
        (removed if looks_like_injection(sentence) else kept).append(sentence)
    return Screened("".join(kept), tuple(s.strip() for s in removed if s.strip()))
