from evals.runners.results_tables import ci, drifted, pct, table, thr


def test_drift_is_target_outside_the_coverage_interval() -> None:
    assert drifted(0.10, {"coverage_ci95_by_article": [0.103, 0.157]})
    assert drifted(0.20, {"coverage_ci95_by_article": [0.153, 0.197]})
    assert not drifted(0.10, {"coverage_ci95_by_article": [0.079, 0.114]})
    assert not drifted(0.50, {"coverage_ci95_by_article": [0.50, 0.55]})


def test_formatting() -> None:
    assert pct(0.1355) == "13.6%"
    assert pct(None) == "n/a"
    assert ci([0.1, 0.25]) == "[10.0, 25.0]"
    assert thr("inf") == "inf"
    assert thr(None) == "none"
    assert table(["a", "b"], [["1", "2"]]) == ["| a | b |", "|---|---|", "| 1 | 2 |", ""]
