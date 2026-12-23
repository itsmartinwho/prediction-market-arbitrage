"use client";
import { memo, useMemo, useState } from "react";
import { count, dollars, percent, short, tidy } from "@/lib/format";
import { nameOfBasket } from "@/lib/names";
import { yearly, type Quote } from "@/lib/price";
import type { Basket } from "@/lib/types";
import { catchOf, FAMILY, FAMILY_NAME, type Family } from "@/lib/words";
import { BetMap } from "./BetMap";
import { Face } from "./Face";
import { Coins, Down, Hourglass, Shield, Trend, Up, Warn } from "./Icons";

export interface Priced {
  basket: Basket;
  quote: Quote;
}
type Sort = "keep" | "year" | "soon";

const sorters: Record<Sort, (p: Priced) => number> = {
  keep: (p) => -p.quote.profit,
  year: (p) => -(yearly(p.quote, p.basket.days) ?? -1),
  soon: (p) => p.basket.days ?? 1e9,
};
const HEADS = [["keep", "What you keep", Coins], ["year", "What it comes to over a year", Trend], ["soon", "When your money is back", Hourglass]] as const;
const ROWS = 7;

/** The same bet as a small note, cut to scale. */
function MiniNote({ quote }: { quote: Quote }) {
  return (
    <span className="mini" aria-hidden>
      {quote.fills.map((f) => <i key={f.slot} className={f.leg.venue} style={{ flexGrow: f.cost / quote.back }} />)}
      <i className="keep" style={{ flexGrow: quote.profit / quote.back }} />
    </span>
  );
}

/** The three kinds of bet, drawn as the tickets they are made of. */
const FAMILY_ART: Record<Family, React.ReactNode> = {
  pair: <><rect x="2" y="5" width="9" height="14" rx="1" className="k" /><rect x="13" y="5" width="13" height="14" rx="1" className="p" /></>,
  order: <><rect x="2" y="5" width="24" height="14" rx="1" className="p" opacity=".35" /><rect x="2" y="9" width="14" height="6" rx="1" className="p" /></>,
  set: <>{[2, 8.2, 14.4, 20.6].map((x) => <rect key={x} x={x} y="5" width="5" height="14" rx="1" className="p" />)}</>,
};

function Row({ item, chosen, hot, onChoose, onHover, nested, more, open, onOpen }: { item: Priced; chosen: boolean; hot: boolean; onChoose: (id: string) => void; onHover: (id: string | null) => void; nested?: boolean; more?: number; open?: boolean; onOpen?: () => void }) {
  const { basket, quote } = item;
  const { who, what } = nameOfBasket(basket.title, basket.group_title);
  const year = yearly(quote, basket.days);
  return (
    <li className={`bet${chosen ? " chosen" : ""}${hot ? " hot" : ""}${nested ? " nested" : ""}`} onPointerEnter={() => onHover(basket.id)} onPointerLeave={() => onHover(null)}>
      <button className="face" title={tidy(basket.title)} onClick={() => onChoose(basket.id)} aria-pressed={chosen}>
        <Face src={basket.image} about={basket.title} size={nested ? 32 : 42} lit={chosen || hot} />
        <span className="name"><b>{who}{basket.play && <i className="playing" />}</b>{what && <small>{what}</small>}</span>
        <MiniNote quote={quote} />
        <span className="num keep">{dollars(quote.profit)}</span>
        <span className="num">{year === null || basket.days === 0 ? "–" : percent(year)}</span>
        <span className="num">{basket.days === null ? "–" : short(basket.days)}</span>
      </button>
      {more ? <button className="others" onClick={onOpen} aria-expanded={open} aria-label={`${more} more on this`}>+{more}</button> : null}
    </li>
  );
}

export const Bets = memo(function Bets({ items, ready, chosen, onChoose }: { items: Priced[]; ready: boolean; chosen: string | null; onChoose: (id: string) => void }) {
  const [trap, setTrap] = useState(false);
  const [family, setFamily] = useState<Family | null>(null);
  const [sort, setSort] = useState<Sort>("keep");
  const [all, setAll] = useState(false);
  const [open, setOpen] = useState<string | null>(null);
  const [hover, setHover] = useState<string | null>(null);

  // A bet with a catch is not a sure one, so it never sits among them.
  const [sure, caught] = useMemo(() => {
    const has = (p: Priced) => Boolean(catchOf(p.basket, p.quote));
    return [items.filter((p) => !has(p)), items.filter(has)];
  }, [items]);
  const side = trap ? caught : sure;
  const kept = useMemo(() => (family ? side.filter((p) => FAMILY[p.basket.kind] === family) : side), [side, family]);
  const groups = useMemo(() => {
    const by = new Map<string, Priced[]>();
    for (const p of [...kept].sort((a, b) => sorters[sort](a) - sorters[sort](b))) by.set(p.basket.group, [...(by.get(p.basket.group) ?? []), p]);
    return [...by.values()];
  }, [kept, sort]);
  const shown = all ? groups : groups.slice(0, ROWS);
  const left = groups.length - ROWS;
  const pick = (to: boolean) => {
    setTrap(to);
    setFamily(null);
    setAll(false);
  };

  return (
    <section className="bets" id="bets">
        <div className="tabs" role="group" aria-label="Bets">
          <button aria-pressed={!trap} onClick={() => pick(false)} data-tip="Every outcome pays back more than the cost"><Shield size={24} />Sure<b>{ready && count(sure.length)}</b></button>
          <button aria-pressed={trap} className="trap" onClick={() => pick(true)} data-tip="The two exchanges’ rules differ, so you could lose"><Warn size={23} />Risky<b>{ready && count(caught.length)}</b></button>
        </div>
      <div className="split">
        <div className="ledger">
          <div className="heads">
            <div className="kinds" role="group" aria-label="Kind of bet">
              {(["pair", "order", "set"] as const).filter((f) => side.some((p) => FAMILY[p.basket.kind] === f)).map((f) => (
                <button key={f} aria-pressed={family === f} aria-label={FAMILY_NAME[f]} data-tip={family === f ? undefined : FAMILY_NAME[f]} onClick={() => setFamily(family === f ? null : f)}><svg width="28" height="24" viewBox="0 0 28 24" aria-hidden>{FAMILY_ART[f]}</svg>{family === f && <span>{FAMILY_NAME[f]}</span>}</button>
              ))}
            </div>
            {HEADS.map(([key, name, Icon]) => <button key={key} className="num" aria-pressed={sort === key} aria-label={name} data-tip={name} onClick={() => setSort(key)}><Icon size={20} /></button>)}
          </div>
          <ol>
            {shown.map(([first, ...others]) => {
              const id = first.basket.group;
              const row = (p: Priced, nested?: boolean) => <Row key={p.basket.id} item={p} nested={nested} chosen={p.basket.id === chosen} hot={p.basket.id === hover} onChoose={onChoose} onHover={setHover} {...(!nested && others.length ? { more: others.length, open: open === id, onOpen: () => setOpen(open === id ? null : id) } : {})} />;
              return [row(first), ...(open === id ? others.map((p) => row(p, true)) : [])];
            })}
          </ol>
          {left > 0 && <button className="all" aria-expanded={all} aria-label={all ? "Show fewer" : `Show ${left} more`} onClick={() => setAll(!all)}>{all ? <Up size={18} /> : <>+{count(left)}<Down size={18} /></>}</button>}
          {!ready && Array.from({ length: ROWS }, (_, i) => <div key={i} className="waiting" aria-hidden />)}
          {ready && groups.length === 0 && <p className="empty">None right now.</p>}
        </div>
        <BetMap items={kept} chosen={chosen} hover={hover} onHover={setHover} onChoose={onChoose} />
      </div>
    </section>
  );
});
