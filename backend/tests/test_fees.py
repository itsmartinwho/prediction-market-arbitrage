"""Fees worked out by hand: rate x contracts x price x (1 - price)."""
import pytest

from app.core.fees import KALSHI_TAKER_RATE, fee_for


def test_polymarket_rounds_up_to_five_decimals():
    # 0.04 x 7 x 0.33 x 0.67 = 0.061908 -> 0.06191
    assert fee_for("polymarket", 0.04, [(0.33, 7)]) == pytest.approx(0.06191, abs=1e-12)


def test_polymarket_does_not_round_an_exact_amount_up():
    # 0.05 x 100 x 0.5 x 0.5 = 1.25
    assert fee_for("polymarket", 0.05, [(0.5, 100)]) == pytest.approx(1.25, abs=1e-12)


def test_fees_of_several_levels_are_added_before_rounding():
    # 0.04x10x0.2x0.8 = 0.064; 0.04x5x0.3x0.7 = 0.042; total 0.106
    assert fee_for("polymarket", 0.04, [(0.2, 10), (0.3, 5)]) == pytest.approx(0.106, abs=1e-12)


def test_kalshi_rounds_the_amount_paid_up_to_a_hundredth_of_a_cent():
    # cost 3 x 0.33 = 0.99; fee 0.07x3x0.33x0.67 = 0.046431; paid 1.036431 -> 1.0365
    assert fee_for("kalshi", KALSHI_TAKER_RATE, [(0.33, 3)]) == pytest.approx(1.0365 - 0.99, abs=1e-12)


def test_kalshi_whole_amounts_stay():
    # 0.07 x 100 x 0.55 x 0.45 = 1.7325
    assert fee_for("kalshi", 0.07, [(0.55, 100)]) == pytest.approx(1.7325, abs=1e-12)


@pytest.mark.parametrize("venue", ["polymarket", "kalshi"])
def test_no_rate_no_fee(venue):
    assert fee_for(venue, 0.0, [(0.33, 3)]) == 0.0
