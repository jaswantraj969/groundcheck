from evals.metrics.bootstrap import grouped_bootstrap_mean


def test_constant_values_give_a_point_interval() -> None:
    assert grouped_bootstrap_mean([1.0] * 10, ["a"] * 5 + ["b"] * 5, b=200) == (1.0, 1.0)


def test_interval_contains_the_mean_and_is_deterministic() -> None:
    values = [1.0] * 30 + [0.0] * 30
    groups = [f"g{i % 12}" for i in range(60)]
    low, high = grouped_bootstrap_mean(values, groups, b=500, seed=1)
    assert low <= 0.5 <= high
    assert grouped_bootstrap_mean(values, groups, b=500, seed=1) == (low, high)


def test_grouping_widens_the_interval() -> None:
    # Same values, but perfectly clustered by group: the cluster bootstrap must be wider.
    values = [1.0] * 50 + [0.0] * 50
    clustered = ["a"] * 50 + ["b"] * 50
    spread = [f"g{i}" for i in range(100)]
    low_c, high_c = grouped_bootstrap_mean(values, clustered, b=500, seed=2)
    low_s, high_s = grouped_bootstrap_mean(values, spread, b=500, seed=2)
    assert (high_c - low_c) > (high_s - low_s)
