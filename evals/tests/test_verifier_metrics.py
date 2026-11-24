import pytest

from evals.metrics.verifier import all_metrics, brier, detection, ece, roc_auc


def test_detection_known_counts() -> None:
    # support < 0.5 predicts "hallucinated".
    result = detection([0.1, 0.2, 0.9, 0.8, 0.3], [True, False, True, False, True])
    assert (result["tp"], result["fp"], result["fn"]) == (2, 1, 1)
    assert result["precision"] == pytest.approx(2 / 3)
    assert result["recall"] == pytest.approx(2 / 3)
    assert result["f1"] == pytest.approx(2 / 3)


def test_auc_perfect_inverse_and_ties() -> None:
    assert roc_auc([0.1, 0.2, 0.8, 0.9], [True, True, False, False]) == 1.0
    assert roc_auc([0.8, 0.9, 0.1, 0.2], [True, True, False, False]) == 0.0
    assert roc_auc([0.5, 0.5], [True, False]) == 0.5
    assert roc_auc([0.5, 0.6], [True, True]) is None


def test_brier_and_ece_known_values() -> None:
    # supported labels are 1 - hallucinated: [1, 0].
    assert brier([1.0, 0.0], [False, True]) == 0.0
    assert brier([0.5, 0.5], [False, True]) == 0.25
    # Two items in bin [0.7, 0.8): mean support 0.75, share supported 0.5 -> ECE 0.25.
    assert ece([0.7, 0.8 - 1e-9], [False, True]) == pytest.approx(0.25)
    # Support 1.0 falls in the last bin, not a bin of its own.
    assert ece([1.0], [False]) == 0.0


def test_all_metrics_shape() -> None:
    result = all_metrics([0.2, 0.9], [True, False])
    assert result["n"] == 2 and result["hallucinated"] == 1 and result["roc_auc"] == 1.0
