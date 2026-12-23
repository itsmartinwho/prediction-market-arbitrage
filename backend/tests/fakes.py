"""A small, hand-made copy of both exchanges, served through httpx.MockTransport.

Builders make raw payloads shaped like the real ones. `FakeExchanges` serves
them, keeps order books that a test can set by hand, counts calls, and can be
told to fail.
"""
from __future__ import annotations

import asyncio
import json
from collections import Counter
from datetime import date, datetime, timedelta, timezone

import httpx

from app.clients.http import Pacer
from app.clients.kalshi import Kalshi, parse_event as parse_kalshi
from app.clients.polymarket import Polymarket, parse_event as parse_polymarket

NOW = datetime.now(timezone.utc).replace(microsecond=0)
YEAR = NOW.year + 1  # deadlines that are always in the future
GAME_DAY = (NOW + timedelta(days=5)).date()
PM_HOSTS = {"gamma-api.polymarket.com", "clob.polymarket.com", "data-api.polymarket.com"}
KALSHI_HOST = "api.elections.kalshi.com"


def run(coroutine):
    return asyncio.run(coroutine)


def stamp(day: date, hour: int = 22) -> str:
    return f"{day.isoformat()}T{hour:02d}:00:00Z"


def words_of(day: date) -> str:
    return f"{day.strftime('%b')} {day.day}, {day.year}"


# -- Polymarket payloads ------------------------------------------------------


def pm_market(id, question, bid=0.40, ask=0.42, *, label="", outcomes=("Yes", "No"), rules="", fee=None, v2=False, **extra):
    ids = json.dumps([f"tok-{id}", f"tok-{id}-no"])
    raw = {
        "id": str(id),
        "question": question,
        "groupItemTitle": label,
        "outcomes": json.dumps(list(outcomes)),
        "bestBid": bid,
        "bestAsk": ask,
        "description": rules,
        "endDate": stamp(date(YEAR, 12, 31)),
        "closed": False,
        "acceptingOrders": True,
        "feesEnabled": fee is not None,
        "feeSchedule": None if fee is None else {"exponent": 1, "rate": fee},
        "volume24hr": 10000,
        "liquidityNum": 5000,
        "negRisk": False,
    }
    if v2:
        raw.update(version="v2", positionIds=ids, clobTokenIds=None)
    else:
        raw.update(version="v1", positionIds=None, clobTokenIds=ids)
    raw.update(extra)
    return raw


def pm_event(id, title, markets, *, neg_risk=False, ends=None, **extra):
    ends = ends or stamp(date(YEAR, 12, 31))
    for market in markets:
        market["negRisk"] = neg_risk
        market["endDate"] = ends
    return {
        "id": str(id),
        "slug": f"event-{id}",
        "title": title,
        "markets": markets,
        "negRisk": neg_risk,
        "negRiskAugmented": False,
        "endDate": ends,
        "volume24hr": 20000,
        "tags": [{"label": "Politics"}],
        **extra,
    }


SIXERS = {"name": "76ers", "alias": "Philadelphia 76ers", "abbreviation": "phi"}
LAKERS = {"name": "Lakers", "alias": "Los Angeles Lakers", "abbreviation": "lal"}


def pm_game_rules(day: date) -> str:
    last = day + timedelta(days=2)
    return (
        f"In the upcoming game, originally scheduled for {day.strftime('%A')}, {words_of(day)} at 5:00 PM ET: if the game is canceled, "
        f"does not start by {last.strftime('%A')}, {words_of(last)}, 11:59 PM ET, this market will resolve 50-50."
    )


def pm_game(id, teams, markets, *, league="nba", day=GAME_DAY, game_id=None, title=None, **extra):
    title = title or f"{teams[0]['name']} vs. {teams[1]['name']}"
    for market in markets:
        market["description"] = market["description"] or pm_game_rules(day)
    return pm_event(
        id, title, markets, ends=stamp(day), gameId=game_id or id, startTime=stamp(day), sport={"sport": league}, teams=list(teams), **extra
    )


def pm_moneyline(id, teams, bid, ask):
    names = (teams[0]["name"], teams[1]["name"])
    return pm_market(id, f"{names[0]} vs. {names[1]}", bid, ask, outcomes=names, sportsMarketType="moneyline")


def pm_line(id, kind, line, outcomes, bid, ask):
    return pm_market(id, f"{kind} {line}", bid, ask, outcomes=outcomes, sportsMarketType=kind, line=line)


# -- Kalshi payloads ----------------------------------------------------------


def k_market(ticker, label, bid=0.40, ask=0.42, *, title="", rules="", strike=None, floor=None, cap=None, **extra):
    raw = {
        "ticker": ticker,
        "status": "active",
        "market_type": "binary",
        "title": title or label,
        "yes_sub_title": label,
        "yes_bid_dollars": f"{bid:.4f}" if bid else "0.0000",
        "yes_ask_dollars": f"{ask:.4f}" if ask else "0.0000",
        "last_price_dollars": "0.5000",
        "previous_price_dollars": "0.5000",
        "volume_24h_fp": "20000.00",
        "open_interest_fp": "1000.00",
        "rules_primary": rules,
        "rules_secondary": "",
        "expected_expiration_time": stamp(date(YEAR, 12, 31)),
        "strike_type": strike,
        "floor_strike": floor,
        "cap_strike": cap,
        "result": "",
    }
    raw.update(extra)
    return raw


def k_event(ticker, series, title, markets, *, exclusive=False, **extra):
    return {
        "event_ticker": ticker,
        "series_ticker": series,
        "title": title,
        "sub_title": "",
        "category": "Sports" if "GAME" in series or "SPREAD" in series or "TOTAL" in series else "Climate",
        "mutually_exclusive": exclusive,
        "markets": markets,
        **extra,
    }


def k_game_rules(day: date, what: str = "A team wins") -> str:
    return (
        f"If {what} the game originally scheduled for {words_of(day)}, then the market resolves to Yes. "
        "If the game is not started within 48 hours of its originally scheduled start, all markets will resolve to a fair price."
    )


def k_game(ticker, series, headline, markets, *, day=GAME_DAY, exclusive=True):
    for market in markets:
        market["rules_primary"] = market["rules_primary"] or k_game_rules(day)
        market["expected_expiration_time"] = stamp(day, 23)
    return k_event(ticker, series, headline, markets, exclusive=exclusive)


def ranges(prefix, rows):
    """Kalshi number-range markets. Each row is (kind, floor, cap, bid, ask)."""
    out = []
    for i, (kind, floor, cap, bid, ask) in enumerate(rows):
        label = {"less": f"Below {cap}", "greater": f"Above {floor}", "between": f"{floor} to {cap}"}[kind]
        out.append(k_market(f"{prefix}-{i}", label, bid, ask, strike=kind, floor=floor, cap=cap, rules=f"If the value is {label}."))
    return out


def pm_parsed(*raw_events):
    return [e for e in map(parse_polymarket, raw_events) if e]


def k_parsed(*raw_events):
    return [e for e in (parse_kalshi(r, {}) for r in raw_events) if e]


# -- The servers ---------------------------------------------------------------


class FakeExchanges:
    def __init__(self, page_size: int = 100):
        self.page_size = page_size
        self.pm_events: list = []
        self.kalshi_events: list = []
        self.pm_books: dict = {}  # token -> (asks, bids)
        self.kalshi_books: dict = {}  # ticker -> (yes bids, no bids)
        self.series: list = []
        self.trades: list = []
        self.requests: list = []
        self.calls: Counter = Counter()  # "pm.events", "k.books", ...
        self._failures: list = []  # [route prefix, kind, times left, headers]
        self.transport = httpx.MockTransport(self.handle)

    # -- building the world

    def add_pm(self, *events):
        for event in events:
            self.pm_events.append(event)
            for m in event["markets"]:
                token = json.loads(m.get("positionIds") or m.get("clobTokenIds"))[0]
                self.set_pm_book(token, asks=[(m["bestAsk"], 100)] if m["bestAsk"] else [], bids=[(m["bestBid"], 100)] if m["bestBid"] else [])

    def add_kalshi(self, *events):
        for event in events:
            self.kalshi_events.append(event)
            for m in event["markets"]:
                bid, ask = float(m["yes_bid_dollars"]), float(m["yes_ask_dollars"])
                self.set_kalshi_book(m["ticker"], asks=[(ask, 100)] if ask else [], bids=[(bid, 100)] if bid else [])

    def set_pm_book(self, token, asks=(), bids=()):
        self.pm_books[token] = (list(asks), list(bids))

    def set_kalshi_book(self, ticker, asks=(), bids=()):
        """Given as YES asks and bids; served the Kalshi way, as two lists of bids."""
        self.kalshi_books[ticker] = (list(bids), [(round(1 - p, 4), s) for p, s in asks])

    # -- failing

    def fail(self, route: str, kind, times: int = 1, headers=None):
        """The next `times` calls to routes starting with `route` ("pm", "k.books", ...)
        fail. `kind` is a status code, "timeout" or "garbage"."""
        self._failures.append([route, kind, times, headers or {}])

    def down(self, route: str, kind=500):
        self.fail(route, kind, times=10**9)

    def heal(self):
        self._failures.clear()

    # -- serving

    def handle(self, request: httpx.Request) -> httpx.Response:
        route, serve = self._route(request)
        self.requests.append(request)
        self.calls[route] += 1
        for failure in self._failures:
            prefix, kind, times, headers = failure
            if times > 0 and route.startswith(prefix):
                failure[2] -= 1
                if kind == "timeout":
                    raise httpx.ReadTimeout("fake timeout", request=request)
                if kind == "garbage":
                    return httpx.Response(200, content=b"<html>oops</html>")
                return httpx.Response(kind, json={"error": "no"}, headers=headers)
        return serve(request)

    def _route(self, request):
        host, path = request.url.host, request.url.path
        if host in PM_HOSTS:
            table = {"/events/keyset": ("pm.events", self._pm_events), "/markets": ("pm.market", self._pm_market),
                     "/books": ("pm.books", self._pm_books), "/v2/trades": ("pm.trades", self._trades)}  # fmt: skip
            assert path in table, f"unexpected Polymarket path {path}"
            return table[path]
        assert host == KALSHI_HOST, f"unexpected host {host}"
        path = path.removeprefix("/trade-api/v2")
        if path == "/events":
            return "k.events", self._k_events
        if path == "/series":
            return "k.series", lambda r: httpx.Response(200, json={"series": self.series})
        if path == "/markets/orderbooks":
            return "k.books", self._k_books
        if path.startswith("/markets/"):
            return "k.market", self._k_market
        return "k.unknown", lambda r: httpx.Response(404, json={"error": "not found"})

    def _page(self, rows, request, cursor_name):
        start = int(request.url.params.get(cursor_name) or 0)
        size = min(int(request.url.params.get("limit", self.page_size)), self.page_size)
        following = str(start + size) if start + size < len(rows) else ""
        return rows[start : start + size], following

    def _pm_events(self, request):
        low, high = request.url.params.get("end_date_min"), request.url.params.get("end_date_max")
        rows = [e for e in self.pm_events if (not low or e["endDate"] >= low) and (not high or e["endDate"] <= high)]
        page, cursor = self._page(rows, request, "after_cursor")
        return httpx.Response(200, json={"events": page, **({"next_cursor": cursor} if cursor else {})})

    def _k_events(self, request):
        page, cursor = self._page(self.kalshi_events, request, "cursor")
        return httpx.Response(200, json={"events": page, "cursor": cursor})

    def _pm_market(self, request):
        wanted = request.url.params.get("id")
        return httpx.Response(200, json=[m for e in self.pm_events for m in e["markets"] if m["id"] == wanted])

    def _k_market(self, request):
        wanted = request.url.path.rsplit("/", 1)[1]
        found = [m for e in self.kalshi_events for m in e["markets"] if m["ticker"] == wanted]
        return httpx.Response(200, json={"market": found[0]}) if found else httpx.Response(404, json={"error": "not found"})

    def _pm_books(self, request):
        assert request.method == "POST"
        wanted = [row["token_id"] for row in json.loads(request.content)]
        assert len(wanted) <= 500, "Polymarket takes at most 500 books at once"
        rows = []
        for token in wanted:
            if token in self.pm_books:
                asks, bids = self.pm_books[token]
                rows.append({"asset_id": token, "asks": [{"price": str(p), "size": str(s)} for p, s in asks],
                             "bids": [{"price": str(p), "size": str(s)} for p, s in bids]})  # fmt: skip
        return httpx.Response(200, json=rows)

    def _k_books(self, request):
        wanted = request.url.params.get_list("tickers")
        assert len(wanted) <= 100, "Kalshi takes at most 100 books at once"
        rows = []
        for ticker in wanted:
            if ticker in self.kalshi_books:
                yes, no = self.kalshi_books[ticker]
                rows.append({"ticker": ticker, "orderbook_fp": {"yes_dollars": [[f"{p:.4f}", f"{s:.2f}"] for p, s in yes],
                                                                "no_dollars": [[f"{p:.4f}", f"{s:.2f}"] for p, s in no]}})  # fmt: skip
        return httpx.Response(200, json={"orderbooks": rows})

    def _trades(self, request):
        return httpx.Response(200, json={"data": self.trades})

    # -- clients that talk to this fake, without waiting

    def clients(self):
        polymarket = Polymarket(transport=self.transport, backoff=0)
        kalshi = Kalshi(transport=self.transport, backoff=0)
        for upstream in (*polymarket.upstreams, *kalshi.upstreams):
            upstream.pacer = Pacer(1_000_000, 1_000_000)
        return polymarket, kalshi


# -- A world with known gaps and traps ----------------------------------------


def planted_world() -> FakeExchanges:
    """Exactly one gap of each kind, one gap too good to believe, and traps.

    Prices are chosen so that every expected profit can be worked out by hand
    for 100 contracts (every default book holds 100).
    """
    world = FakeExchanges(page_size=2)
    teams = (SIXERS, LAKERS)

    # "pair": 76ers 0.40 on Polymarket, Lakers 0.55 on Kalshi.
    world.add_pm(pm_game("500", teams, [pm_moneyline("501", teams, 0.38, 0.40)]))
    world.add_kalshi(
        k_game("KXNBAGAME-A", "KXNBAGAME", "Philadelphia vs Los Angeles L",
               [k_market("KXNBAGAME-A-PHI", "Philadelphia", 0.44, 0.46), k_market("KXNBAGAME-A-LAL", "Los Angeles L", 0.53, 0.55)])
    )  # fmt: skip
    # Trap: the same two teams two days later, very cheap. A different game.
    world.add_kalshi(
        k_game("KXNBAGAME-B", "KXNBAGAME", "Philadelphia vs Los Angeles L",
               [k_market("KXNBAGAME-B-PHI", "Philadelphia", 0.20, 0.22), k_market("KXNBAGAME-B-LAL", "Los Angeles L", 0.18, 0.20)],
               day=GAME_DAY + timedelta(days=2))
    )  # fmt: skip

    # "every": four ranges that cover everything, 0.92 for one dollar.
    world.add_kalshi(
        k_event("KXTEMP-A", "KXTEMP", "Temperature in Miami", exclusive=True, markets=ranges("KXTEMP-A", [
            ("less", None, 40, 0.18, 0.20), ("between", 40, 41, 0.23, 0.25), ("between", 42, 43, 0.23, 0.25), ("greater", 43, None, 0.20, 0.22)]))
    )  # fmt: skip
    # Trap: the same shape with a hole (40 to 41 is missing). Never complete.
    world.add_kalshi(
        k_event("KXTEMP-B", "KXTEMP", "Temperature in Austin", exclusive=True, markets=ranges("KXTEMP-B", [
            ("less", None, 40, 0.18, 0.20), ("between", 42, 43, 0.18, 0.20), ("greater", 43, None, 0.18, 0.20)]))
    )  # fmt: skip

    # "against": NO on all three candidates costs 1.90 and returns at least 2.
    # The set may still grow (augmented), so it is never "every".
    names = [("601", "Ann", 0.45), ("602", "Bob", 0.40), ("603", "Cy", 0.25)]
    world.add_pm(
        pm_event("600", "Who will win the mayor race?", [pm_market(i, f"Will {n} win?", b, round(b + 0.02, 2), label=n) for i, n, b in names],
                 neg_risk=True, negRiskAugmented=True)
    )  # fmt: skip

    def by(id, name, month, day, bid, ask):
        deadline = f"{month} {day}, {YEAR}"
        return pm_market(id, f"Will {name} happen by {deadline}?", bid, ask, label=f"{month} {day}",
                         rules=f"Resolves Yes if {name} happens by {deadline}.")  # fmt: skip

    # "order": "by June" is offered at 0.30 while "by March" is bid at 0.36.
    world.add_pm(pm_event("700", "Ceasefire by ...?", [by("701", "a ceasefire", "March", 31, 0.36, 0.38), by("702", "a ceasefire", "June", 30, 0.28, 0.30)]))
    # Too good to be true: 0.20 against a bid of 0.50. To be held back.
    world.add_pm(pm_event("800", "Summit by ...?", [by("801", "a summit", "March", 31, 0.50, 0.52), by("802", "a summit", "June", 30, 0.18, 0.20)]))
    # Trap: same titles, different rules. Not one ladder.
    one, two = by("901", "a treaty", "March", 31, 0.50, 0.52), by("902", "a treaty", "June", 30, 0.18, 0.20)
    two["description"] = f"Resolves Yes only if a treaty is ratified by June 30, {YEAR}."
    world.add_pm(pm_event("900", "Treaty by ...?", [one, two]))
    return world
