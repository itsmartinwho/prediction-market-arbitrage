"""The page prices baskets by itself for the visitor's own amount. The cases
written here hold it to the same answers: frontend/tests/lib.test.mjs reads them.

    UPDATE_CASES=1 python -m pytest tests/test_shared_prices.py   # after a change
"""
import json
import os
import random
from pathlib import Path

from app.core.model import Basket, Book, Event, Leg, Market, Slot
from app.core.price import _at, price
from app.core.shapes import quote_to_dict

CASES = Path(__file__).resolve().parents[2] / "frontend" / "tests" / "price-cases.json"
RATES = {"polymarket": (0.0, 0.01, 0.04), "kalshi": (0.07, 0.035)}


def _book(rng: random.Random, near: float, whole: bool) -> Book:
    asks, p = [], near
    for _ in range(rng.randint(1, 5)):
        p = round(p + rng.choice((0.001, 0.01, 0.02)), 3)
        if p >= 0.99:
            break
        asks.append((p, float(rng.randint(3, 400)) if whole else round(rng.uniform(3, 400), 2)))
    return Book(asks, [], 1_000.0)


def _case(rng: random.Random) -> dict:
    kind = rng.choice(("pair", "order", "every", "against"))
    n = 2 if kind in ("pair", "order") else rng.randint(2, 5)
    total = (n - 1 if kind == "against" else 1) - rng.uniform(0.01, 0.12)
    slots, books = [], {}
    for i in range(n):
        legs = []
        for venue in ("polymarket", "kalshi")[: rng.randint(1, 2)]:
            market = Market(venue, f"{i}", f"{venue}-{i}", f"Leg {i}", "Q", None, None, rng.choice(RATES[venue]))
            legs.append(Leg(market, "yes", Event(venue, "e", "E", "https://example.test", "c", [market])))
            books[market.key] = _book(rng, max(0.002, min(0.97, total / n + rng.uniform(-0.01, 0.02))), rng.random() < 0.5)
        slots.append(Slot(f"Leg {i}", legs))
    basket = Basket("x", kind, "X", slots, ends=None)
    best = price(basket, books)
    if best is None:
        return {}
    offers = [[(leg, books[leg.market.key].offers(leg.side)) for leg in slot.legs] for slot in slots]
    sizes = {}
    for size in (5, 17, best.size):
        quote = _at(basket, offers, size, 0.0)
        # the page gets the offers up to the best size, and one level more
        if quote and size <= best.size:
            sizes[str(int(size))] = [round(quote.cost, 6), round(quote.fees, 6), round(quote.profit, 6)]
    return {"basket": quote_to_dict(best, books, 1_000.0), "best": round(best.profit, 6), "sizes": sizes}


def cases() -> list:
    rng = random.Random(21)
    made = [c for c in (_case(rng) for _ in range(90)) if c]
    return made[:60]


def test_the_page_is_checked_against_todays_arithmetic():
    now = cases()
    assert sum(1 for c in now if c["best"] > 0) >= 25
    if os.environ.get("UPDATE_CASES"):
        CASES.parent.mkdir(exist_ok=True)
        CASES.write_text(json.dumps(now, separators=(",", ":")) + "\n")
    assert json.loads(CASES.read_text()) == json.loads(json.dumps(now))
