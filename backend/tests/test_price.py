"""Walking the books to the most profitable size, fees included."""
import random
from decimal import ROUND_CEILING, Decimal
from itertools import combinations

import pytest

from app.core.model import Basket, Book, Event, Leg, Market, Slot
from app.core.price import books_needed, price


def leg(key, side="yes", venue="polymarket", rate=0.0):
    market = Market(venue, key, key, key, key, None, None, rate)
    return Leg(market, side, Event(venue, "e", "e", "u", "c", [market]))


def basket(kind, *slots):
    return Basket("id", kind, "t", [Slot(f"s{i}", list(legs)) for i, legs in enumerate(slots)])


def books(**asks_by_market):
    """Books for YES legs: name -> list of (price, size). Keys are market keys."""
    return {f"p:{name}": Book(list(asks), [], 100.0) for name, asks in asks_by_market.items()}


def two(kind="order"):
    return basket(kind, [leg("a")], [leg("b")])


def test_it_takes_depth_as_long_as_each_contract_pays():
    quote = price(two(), books(a=[(0.40, 10), (0.45, 10), (0.60, 100)], b=[(0.50, 100)]))
    # 10 at 0.90, 10 at 0.95, then 1.10 loses: 20 contracts, 20 - 18.5 = 1.5
    assert quote.size == 20
    assert quote.profit == pytest.approx(1.5)
    assert quote.back == 20
    assert [f.limit for f in quote.fills] == [0.45, 0.50]


def test_fees_stop_the_walk_earlier():
    asks = [(0.40, 10), (0.49, 10)]
    legs = basket("order", [leg("a", rate=0.05)], [leg("b")])
    quote = price(legs, books(a=asks, b=[(0.50, 100)]))
    # second level: 0.49 + 0.05x0.49x0.51 + 0.50 > 1, so stop at 10
    assert quote.size == 10
    assert quote.fees == pytest.approx(0.12)
    assert quote.profit == pytest.approx(10 - 4 - 0.12 - 5)


def test_sizes_are_whole_and_at_least_five():
    assert price(two(), books(a=[(0.4, 100)], b=[(0.5, 12.7)])).size == 12
    assert price(two(), books(a=[(0.4, 100)], b=[(0.5, 4)])) is None


def test_the_cheapest_leg_of_each_slot_is_bought_after_fees():
    cheap_price = leg("k1", venue="kalshi", rate=0.07)
    cheap_total = leg("p1")
    legs = basket("pair", [cheap_price, cheap_total], [leg("b")])
    all_books = books(p1=[(0.41, 100)], b=[(0.5, 100)])
    all_books["k:k1"] = Book([(0.40, 100)], [], 90.0)
    quote = price(legs, all_books)
    # 0.40 + 0.0168 fee is dearer than 0.41
    assert quote.fills[0].leg is cheap_total
    assert quote.at == 90.0


def test_no_legs_are_bought_from_the_bids():
    legs = basket("order", [leg("a")], [leg("b", side="no")])
    all_books = books(a=[(0.30, 50)])
    all_books["p:b"] = Book([], [(0.45, 50)], 100.0)
    quote = price(legs, all_books)
    assert quote.fills[1].limit == 0.55 and quote.profit == pytest.approx(50 * 0.15)


def test_against_pays_one_less_than_the_legs_bought_and_skips_useless_ones():
    legs = basket("against", [leg("a")], [leg("b")], [leg("c")], [leg("d")])
    quote = price(legs, books(a=[(0.55, 100)], b=[(0.60, 100)], c=[(0.75, 100)], d=[(0.999, 100)]))
    assert quote.back == 3 * 100 and len(quote.fills) == 4  # 0.999 still gives back a tenth of a cent
    # A leg whose cost with fee is above its dollar gives nothing back. (A rate
    # this high does not exist; it is the way to get such a leg.)
    useless = basket("against", [leg("a")], [leg("b")], [leg("c")], [leg("z", rate=2.0)])
    quote = price(useless, books(a=[(0.55, 100)], b=[(0.60, 100)], c=[(0.75, 100)], z=[(0.90, 100)]))
    assert quote.back == 2 * 100 and [f.leg.market.id for f in quote.fills] == ["a", "b", "c"]
    assert quote.profit == pytest.approx(200 - 190)


def test_against_needs_two_legs_but_not_all():
    legs = basket("against", [leg("a")], [leg("b")], [leg("c")])
    assert price(legs, books(a=[(0.4, 100)])) is None
    assert price(legs, books(a=[(0.4, 100)], b=[(0.4, 100)])).back == 100


def test_a_missing_book_means_no_quote():
    assert price(two(), books(a=[(0.4, 100)])) is None
    assert price(two(), {}) is None
    assert price(two(), books(a=[(0.4, 100)], b=[])) is None


def test_a_losing_basket_shows_the_smallest_order():
    quote = price(two(), books(a=[(0.6, 100)], b=[(0.5, 100)]))
    assert quote.size == 5 and quote.profit == pytest.approx(-0.5)


def test_books_needed_lists_each_leg_once():
    legs = basket("pair", [leg("a"), leg("K", venue="kalshi")], [leg("a", side="no"), leg("K", side="no", venue="kalshi")])
    assert books_needed([legs]) == ({"p:a": "a"}, {"k:K": "K"})


# -- against an exhaustive search ----------------------------------------------


def naive_cost(the_leg, offers, size):
    """Cost with fee of `size` contracts, in exact decimals; None if not on offer."""
    left, paid, fee = Decimal(size), Decimal(0), Decimal(0)
    rate = Decimal(str(the_leg.market.fee_rate))
    for p, available in offers:
        p, take = Decimal(str(p)), min(left, Decimal(str(available)))
        paid += p * take
        fee += rate * take * p * (1 - p)
        left -= take
        if left <= 0:
            break
    if left > 0:
        return None
    if the_leg.market.venue == "kalshi":
        return float((paid + fee).quantize(Decimal("0.0001"), ROUND_CEILING))
    return float(paid + fee.quantize(Decimal("0.00001"), ROUND_CEILING))


def naive_profit(the_basket, the_books, size):
    costs = []
    for slot in the_basket.slots:
        options = [naive_cost(x, the_books[x.market.key].offers(x.side), size) for x in slot.legs if x.market.key in the_books]
        costs.append(min((c for c in options if c is not None), default=None))
    if the_basket.kind != "against":
        return None if None in costs else size - sum(costs)
    known = [c for c in costs if c is not None]
    found = [size * (n - 1) - sum(chosen) for n in range(2, len(known) + 1) for chosen in combinations(known, n) if all(c < size for c in chosen)]
    return max(found, default=None)


def random_case(rng):
    kind = rng.choice(["order", "every", "pair", "against"])
    slots, the_books = [], {}
    for s in range(rng.choice([2, 2, 3])):
        legs = []
        for n in range(rng.choice([1, 1, 2])):
            venue = rng.choice(["polymarket", "kalshi"])
            x = leg(f"m{s}{n}", venue=venue, rate=rng.choice([0.0, 0.04, 0.07]))
            middle = {"every": 30, "against": 60}.get(kind, 47) if s < 2 else 30
            prices = sorted(rng.sample(range(middle - 12, middle + 20), rng.randint(1, 4)))
            the_books[x.market.key] = Book([(p / 100, rng.randint(1, 25)) for p in prices], [], 1.0)
            legs.append(x)
        slots.append(legs)
    return basket(kind, *slots), the_books


def test_random_small_books_agree_with_trying_every_size():
    rng = random.Random(7)
    gaps = 0
    for case in range(300):
        the_basket, the_books = random_case(rng)
        most = int(max(sum(s for _, s in b.asks) for b in the_books.values())) + 1
        profits = {n: p for n in range(5, most + 1) if (p := naive_profit(the_basket, the_books, n)) is not None}
        quote = price(the_basket, the_books)
        if 5 not in profits:
            assert quote is None, case
            continue
        assert quote is not None, case
        best = max(profits.values())
        if best > 0.01:
            gaps += 1
            assert quote.profit == pytest.approx(best, abs=2e-3), case
        elif profits[5] < -0.05:
            assert quote.size == 5, case
            assert quote.profit == pytest.approx(profits[5], abs=2e-4), case
        assert quote.profit == pytest.approx(naive_profit(the_basket, the_books, int(quote.size)), abs=2e-4), case
    assert gaps > 50  # the cases must really exercise the walk


def test_the_best_whole_size_can_be_just_past_a_fractional_level():
    quote = price(two(), books(a=[(0.40, 7.9), (0.70, 100)], b=[(0.55, 100)]))
    # 7: 7 x 0.05 = 0.35.  8: 7.9 x 0.05 - 0.1 x 0.25 = 0.37.
    assert quote.size == 8
    assert quote.profit == pytest.approx(0.37)
