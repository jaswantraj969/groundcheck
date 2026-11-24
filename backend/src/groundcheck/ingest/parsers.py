"""Parse uploaded bytes into sections. The type is decided by content, not by the file name.

- PDF (starts with %PDF-): one section per page, text from pypdfium2. Pages with no text layer
  are reported in `pages_without_text`; OCR is not run (docs/limitations.md).
- HTML (a <html or <!doctype html tag near the start): script, style and template content is
  dropped; headings start new sections.
- Otherwise the bytes must decode as UTF-8 text. Markdown (by name or by heading lines) is split
  at ATX headings; plain text is one section.
Anything else raises UnsupportedDocument.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

from groundcheck.ingest.chunking import Section


class UnsupportedDocument(ValueError):
    """The bytes are not a supported document type."""


@dataclass
class Parsed:
    media_type: str
    sections: list[Section]
    pages_without_text: list[int] = field(default_factory=list)


_HTML_START = re.compile(rb"^\s*(<!--.*?-->\s*)*<(!doctype\s+html|html)[\s>]", re.I | re.S)
_MD_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$", re.M)


def sniff(data: bytes) -> str:
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    head = data[:2048].lstrip(b"\xef\xbb\xbf")
    if _HTML_START.match(head):
        return "text/html"
    try:
        data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise UnsupportedDocument("not PDF, HTML or UTF-8 text") from exc
    if b"\x00" in data:
        raise UnsupportedDocument("binary content")
    return "text/plain"


def parse_pdf(data: bytes) -> Parsed:
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(data)
    sections: list[Section] = []
    empty: list[int] = []
    try:
        for index in range(len(pdf)):
            page = pdf[index]
            textpage = page.get_textpage()
            content = textpage.get_text_range().replace("\r\n", "\n")
            textpage.close()
            page.close()
            if content.strip():
                sections.append(Section(text=content, title=f"Page {index + 1}", page=index + 1))
            else:
                empty.append(index + 1)
    finally:
        pdf.close()
    return Parsed("application/pdf", sections, empty)


class _HtmlText(HTMLParser):
    SKIP = frozenset({"script", "style", "template", "noscript", "head"})
    BLOCK = frozenset({"p", "div", "li", "br", "tr", "section", "article", "pre", "blockquote"})
    HEADINGS = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.sections: list[tuple[str, list[str]]] = [("", [])]
        self.skip_depth = 0
        self.heading: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.SKIP:
            self.skip_depth += 1
        elif tag in self.HEADINGS:
            self.heading = []
        elif tag in self.BLOCK:
            self.sections[-1][1].append("\n\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.SKIP and self.skip_depth:
            self.skip_depth -= 1
        elif tag in self.HEADINGS and self.heading is not None:
            title = " ".join("".join(self.heading).split())
            self.sections.append((title, []))
            self.heading = None
        elif tag in self.BLOCK:
            self.sections[-1][1].append("\n\n")

    def handle_data(self, data: str) -> None:
        if self.skip_depth:
            return
        if self.heading is not None:
            self.heading.append(data)
        else:
            self.sections[-1][1].append(data)


def _tidy(text: str) -> str:
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def parse_html(data: bytes) -> Parsed:
    parser = _HtmlText()
    parser.feed(data.decode("utf-8", errors="replace"))
    parser.close()
    sections = [
        Section(text=_tidy("".join(parts)), title=title)
        for title, parts in parser.sections
        if _tidy("".join(parts))
    ]
    return Parsed("text/html", sections)


def parse_markdown(text: str) -> Parsed:
    sections: list[Section] = []
    matches = list(_MD_HEADING.finditer(text))
    if not matches or matches[0].start() > 0:
        first = text[: matches[0].start()] if matches else text
        if first.strip():
            sections.append(Section(text=first.strip(), title=""))
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        body = text[m.end() : end].strip()
        if body:
            sections.append(Section(text=body, title=m.group(2).strip()))
    return Parsed("text/markdown", sections)


def parse(data: bytes, filename: str = "") -> Parsed:
    kind = sniff(data)
    if kind == "application/pdf":
        return parse_pdf(data)
    if kind == "text/html":
        return parse_html(data)
    text = data.decode("utf-8").lstrip("﻿").replace("\r\n", "\n")
    if filename.lower().endswith((".md", ".markdown")) or _MD_HEADING.search(text):
        return parse_markdown(text)
    return Parsed("text/plain", [Section(text=text.strip())] if text.strip() else [])
