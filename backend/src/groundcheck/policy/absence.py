"""Absence statements (ADR-0012 section 4a): a claim that only says the information is missing.

A draft whose every claim is an absence statement counts as an empty draft, so the system
abstains. The final evaluation (evals/selective.py) and the application use this one definition.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

_ABSENCE = re.compile(
    r"no (information|mention|details?|data|answer|evidence)"
    r"|not (mentioned|provided|stated|specified|given|included|available|discussed|found"
    r"|contain(ed)?)"
    r"|(does|do|did)(n't| not) (say|mention|provide|specify|state|contain|include|give|answer)"
    r"|(cannot|can't|unable to) (be )?(determine|determined|answer|answered|find|found|tell)"
    r"|there (is|are) no (information|mention|data|evidence|answer)"
    r"|unanswerable",
    re.IGNORECASE,
)
_SOURCE = re.compile(r"\b(passages?|text|context|documents?|sources?|provided|given)\b", re.I)
ABSENCE_MAX_WORDS = 6


def is_absence_statement(claim: str) -> bool:
    """True when the claim says the information is missing: it matches the absence pattern and
    either mentions the source or has at most ABSENCE_MAX_WORDS words."""
    if not _ABSENCE.search(claim):
        return False
    return bool(_SOURCE.search(claim)) or len(claim.split()) <= ABSENCE_MAX_WORDS


def is_absence_only(claims: Sequence[str]) -> bool:
    """A draft whose every claim is an absence statement counts as an empty draft."""
    return bool(claims) and all(is_absence_statement(c) for c in claims)
