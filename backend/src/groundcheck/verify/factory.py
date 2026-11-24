"""Build a verifier by its short id (V1, V2, V3-17m, V3-32m, V3-68m)."""

from __future__ import annotations

from groundcheck.verify.base import Verifier

VERIFIER_IDS = ("V1", "V2", "V3-17m", "V3-32m", "V3-68m")


def make_verifier(verifier_id: str, threads: int | None = None) -> Verifier:
    if verifier_id == "V1":
        from groundcheck.verify.nli import NliVerifier

        return NliVerifier(threads=threads)
    if verifier_id == "V2":
        from groundcheck.verify.hhem import HhemVerifier

        return HhemVerifier(threads=threads)
    if verifier_id.startswith("V3-"):
        from groundcheck.verify.lettuce import LettuceVerifier

        return LettuceVerifier(size=verifier_id.removeprefix("V3-"), threads=threads)
    raise ValueError(f"unknown verifier {verifier_id!r}; known: {VERIFIER_IDS}")
