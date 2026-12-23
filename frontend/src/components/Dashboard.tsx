"use client";
import { useCallback, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { getBoard } from "@/lib/api";
import { ago, count, lasted } from "@/lib/format";
import { useNow } from "@/lib/hooks";
import { useLiveBooks, withLiveOffers } from "@/lib/live";
import { quoteFor } from "@/lib/price";
import { catchOf } from "@/lib/words";
import { Amount, AMOUNTS } from "./Amount";
import { Bets, type Priced } from "./Bets";
import { Explore } from "./explore/Explore";
import { Funnel } from "./Funnel";
import { Header } from "./Header";
import { Hero } from "./Hero";
import { Hints } from "./Hints";

export function Dashboard() {
  const now = useNow(1000);
  const minute = Math.floor(now / 60) * 60; // what does not count seconds need not draw every second
  const [amount, setAmount] = useState(4);
  const [picked, setPicked] = useState<string | null>(null);
  const stage = useRef<HTMLDivElement>(null);
  // The first answer can be a kept one: then ask again as soon as the new one is there.
  const query = useQuery({
    queryKey: ["board"],
    queryFn: getBoard,
    refetchInterval: ({ state }) => (state.data && state.dataUpdateCount < 4 && Date.now() / 1000 - state.data.at > 60 ? 4_000 : 20_000),
  });
  const board = query.data;
  const swept = Boolean(board?.swept_at); // a fresh install has nothing to show before its first pass
  const budget = AMOUNTS[amount];

  // Without the live feed: what the last answer comes to at this amount.
  const still = useMemo<Priced[]>(() => {
    const out: Priced[] = [];
    for (const basket of board?.gaps ?? []) {
      const quote = quoteFor(basket, budget);
      if (quote && quote.profit > 0) out.push({ basket, quote });
    }
    return out.sort((a, b) => b.quote.profit - a.quote.profit);
  }, [board, budget]);

  const watched = useMemo(() => {
    const first = still.slice(0, 25);
    const chosen = still.find((p) => p.basket.id === picked);
    return [...first, ...(chosen ? [chosen] : [])].flatMap((p) => p.basket.slots.flatMap((s) => s.legs.filter((l) => l.venue === "polymarket").map((l) => l.book)));
  }, [still, picked]);
  const { books, on } = useLiveBooks(watched);
  const items = useMemo<Priced[]>(() => {
    if (!on) return still;
    const out: Priced[] = [];
    for (const p of still) {
      const basket = withLiveOffers(p.basket, books);
      const quote = basket === p.basket ? p.quote : quoteFor(basket, budget);
      if (quote && quote.profit > 0) out.push({ basket, quote });
    }
    return out;
  }, [still, books, on, budget]);

  // The best stays put while it lasts; bets in play move too fast to lead.
  const [sure, trapped] = useMemo(() => {
    const calm = (list: Priced[]) => [...list.filter((p) => !p.basket.play), ...list.filter((p) => p.basket.play)];
    return [calm(items.filter((p) => !catchOf(p.basket, p.quote))), calm(items.filter((p) => catchOf(p.basket, p.quote)))];
  }, [items]);
  const ranked = trapped.some((p) => p.basket.id === picked) || !sure.length ? trapped : sure;
  const place = Math.max(0, ranked.findIndex((p) => p.basket.id === picked));
  const hero = ranked[place];

  const choose = useCallback((id: string) => {
    setPicked(id);
    stage.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, []);
  const open = useMemo(() => new Set(items.map((p) => p.basket.id)), [items]);
  const c = board?.counts ?? {};
  const markets = (c.polymarket_markets ?? 0) + (c.kalshi_markets ?? 0);

  return (
    <>
      <Header board={board} failed={query.isError} live={on} now={now} />
      <main className="page" id="top">
        <div className="lead" ref={stage}>
          <Amount step={amount} onStep={setAmount} most={hero ? hero.basket.cost : null} />
        </div>

        {hero ? (
          <Hero key={hero.basket.id} basket={hero.basket} quote={hero.quote} now={minute} many={ranked.length > 1}
            onStep={(by) => setPicked(ranked[(place + by + ranked.length) % ranked.length].basket.id)} />
        ) : (
          <div className={`hero blank${query.isError ? " failed" : ""}`}>
            {!query.isError && !swept && <svg className="cutting" width="168" height="72" viewBox="0 0 168 72" aria-hidden><rect y="6" width="20" height="60" rx="2" className="k" /><rect x="20" y="6" width="126" height="60" rx="2" className="p" /><rect x="146" y="6" width="22" height="60" rx="2" className="c" /></svg>}
            {query.isError && <p>The exchanges are not answering. Trying again.</p>}
            {board && !query.isError && <p>{swept ? "Nothing open this minute." : "Reading every open market. This takes a minute or two."}</p>}
          </div>
        )}

        <Bets items={items} ready={swept} chosen={hero?.basket.id ?? null} onChoose={choose} />
        <Explore now={now} board={board} open={open} sure={sure.length} onChoose={choose} />
      </main>

      <footer className="page foot">
        {board ? (
          <details>
            <summary data-tip="Open markets checked"><span className="sweep" aria-hidden /><b>{count(markets)}</b> markets{board.swept_at ? `, ${ago(board.swept_at, now)}` : ""}</summary>
            <Funnel board={board} caught={trapped.length} sure={sure.length} />
            <ul className="notes">
              <li>Prices are what the order books would fill, level by level, with each exchange’s fee, read in {lasted(c.seconds ?? 0)}.</li>
              <li>Elections, awards and other worded questions are paired only after both sets of rules were read. Games and thresholds are paired by their dates, teams and lines.</li>
              {board.held.length > 0 && <li>Held back as too good to be true: {board.held.map((h) => h.title).join("; ")}.</li>}
              <li>Both sides have to be bought before either price moves. Moving money in and out of an exchange can cost more.</li>
              <li>This page only reads public data. It cannot place an order. Not financial advice.</li>
            </ul>
          </details>
        ) : <span />}
        <a href="https://jjmartin.co">JJ Martin Quesada</a>
      </footer>
      <Hints />
    </>
  );
}
