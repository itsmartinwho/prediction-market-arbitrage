"""Every route, with a scanner built on the fake exchanges in on_request mode."""
import time

import pytest
from fastapi.testclient import TestClient

from app.api import routes
from app.config import Settings
from app.core.record import Recorder
from app.core.store import Store
from app.core.sweep import run as sweep_run
from app.services.scanner import Scanner

from tests.fakes import planted_world, run
from tests.helpers_quotes import quote


@pytest.fixture
def world():
    return planted_world()


@pytest.fixture
def scanner(world, tmp_path):
    out = Store(folder=tmp_path / "data", seed=tmp_path / "seed")

    async def sweep():
        return await sweep_run(*world.clients())

    swept = run(sweep())
    for name in ("board", "field", "markets", "search"):
        out.save(name, getattr(swept, name))
    recorder = Recorder()
    recorder.note([quote("old")], {"old"}, time.time() - 20 * 86400, pulse=True)
    recorder.note([quote("new")], {"new"}, time.time(), pulse=True)
    out.save("history", recorder.to_dict())
    return Scanner(Settings(scanner_mode="on_request"), *world.clients(), store=out)


@pytest.fixture
def client(scanner, monkeypatch):
    from app.main import app

    monkeypatch.setattr(app.state, "scanner", scanner)
    with TestClient(app) as client:
        yield client


def cached(seconds, late=None):
    return f"public, max-age=0, s-maxage={seconds}, stale-while-revalidate={late or seconds}"


def get(client, path, keep=None, late=None, status=200):
    response = client.get(path)
    assert response.status_code == status, response.text
    if keep is not None:
        assert response.headers["cache-control"] == cached(keep, late)
    else:
        assert response.headers["cache-control"] == "no-store"
    return response.json()


def test_board(client):
    board = get(client, "/api/board", keep=20, late=3600)
    assert board["sources"] == {"polymarket": {"ok": True, "error": None}, "kalshi": {"ok": True, "error": None}}
    assert sorted(g["kind"] for g in board["gaps"]) == ["against", "every", "order", "pair"]
    assert [h["check"] for h in board["held"]] == [True]
    assert board["counts"]["games"] == 1 and board["swept_at"] <= board["at"]
    [pair] = [g for g in board["gaps"] if g["kind"] == "pair"]
    assert (pair["size"], pair["profit"], pair["both"]) == (100, pytest.approx(3.2675), True)
    assert [s["legs"][s["pick"]]["venue"] for s in pair["slots"]] == ["polymarket", "kalshi"]
    assert pair["slots"][0]["legs"][0]["offers"] == [[0.4, 100]]


@pytest.mark.parametrize("route, gone, alive", [("k.books", "kalshi", "polymarket"), ("pm.books", "polymarket", "kalshi")])
def test_board_with_one_exchange_failing(client, world, route, gone, alive):
    world.down(route)
    board = get(client, "/api/board", keep=20, late=3600)
    assert board["sources"][gone]["ok"] is False and gone in board["sources"][gone]["error"]
    assert board["sources"][alive]["ok"] is True
    assert board["counts"]["games"] == 1
    expected = ["against", "order"] if alive == "polymarket" else ["every"]
    assert sorted(g["kind"] for g in board["gaps"]) == expected


def test_board_with_both_failing_is_an_error(client, world):
    world.down("pm")
    world.down("k")
    assert "both exchanges" in get(client, "/api/board", status=502)["detail"]


def test_field_history_and_defaults(client):
    assert get(client, "/api/field", keep=120)["total"] > 0
    history = get(client, "/api/history", keep=60)
    assert [e["id"] for e in history["episodes"]] == ["new"] and len(history["pulses"]) == 1
    assert len(get(client, "/api/history?days=45", keep=60)["episodes"]) == 2


def test_nothing_swept_yet(client, scanner, tmp_path):
    scanner.store = Store(folder=tmp_path / "empty", seed=tmp_path / "seed")
    assert get(client, "/api/field", keep=120) == {"at": 0, "bins": {}, "dots": [], "total": 0}
    assert get(client, "/api/history", keep=60)["episodes"] == []
    assert get(client, "/api/markets", keep=45) == {"at": 0, "apart": [], "movers": [], "hot": [], "closing": []}
    assert get(client, "/api/search?q=ab", keep=300)["total"] == 0
    assert get(client, "/api/status", status=503)["detail"] == "No sweep has finished yet"


def test_rules(client):
    rules = get(client, "/api/rules?pm=701&k=KXNBAGAME-A-PHI", keep=600)
    assert rules["polymarket"]["question"].startswith("Will a ceasefire happen")
    assert rules["polymarket"]["rules"].startswith("Resolves Yes")
    assert rules["kalshi"]["question"] == "Philadelphia · Philadelphia"
    assert "originally scheduled" in rules["kalshi"]["rules"]
    assert get(client, "/api/rules?pm=999999", keep=600) == {"polymarket": None, "kalshi": None}


def test_rules_when_the_exchange_fails(client, world):
    world.down("pm.market")
    get(client, "/api/rules?pm=701", status=502)


def test_trades(client, world):
    world.trades = [{"size": 10000, "price": 0.6, "side": "BUY", "title": "Q", "proxy_wallet": "0xabc", "name": "n"}]
    answer = get(client, "/api/trades", keep=20)
    assert [t["dollars"] for t in answer["trades"]] == [6000.0]
    assert world.requests[-1].url.params["filter_amount"] == "5000"


def test_trades_when_the_exchange_fails(client, world):
    world.down("pm.trades")
    get(client, "/api/trades", status=502)


def test_markets_are_priced_from_the_books_now(client, world):
    world.set_pm_book("tok-501", asks=[(0.70, 10)], bids=[(0.60, 10)])
    markets = get(client, "/api/markets", keep=45)
    [row] = [r for r in markets["hot"] if r["key"] == "p:501"]
    assert (row["price"], row["live"]) == (0.65, True)
    assert row["twin"]["venue"] == "kalshi"


def test_markets_keep_the_sweeps_price_when_books_fail(client, world):
    world.down("pm.books")
    world.down("k.books")
    rows = get(client, "/api/markets", keep=45)["hot"]
    assert rows and not any("live" in r or "live" in r.get("twin", {}) for r in rows)


def test_a_twin_price_is_not_called_live_after_its_books_stop(client, world, scanner):
    get(client, "/api/markets", keep=45)
    world.down("k.books")
    scanner.cache.clear()
    rows = get(client, "/api/markets", keep=45)["hot"]
    assert not any(r.get("twin", {}).get("venue") == "kalshi" and r["twin"].get("live") for r in rows)


def test_search(client):
    found = get(client, "/api/search?q=mayor%20race", keep=300)
    assert (found["total"], found["searched"]) == (1, 9)
    assert found["results"][0]["venue"] == "polymarket" and found["results"][0]["both"] is False
    assert get(client, "/api/search?q=ace", keep=300)["total"] == 0  # words are matched from their start
    assert get(client, "/api/search?q=temperature%20miami", keep=300)["results"][0]["venue"] == "kalshi"
    assert len(get(client, "/api/search?q=by&limit=1", keep=300)["results"]) == 1


@pytest.mark.parametrize(
    "path",
    [
        "/api/search?q=a", "/api/search", "/api/search?q=abc&limit=0", "/api/history?days=0", "/api/history?days=46",
        "/api/rules?pm=abc", "/api/rules?k=a/b", "/api/trades?min_dollars=10", "/api/trades?limit=201", "/api/news?title=a",
    ],
)  # fmt: skip
def test_bad_parameters(client, path):
    get(client, path, status=422)


def test_a_ticker_of_dots_is_a_bad_parameter(client):
    assert client.get("/api/rules?k=..").status_code == 422


def test_news(client, monkeypatch):
    class NoNews:
        async def get_news_for_market(self, title, limit):
            assert (title, limit) == ("Rain tomorrow", 3)
            return []

    monkeypatch.setattr(routes, "get_news_fetcher", NoNews)
    assert get(client, "/api/news?title=Rain%20tomorrow", keep=600) == {"articles": []}


def test_status_health_and_root(client):
    client.get("/api/board")
    status = get(client, "/api/status")
    assert status["mode"] == "on_request" and status["readings"] == 1
    assert status["kalshi"][0]["host"] == "api.elections.kalshi.com"
    assert get(client, "/api/health") == {"status": "healthy"}
    assert get(client, "/")["docs"] == "/api/docs"
