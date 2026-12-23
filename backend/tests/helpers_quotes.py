"""Hand-made quotes for the tests of the history and the alerts."""
from app.core.model import Basket, Event, Leg, Market, Slot
from app.core.price import Fill, Quote


def quote(id="x", profit=10.0, cost=90.0, kind="order", at=1000.0, venues=("polymarket", "polymarket"), ends=None, note="", frees=False, fills=2, play=False):
    all_fills, slots = [], []
    for i in range(fills):
        venue = venues[i % len(venues)]
        market = Market(venue, f"{id}-{i}", f"{id}-{i}", f"Leg {i}", "Q", None, None, 0.0)
        leg = Leg(market, "yes" if i == 0 else "no", Event(venue, "e", "E", f"https://example.test/{i}", "c", [market]))
        slots.append(Slot(f"s{i}", [leg]))
        all_fills.append(Fill(i, leg, 100, cost / fills, 0.0, 0.453))
    basket = Basket(id, kind, f"Title {id}", slots, ends=ends, note=note, frees_cash=frees, in_play=play)
    return Quote(basket, 100, all_fills, cost + profit, at)
