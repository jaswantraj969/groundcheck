import math

from groundcheck.verify.answerability import best_span_minus_null, hypothesis, sigmoid


def test_hypothesis_template() -> None:
    assert (
        hypothesis(" Where is the tower? ", " It is in Paris. ")
        == 'The answer to the question "Where is the tower?" is: It is in Paris.'
    )


def test_best_span_minus_null_known_values() -> None:
    # Positions: 0 = <s> (null), 1-2 question, 3-6 context.
    start = [1.0, 9.0, 9.0, 0.5, 4.0, 0.0, 0.0]
    end = [1.0, 9.0, 9.0, 0.0, 0.0, 3.0, 0.0]
    context = [3, 4, 5, 6]
    # Best context span: start 4 (4.0) + end 5 (3.0) = 7.0; null = 2.0; question tokens ignored.
    assert best_span_minus_null(start, end, context, max_len=30) == 5.0
    # With a maximum length of 1 token, only start == end spans count: best 4.0 + 0.0 at 4.
    assert best_span_minus_null(start, end, context, max_len=1) == 2.0
    # Ends before starts are not allowed.
    assert best_span_minus_null([0, 0, 5], [0, 5, 0], [1, 2], max_len=30) == 5.0


def test_sigmoid_is_stable() -> None:
    assert sigmoid(0.0) == 0.5
    assert sigmoid(800.0) == 1.0
    assert sigmoid(-800.0) == 0.0
    assert math.isclose(sigmoid(2.0) + sigmoid(-2.0), 1.0)


def test_best_span_returns_positions() -> None:
    from groundcheck.verify.answerability import best_span

    start = [1.0, 9.0, 9.0, 0.5, 4.0, 0.0, 0.0]
    end = [1.0, 9.0, 9.0, 0.0, 0.0, 3.0, 0.0]
    assert best_span(start, end, [3, 4, 5, 6], max_len=30) == (5.0, 4, 5)
