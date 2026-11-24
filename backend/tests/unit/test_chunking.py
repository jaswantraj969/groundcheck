from groundcheck.ingest.chunking import Section, chunk_sections


def test_offsets_point_at_the_chunk_text() -> None:
    text = "First paragraph here.\n\nSecond one is here.\n\n\nThird."
    chunks = chunk_sections([Section(text)], "abc", max_words=4)
    assert [c.text for c in chunks] == ["First paragraph here.", "Second one is here.", "Third."]
    for c in chunks:
        assert text[c.start : c.end] == c.text


def test_short_paragraphs_are_packed_up_to_the_limit() -> None:
    text = "a b.\n\nc d.\n\ne f g h i j."
    chunks = chunk_sections([Section(text)], "abc", max_words=4)
    # The last paragraph has 6 words, over the limit, so it is split at a word boundary.
    assert [c.text for c in chunks] == ["a b.\n\nc d.", "e f g h", "i j."]


def test_long_paragraph_split_at_sentences_then_words() -> None:
    sentence = " ".join(["word"] * 7) + "."
    text = f"{sentence} {sentence} Short one."
    chunks = chunk_sections([Section(text)], "abc", max_words=5)
    assert all(len(c.text.split()) <= 5 for c in chunks)
    joined = " ".join(c.text for c in chunks)
    assert joined.split() == text.split()


def test_ids_are_stable_and_depend_on_document() -> None:
    sections = [Section("One.\n\nTwo.", title="A"), Section("Three.", title="B", page=2)]
    a = chunk_sections(sections, "doc1")
    b = chunk_sections(sections, "doc1")
    c = chunk_sections(sections, "doc2")
    assert [x.chunk_id for x in a] == [x.chunk_id for x in b]
    assert {x.chunk_id for x in a}.isdisjoint({x.chunk_id for x in c})
    assert a[-1].section_title == "B" and a[-1].page == 2
    assert len({x.chunk_id for x in a}) == len(a)


def test_chunks_never_cross_sections() -> None:
    chunks = chunk_sections([Section("a b"), Section("c d")], "x", max_words=100)
    assert [c.text for c in chunks] == ["a b", "c d"]


def test_empty_input() -> None:
    assert chunk_sections([Section("   \n\n  ")], "x") == []
