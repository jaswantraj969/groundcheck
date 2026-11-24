"""Paragraph-aware chunking with stable IDs and character offsets.

Input is a list of sections (title, text, page). Paragraphs are runs of text separated by blank
lines. Chunks are built greedily from whole paragraphs up to `max_words`; a paragraph longer
than that is split at sentence ends, and a single sentence longer than that is split at word
boundaries. Chunks never cross a section boundary.

Each chunk records [start, end) character offsets into its section text, so a citation can be
shown in place. The chunk id is derived from the document hash, the section index and the
offsets, so re-ingesting the same document gives the same ids.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

CHUNKER_VERSION = "1"
_BLANK_LINE = re.compile(r"\n[ \t\r\f\v]*\n\s*")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\"'(\[])")
_WORD = re.compile(r"\S+")


@dataclass(frozen=True)
class Section:
    text: str
    title: str = ""
    page: int | None = None


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    ordinal: int
    section_index: int
    section_title: str
    page: int | None
    start: int
    end: int
    text: str


def _paragraph_spans(text: str) -> list[tuple[int, int]]:
    """Non-blank runs between blank lines, with surrounding whitespace trimmed."""
    spans: list[tuple[int, int]] = []
    cursor = 0
    for m in [*_BLANK_LINE.finditer(text), None]:
        end = m.start() if m else len(text)
        piece = text[cursor:end]
        stripped = piece.strip()
        if stripped:
            start = cursor + piece.index(stripped)
            spans.append((start, start + len(stripped)))
        if m:
            cursor = m.end()
    return spans


def _sentence_spans(text: str, start: int, end: int) -> list[tuple[int, int]]:
    spans: list[tuple[int, int]] = []
    cursor = start
    for m in _SENTENCE_END.finditer(text, start, end):
        spans.append((cursor, m.start()))
        cursor = m.end()
    spans.append((cursor, end))
    return [(a, b) for a, b in spans if b > a]


def _word_count(text: str, start: int, end: int) -> int:
    return len(_WORD.findall(text, start, end))


def _split_long(text: str, start: int, end: int, max_words: int) -> list[tuple[int, int]]:
    """Split one span into pieces of at most max_words, at sentence ends, else at words."""
    pieces: list[tuple[int, int]] = []
    for s_start, s_end in _sentence_spans(text, start, end):
        if _word_count(text, s_start, s_end) <= max_words:
            pieces.append((s_start, s_end))
            continue
        words = [(m.start(), m.end()) for m in _WORD.finditer(text, s_start, s_end)]
        for i in range(0, len(words), max_words):
            group = words[i : i + max_words]
            pieces.append((group[0][0], group[-1][1]))
    # Merge consecutive sentence pieces back up to max_words.
    merged: list[tuple[int, int]] = []
    for piece in pieces:
        if merged:
            a, _ = merged[-1]
            if _word_count(text, a, piece[1]) <= max_words:
                merged[-1] = (a, piece[1])
                continue
        merged.append(piece)
    return merged


def chunk_sections(
    sections: list[Section], document_sha256: str, max_words: int = 200
) -> list[Chunk]:
    chunks: list[Chunk] = []
    for index, section in enumerate(sections):
        text = section.text
        units: list[tuple[int, int]] = []
        for p_start, p_end in _paragraph_spans(text):
            if _word_count(text, p_start, p_end) > max_words:
                units.extend(_split_long(text, p_start, p_end, max_words))
            else:
                units.append((p_start, p_end))
        current: tuple[int, int] | None = None
        groups: list[tuple[int, int]] = []
        for unit in units:
            if current is not None and _word_count(text, current[0], unit[1]) <= max_words:
                current = (current[0], unit[1])
            else:
                if current is not None:
                    groups.append(current)
                current = unit
        if current is not None:
            groups.append(current)
        for start, end in groups:
            raw = f"{document_sha256}:{CHUNKER_VERSION}:{index}:{start}:{end}"
            chunk_id = hashlib.sha256(raw.encode()).hexdigest()[:24]
            chunks.append(
                Chunk(
                    chunk_id=chunk_id,
                    ordinal=len(chunks),
                    section_index=index,
                    section_title=section.title,
                    page=section.page,
                    start=start,
                    end=end,
                    text=text[start:end],
                )
            )
    return chunks
