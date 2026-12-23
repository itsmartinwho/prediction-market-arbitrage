"""Every endpoint. All of them only read."""
from __future__ import annotations

import asyncio
import re
import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, Request

from app.core.news_fetcher import get_news_fetcher
from app.services.scanner import Scanner

router = APIRouter(prefix="/api")

LISTS = ("apart", "movers", "hot", "closing")


def scanner(request: Request) -> Scanner:
    return request.app.state.scanner


@router.get("/board")
async def board(request: Request) -> Dict[str, Any]:
    """Gaps open right now, the ones held back for checking, and the nearest misses."""
    return await scanner(request).board()


@router.get("/field")
async def field(request: Request) -> Dict[str, Any]:
    """What a sure dollar costs across every basket the last sweep priced."""
    return await scanner(request).saved("field") or {"at": 0, "bins": {}, "dots": [], "total": 0}


@router.get("/history")
async def history(request: Request, days: int = Query(14, ge=1, le=45)) -> Dict[str, Any]:
    """Gaps seen before now, with when they were first and last there."""
    saved = await scanner(request).saved("history") or {"at": 0, "since": None, "episodes": [], "pulses": []}
    after = time.time() - days * 86400
    return {**saved, "episodes": [e for e in saved["episodes"] if e["last"] >= after], "pulses": [p for p in saved["pulses"] if p[0] >= after]}


@router.get("/rules")
async def rules(
    request: Request,
    pm: Optional[str] = Query(None, pattern=r"^\d{1,20}$"),
    k: Optional[str] = Query(None, pattern=r"^[A-Za-z0-9][A-Za-z0-9.\-_]{0,119}$"),
) -> Dict[str, Any]:
    """The full rules of a market on each exchange, as they are now."""
    s = scanner(request)

    async def polymarket() -> Optional[Dict[str, Any]]:
        raw = await s.polymarket.market(pm) if pm else None
        return raw and {"question": raw.get("question") or "", "rules": raw.get("description") or "", "source": raw.get("resolutionSource") or "", "ends": raw.get("endDate")}

    async def kalshi() -> Optional[Dict[str, Any]]:
        raw = await s.kalshi.market(k) if k else None
        return raw and {
            "question": " · ".join(t for t in (raw.get("title"), raw.get("yes_sub_title")) if t),
            "rules": "\n\n".join(t for t in (raw.get("rules_primary"), raw.get("rules_secondary")) if t),
            "source": "",
            "ends": raw.get("expected_expiration_time") or raw.get("close_time"),
        }

    async def compute() -> Dict[str, Any]:
        ours, theirs = await asyncio.gather(polymarket(), kalshi())
        return {"polymarket": ours, "kalshi": theirs}

    return (await s.cache.get(f"rules:{pm}:{k}", 600, compute)).value


@router.get("/trades")
async def trades(request: Request, min_dollars: int = Query(5000, ge=500, le=1_000_000), limit: int = Query(60, ge=1, le=200)) -> Dict[str, Any]:
    """The latest large trades on Polymarket, newest first."""
    s = scanner(request)
    entry = await s.cache.get(f"trades:{min_dollars}:{limit}", s.settings.cache_ttl_seconds, lambda: s.polymarket.large_trades(min_dollars, limit))
    return {"at": entry.stored_at, "trades": entry.value}


@router.get("/markets")
async def markets(request: Request) -> Dict[str, Any]:
    """Furthest apart, moving most, busiest, closing soonest: picked by the sweep, priced now."""
    s = scanner(request)

    async def compute() -> Dict[str, Any]:
        saved = await s.saved("markets")
        if not saved:
            return {"at": 0, **{name: [] for name in LISTS}}
        now = time.time()
        lists: Dict[str, List[Dict[str, Any]]] = {name: [{**r, **({"twin": dict(r["twin"])} if r.get("twin") else {})} for r in saved.get(name, []) if not r["ends"] or r["ends"] > now] for name in LISTS}
        rows = [r for rs in lists.values() for r in rs]
        cells = rows + [r["twin"] for r in rows if r.get("twin")]
        books = await s.live_books({c["key"]: (c["venue"], c["book"]) for c in cells})
        for cell in cells:
            book = books.get(cell["key"])
            if book and book.asks and book.bids:
                cell["price"] = round((book.asks[0][0] + book.bids[0][0]) / 2, 4)
                cell["live"] = True
        return {"at": now, **lists}

    return (await s.cache.get("markets", 45, compute)).value


@router.get("/search")
async def search(request: Request, q: str = Query(..., min_length=2, max_length=80), limit: int = Query(30, ge=1, le=100)) -> Dict[str, Any]:
    """Every open event on both exchanges whose title has all the words."""
    saved = await scanner(request).saved("search") or {"at": 0, "events": []}
    words = [w for w in re.findall(r"\w+", q.lower()) if w]
    hits = []
    if words:
        starts = [re.compile(rf"(?<!\w){re.escape(w)}") for w in words]
        def has(text: str) -> bool:
            return all(w in text for w in words) and all(p.search(text) for p in starts)

        for row in saved["events"]:
            title = f"{row[1]} {row[2]}".lower()
            if has(title):
                hits.append(row)
                continue
            # a name among the outcomes: show that outcome and its chance
            found = next((o for o in (row[11] if len(row) > 11 else ()) if has(f"{title} {o[0].lower()}")), None)
            if found:
                hits.append([*row[:8], found[0], found[1], row[10]])
    fields = ("venue", "title", "subtitle", "url", "category", "volume", "ends", "markets", "label", "price", "both")
    return {
        "at": saved["at"],
        "searched": len(saved["events"]),
        "total": len(hits),
        "results": [{**dict(zip(fields, r)), "venue": "polymarket" if r[0] == "p" else "kalshi", "both": bool(r[10])} for r in hits[:limit]],
    }


@router.get("/news")
async def news(title: str = Query(..., min_length=3, max_length=200)) -> Dict[str, Any]:
    """Recent headlines about a market."""
    articles = await get_news_fetcher().get_news_for_market(title, limit=3)
    return {"articles": [a.model_dump(mode="json") for a in articles]}


@router.get("/status")
async def status(request: Request) -> Dict[str, Any]:
    """How this deployment runs and how its sources are doing."""
    s = scanner(request)
    saved = await s.saved("board")
    if saved is None:
        raise HTTPException(503, "No sweep has finished yet")
    return {"status": "ok", "swept_at": saved["at"], "counts": saved.get("counts"), "sweep_calls": saved.get("calls"), **s.health()}


@router.get("/health")
async def health() -> Dict[str, str]:
    return {"status": "healthy"}
