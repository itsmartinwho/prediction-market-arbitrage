"""Sweep both exchanges and write the results.

    python -m app.jobs.sweep --to data            one pass (the scheduled job)
    python -m app.jobs.sweep --to data --every 600    a pass every 10 minutes

With --record the pass also goes into the history. The local server records
by itself, more often, and leaves the flag out.
"""
from __future__ import annotations

import argparse
import asyncio
import logging
import time
from pathlib import Path

from app.clients.kalshi import Kalshi
from app.clients.polymarket import Polymarket
from app.core.record import Recorder
from app.core.store import Store
from app.core.sweep import run

logger = logging.getLogger("sweep")

FEES_EVERY = 86400.0
HALF_IS_WORSE = 6 * 3600.0


async def once(store: Store, record: bool) -> None:
    polymarket, kalshi = Polymarket(), Kalshi()
    try:
        fees = await store.load("fees", max_age=0)
        if not fees or time.time() - fees["at"] > FEES_EVERY:
            try:
                fees = {"at": time.time(), "kalshi": await kalshi.load_fees()}
                store.save("fees", fees)
            except Exception as e:
                logger.warning("Keeping the last fee list: %s", e)
        kalshi.fee_multipliers = (fees or {}).get("kalshi") or {}
        previous = await store.load("board", max_age=0)
        result = await run(polymarket, kalshi, previous)
        if record:
            recorder = Recorder(await store.load("history", max_age=0))
            recorder.note(result.reading.sure, result.settled(recorder.open_ids()), result.at, pulse=not (result.down or result.reading.errors))
            store.save("history", recorder.to_dict())
        calls = {}
        for upstream in (*polymarket.upstreams, *kalshi.upstreams):
            calls[upstream.base_url] = dict(upstream.stats)
        store.save("board", {**result.board, "calls": calls})
        for name, value in (("field", result.field), ("markets", result.markets), ("search", result.search)):
            last = await store.load(name, max_age=0) if result.down else None
            if last and result.at - last["at"] < HALF_IS_WORSE:
                continue  # all of both exchanges, a little old, over half of it new
            store.save(name, value)
        logger.info("Calls: %s", calls)
    finally:
        await polymarket.close()
        await kalshi.close()


async def main(folder: Path, url: str, every: float, record: bool) -> None:
    store = Store(folder=folder, url=url or None)
    while True:
        began = time.time()
        try:
            await once(store, record)
        except Exception:
            logger.exception("This pass failed")
            if not every:
                raise SystemExit(1)
        if not every:
            return
        await asyncio.sleep(max(30.0, every - (time.time() - began)))


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--to", type=Path, required=True, help="folder to write to")
    parser.add_argument("--from-url", default="", help="where the last run's files are, if not in the folder")
    parser.add_argument("--every", type=float, default=0, help="seconds between passes; 0 for one pass")
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    asyncio.run(main(args.to, args.from_url, args.every, args.record))
