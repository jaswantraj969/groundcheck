from groundcheck.demo import DEMO_OPERATING_POINT
from groundcheck.policy.operating import DEFAULT_LEVEL, LEVELS, point


def test_demo_uses_a_frozen_point_and_the_product_default_stays_20_percent() -> None:
    assert DEMO_OPERATING_POINT in LEVELS
    assert DEMO_OPERATING_POINT == "0.5"
    assert DEFAULT_LEVEL == "0.2"
    assert (
        point(DEMO_OPERATING_POINT)
        .statement()
        .startswith("54.0% answered, 42.9% of those wrong \N{EM DASH} measured on SQuAD 2.0 test")
    )
