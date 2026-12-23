"use client";
import { useEffect, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { getSearch } from "@/lib/api";
import { compactDollars, percent, VENUE } from "@/lib/format";
import { nameOf } from "@/lib/names";
import type { Board } from "@/lib/types";
import { Close, GitHub, Glass, Venue } from "./Icons";

function Search() {
  const [text, setText] = useState("");
  const [asked, setAsked] = useState("");
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    const timer = window.setTimeout(() => setAsked(text.trim()), 220);
    return () => window.clearTimeout(timer);
  }, [text]);
  useEffect(() => {
    const away = (e: PointerEvent) => !box.current?.contains(e.target as Node) && setOpen(false);
    document.addEventListener("pointerdown", away);
    return () => document.removeEventListener("pointerdown", away);
  }, []);
  const found = useQuery({ queryKey: ["search", asked], queryFn: ({ signal }) => getSearch(asked, signal), enabled: asked.length > 1, refetchInterval: false, placeholderData: (p) => p });
  const show = open && asked.length > 1 && found.data;
  const begin = () => {
    setOpen(true);
    input.current?.focus();
  };
  const keys = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") {
      box.current?.querySelector<HTMLElement>(".glass")?.focus();
      setOpen(false);
    }
    const step = e.key === "ArrowDown" ? 1 : e.key === "ArrowUp" ? -1 : 0;
    if (!step || !show) return;
    e.preventDefault();
    const stops = [input.current!, ...box.current!.querySelectorAll<HTMLElement>(".hits a")];
    const at = stops.indexOf(document.activeElement as HTMLElement);
    stops[Math.max(0, Math.min(stops.length - 1, at + step))].focus();
  };
  return (
    <div className={`search${open ? " open" : ""}`} ref={box} onKeyDown={keys} onBlur={(e) => e.relatedTarget && !e.currentTarget.contains(e.relatedTarget) && setOpen(false)}>
      <button className="glass" aria-label="Search both exchanges" aria-expanded={open} data-tip={open ? undefined : "Search"} onClick={() => (open ? setOpen(false) : begin())}><Glass size={22} /></button>
      <input ref={input} type="search" value={text} tabIndex={open ? 0 : -1} aria-label="Search both exchanges" onFocus={() => setOpen(true)} onChange={(e) => setText(e.target.value)} />
      {open && text && <button aria-label="Clear" onClick={() => { setText(""); input.current?.focus(); }}><Close size={16} /></button>}
      {show && (
        <div className="hits">
          {found.data!.results.length === 0 && <p>Nothing open by that name.</p>}
          {found.data!.results.map((hit) => {
            const { who, what } = nameOf(hit.title);
            return (
              <a key={hit.url + hit.title} href={hit.url} target="_blank" rel="noopener noreferrer">
                <Venue venue={hit.venue} size={18} />
                <span>{who}{(what || hit.label) && <small>{what || hit.label}</small>}</span>
                <b>{hit.price !== null && (hit.price < 0.005 ? "<1%" : percent(hit.price, 0))}</b>
                <i>{hit.volume > 0 && compactDollars(hit.volume)}</i>
              </a>
            );
          })}
        </div>
      )}
    </div>
  );
}

/** A ring that empties until the prices are read again. */
function Beat({ board, failed, live, now }: { board?: Board; failed: boolean; live: boolean; now: number }) {
  const down = board ? (["polymarket", "kalshi"] as const).filter((v) => !board.sources[v].ok) : [];
  const age = board ? Math.max(0, Math.round(now - board.at)) : null;
  const old = age === null ? failed : age > 90;
  const said = down.length ? `${VENUE[down[0]]} is not answering` : age === null ? (failed ? "No answer" : "Reading prices") : old ? `Prices are ${Math.round(age / 60)} min old` : `Prices read ${age} s ago${live ? ", Polymarket live" : ""}`;
  return (
    <span className={`beat${down.length || old ? " down" : ""}`} data-tip={said} tabIndex={0} role="img" aria-label={said}>
      {down.length ? <Venue venue={down[0]} size={16} /> : null}
      <svg width="24" height="24" viewBox="0 0 24 24" aria-hidden><circle cx="12" cy="12" r="9" className="track" /><circle key={board?.at} cx="12" cy="12" r="9" className="left" pathLength={100} /><circle cx="12" cy="12" r="4" className="heart" /></svg>
    </span>
  );
}

export function Header({ board, failed, live, now }: { board?: Board; failed: boolean; live: boolean; now: number }) {
  return (
    <header className="top">
      <div className="page">
        <a className="mark" href="#top">
          <svg width="34" height="24" viewBox="0 0 34 24" aria-hidden><rect x="0" y="3" width="18" height="18" rx="1.5" className="polymarket" /><rect x="19.5" y="3" width="7" height="18" rx="1.5" className="kalshi" /><rect x="29.5" y="0" width="4.5" height="18" rx="1.2" className="keep" /></svg>
          <span>Prediction Market Arbitrage</span>
        </a>
        <Search />
        <Beat board={board} failed={failed} live={live} now={now} />
        <a className="code" href="https://github.com/itsmartinwho/prediction-market-arbitrage" aria-label="Code on GitHub" data-tip="Code"><GitHub /></a>
      </div>
    </header>
  );
}
