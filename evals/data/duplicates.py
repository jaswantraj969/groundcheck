"""Cross-split duplicate checks, run before any test read.

Exact duplicates: same normalised-text hash in two splits. Near-duplicates: word 5-gram Jaccard
at or above a threshold, found with a MinHash-free inverted index on shingles (the sets here are
small enough that an exact candidate search is affordable).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from itertools import combinations

from evals.data.normalise import shingle_jaccard, shingles, text_hash


@dataclass(frozen=True)
class DuplicatePair:
    split_a: str
    id_a: str
    split_b: str
    id_b: str
    kind: str  # "exact" or "near"
    jaccard: float


def cross_split_duplicates(
    splits: Mapping[str, Mapping[str, str]], near_threshold: float = 0.8, size: int = 5
) -> list[DuplicatePair]:
    """`splits` maps split name -> {item id -> text}. Returns pairs that cross splits."""
    found: list[DuplicatePair] = []
    by_hash: dict[str, list[tuple[str, str]]] = defaultdict(list)
    index: dict[str, set[tuple[str, str]]] = defaultdict(set)
    texts: dict[tuple[str, str], str] = {}
    for split, items in splits.items():
        for item_id, text in items.items():
            by_hash[text_hash(text)].append((split, item_id))
            texts[(split, item_id)] = text
            for shingle in shingles(text, size):
                index[shingle].add((split, item_id))

    exact: set[frozenset[tuple[str, str]]] = set()
    for members in by_hash.values():
        for a, b in combinations(members, 2):
            if a[0] != b[0]:
                exact.add(frozenset((a, b)))
                found.append(DuplicatePair(a[0], a[1], b[0], b[1], "exact", 1.0))

    candidates: set[frozenset[tuple[str, str]]] = set()
    for holders in index.values():
        if len(holders) > 200:  # very common shingle; it alone cannot decide a match
            continue
        splits_here = {m[0] for m in holders}
        if len(splits_here) < 2:
            continue
        for a, b in combinations(sorted(holders), 2):
            if a[0] != b[0]:
                candidates.add(frozenset((a, b)))
    for pair in candidates - exact:
        a, b = sorted(pair)
        score = shingle_jaccard(texts[a], texts[b], size)
        if score >= near_threshold:
            found.append(DuplicatePair(a[0], a[1], b[0], b[1], "near", round(score, 4)))
    return sorted(found, key=lambda p: (p.kind, p.split_a, p.id_a, p.split_b, p.id_b))
