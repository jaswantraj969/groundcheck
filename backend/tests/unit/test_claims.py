from groundcheck.claims import split_claims, split_text


def test_sentences_and_semicolons() -> None:
    assert split_text("Paris is the capital. It is large; it has 2 million people.") == [
        "Paris is the capital.",
        "It is large",
        "it has 2 million people.",
    ]


def test_abbreviations_initials_and_decimals_do_not_split() -> None:
    assert split_text("The U.S. economy grew 2.5 percent. Growth slowed.") == [
        "The U.S. economy grew 2.5 percent.",
        "Growth slowed.",
    ]
    assert split_text("It was written by J. R. R. Tolkien in 1937.") == [
        "It was written by J. R. R. Tolkien in 1937."
    ]
    assert split_text("Some fruit, e.g. Apples, are red.") == ["Some fruit, e.g. Apples, are red."]


def test_empty_and_punctuation_only_pieces_are_dropped() -> None:
    assert split_text("   ") == []
    assert split_text("... ; !") == []


def test_citations_follow_their_claim() -> None:
    atoms = split_claims([("Oslo is cold. Rome is warm.", ["c1"]), ("Lima is dry.", ["c2", "c3"])])
    assert [(a.text, a.cited_chunk_ids, a.source_index) for a in atoms] == [
        ("Oslo is cold.", ("c1",), 0),
        ("Rome is warm.", ("c1",), 0),
        ("Lima is dry.", ("c2", "c3"), 1),
    ]


def test_known_limitation_single_letter_word_before_a_sentence_end() -> None:
    # A final one-letter word reads as an initial ("J."), so this does not split. Recorded in
    # docs/limitations.md; names with initials are more common in the evaluation data.
    assert split_text("They chose plan B. It worked.") == ["They chose plan B. It worked."]
