from __future__ import annotations

import pytest

from scripts.summarize_exploratory_reference_results import (
    exact_mcnemar_p_value,
    wilson_interval,
)


def test_wilson_interval_is_bounded_and_contains_observed_rate() -> None:
    interval = wilson_interval(15, 18)
    assert interval is not None
    lower, upper = interval
    assert 0 <= lower < 15 / 18 < upper <= 1


def test_exact_mcnemar_uses_only_discordant_pairs() -> None:
    assert exact_mcnemar_p_value(2, 1) == pytest.approx(1.0)
    assert exact_mcnemar_p_value(10, 0) == pytest.approx(0.001953125)
    assert exact_mcnemar_p_value(0, 0) is None
