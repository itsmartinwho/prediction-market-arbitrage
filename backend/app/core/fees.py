"""What each exchange charges to take an order, from its own fee schedule.

Both use the same curve: rate x contracts x price x (1 - price).

- Polymarket: the rate is on every market (`feeSchedule.rate`), 0 to 0.05.
  https://docs.polymarket.com/trading/fees
- Kalshi: 0.07 times the series multiplier (1 unless the series says so).
  https://kalshi.com/docs/kalshi-fee-schedule.pdf, 7 July 2026. The fee is
  rounded up so that the amount paid is a whole hundredth of a cent.

Neither charges a fee when a market settles.
"""
from __future__ import annotations

import math
from typing import Iterable, Tuple

from app.core.model import KALSHI, Venue

KALSHI_TAKER_RATE = 0.07


def fee_for(venue: Venue, rate: float, fills: Iterable[Tuple[float, float]]) -> float:
    """Dollars charged for buying `fills`, a list of (price, contracts)."""
    fills = list(fills)
    raw = sum(rate * size * price * (1 - price) for price, size in fills)
    if raw <= 0:
        return 0.0
    if venue == KALSHI:
        cost = sum(price * size for price, size in fills)
        total = math.ceil((cost + raw) * 10_000 - 1e-6) / 10_000
        return total - cost
    return math.ceil(raw * 100_000 - 1e-6) / 100_000
