import pytest

from groundcheck.ingest.parsers import UnsupportedDocument, parse, sniff


def minimal_pdf(text: str) -> bytes:
    """A one-page PDF with one line of Helvetica text, built by hand (valid xref offsets)."""
    stream = f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode()
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R "
        b"/Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for number, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{number} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n".encode()
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    )
    return bytes(out)


def test_type_is_decided_by_content_not_name() -> None:
    assert sniff(b"%PDF-1.4 ...") == "application/pdf"
    assert sniff(b"<!DOCTYPE html><html><body>x</body></html>") == "text/html"
    assert parse(b"# Title\n\nBody", filename="notes.txt").media_type == "text/markdown"
    with pytest.raises(UnsupportedDocument):
        sniff(b"\xff\xfe\x00binary")
    with pytest.raises(UnsupportedDocument):
        parse(b"MZ\x90\x00\x03\x00", filename="report.pdf")  # an executable named .pdf


def test_html_drops_scripts_and_splits_at_headings() -> None:
    html = (
        b"<html><head><title>t</title><script>steal()</script></head><body>"
        b"<p>Intro text.</p><h2>Setup</h2><p>Install it.</p><style>p{}</style>"
        b"<h2>Use</h2><ul><li>Run it.</li></ul></body></html>"
    )
    parsed = parse(html)
    assert [s.title for s in parsed.sections] == ["", "Setup", "Use"]
    assert "steal" not in " ".join(s.text for s in parsed.sections)
    assert parsed.sections[1].text == "Install it."


def test_markdown_sections() -> None:
    parsed = parse(b"Preamble.\n\n# One\n\nAlpha.\n\n## Two ##\n\nBeta.\n", filename="a.md")
    assert [(s.title, s.text) for s in parsed.sections] == [
        ("", "Preamble."),
        ("One", "Alpha."),
        ("Two", "Beta."),
    ]


def test_plain_text() -> None:
    parsed = parse(b"\xef\xbb\xbfjust text\r\nmore")
    assert parsed.media_type == "text/plain"
    assert parsed.sections[0].text == "just text\nmore"


def test_pdf_text_per_page() -> None:
    parsed = parse(minimal_pdf("Hello GroundCheck"))
    assert parsed.media_type == "application/pdf"
    assert parsed.sections[0].page == 1
    assert "Hello GroundCheck" in parsed.sections[0].text
    assert parsed.pages_without_text == []
