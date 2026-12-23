"use client";
import { useEffect, useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { getRules } from "@/lib/api";
import { count, date, dollars, duration, percent, price, tidy, VENUE } from "@/lib/format";
import { useMedia, useStill, useWidth } from "@/lib/hooks";
import { nameOfBasket } from "@/lib/names";
import { yearly, type Fill, type Quote } from "@/lib/price";
import type { Basket } from "@/lib/types";
import { catchOf, endings, type Ending } from "@/lib/words";
import { Face } from "./Face";
import { Check, Cross, Down, Hourglass, Left, Out, Receipt, Right, Scales, Trend, Venue, Warn } from "./Icons";
import { layout, Note, stripsOf } from "./Note";
import { Rolling } from "./Rolling";

const SHOWN = 4;
const NAMED = 8; // of the tickets behind those

function Ticket({ fill, pays, lost, back, label, image }: { fill: Fill; pays: boolean; lost: boolean; back: number; label: string; image?: string }) {
  const { leg } = fill;
  return (
    <a className={`ticket ${leg.venue}${pays ? " pays" : ""}`} href={leg.url} target="_blank" rel="noopener noreferrer" data-tip={`${count(fill.size)} at ${price(fill.paid / fill.size)} each`}>
      <span className="where"><Venue venue={leg.venue} size={20} /><span>{VENUE[leg.venue]}</span><Out size={16} /></span>
      <span className="buy"><b className={`side ${leg.side}`}>{leg.buy}</b>{image && <Face src={image} about={label} size={34} lit={pays} />}{label && <span>{label}</span>}</span>
      <strong><Rolling value={fill.cost} format={dollars} /></strong>
      <span className="result" key={String(pays)}>{pays ? <Check size={20} /> : lost ? <Warn size={18} /> : <Cross size={16} />}{pays ? dollars(back) : "$0"}</span>
    </a>
  );
}

function Sums({ quote }: { quote: Quote }) {
  return (
    <table className="sums">
      <thead><tr><th /><th>Shares</th><th>Price</th><th>Fee</th><th>Cost</th></tr></thead>
      <tbody>
        {quote.fills.map((f) => (
          <tr key={f.slot}>
            <td><a href={f.leg.url} target="_blank" rel="noopener noreferrer"><Venue venue={f.leg.venue} size={16} /><b className={`side ${f.leg.side}`}>{f.leg.buy}</b><span>{f.leg.label}</span></a></td>
            <td>{count(f.size)}</td><td>{price(f.paid / f.size)}</td><td>{dollars(f.fee)}</td><td>{dollars(f.cost)}</td>
          </tr>
        ))}
      </tbody>
      <tfoot><tr><td /><td /><td /><td>{dollars(quote.fees)}</td><td>{dollars(quote.cost)}</td></tr></tfoot>
    </table>
  );
}

function RulesOf({ quote }: { quote: Quote }) {
  const pm = quote.fills.find((f) => f.leg.venue === "polymarket")?.leg.id;
  const k = quote.fills.find((f) => f.leg.venue === "kalshi")?.leg.id;
  const rules = useQuery({ queryKey: ["rules", pm, k], queryFn: () => getRules(pm, k), staleTime: 600_000, refetchInterval: false });
  return (
    <div className="sides">
      {(["polymarket", "kalshi"] as const).filter((v) => (v === "polymarket" ? pm : k)).map((venue) => (
        <section key={venue}>
          <h4><Venue venue={venue} /> {rules.data?.[venue]?.question ?? VENUE[venue]}</h4>
          <p>{rules.isPending ? "…" : rules.data?.[venue]?.rules || "Could not be read just now."}</p>
        </section>
      ))}
    </div>
  );
}

/** One way it can end, drawn where a picture says it. */
function EndingFace({ ending, basket }: { ending: Ending; basket: Basket }) {
  const { drawn } = ending;
  if (!drawn) return <span className="said">{ending.label}</span>;
  if ("says" in drawn) return <span className="says-each">{drawn.says.map(([venue, yes]) => <span key={venue} className={yes ? "yes" : "no"}><Venue venue={venue} size={18} />{yes ? <Check size={15} /> : <Cross size={13} />}</span>)}</span>;
  if ("yes" in drawn) return <span className={`verdict ${drawn.yes ? "yes" : "no"}`}><Face src={basket.image} about={basket.title} size={38} lit={drawn.yes} /><i>{drawn.yes ? <Check size={13} /> : <Cross size={12} />}</i></span>;
  const image = basket.slots[drawn.slot]?.image;
  return image && image !== basket.image ? <span className="verdict yes"><Face src={image} about={ending.label} size={38} lit /></span> : <span className="said">{ending.label}</span>;
}

export function Hero({ basket, quote, onStep, now, many: several }: { basket: Basket; quote: Quote; onStep: (by: number) => void; now: number; many: boolean }) {
  const still = useStill();
  const narrow = useMedia("(max-width: 760px)");
  const all = useMemo(() => endings(basket, quote), [basket, quote]);
  const [chosen, setChosen] = useState<number | null>(null);
  const [turn, setTurn] = useState(0);
  const [panel, setPanel] = useState<"sums" | "rules" | null>(null);
  // The dearest tickets first, in an order that prices do not shuffle while one looks.
  const [rank] = useState(() => new Map([...quote.fills].sort((a, b) => b.cost - a.cost).map((f, i) => [f.slot, i])));
  const place = (f: Fill) => rank.get(f.slot) ?? rank.size;
  const order = quote.fills.map((f, i) => ({ f, i })).sort((a, b) => place(a.f) - place(b.f));
  const shown = all.length > 7 ? [...order.slice(0, 6).map(({ i }) => all[i]), all[all.length - 1]] : all;
  const many = shown.length;
  // Each ending is played once, from the one that pays on most of the note and back to it.
  useEffect(() => {
    if (still || chosen !== null || turn >= many) return;
    const timer = window.setTimeout(() => setTurn(turn + 1), 2600);
    return () => window.clearTimeout(timer);
  }, [still, chosen, turn, many]);
  const lit = shown.map((e) => quote.fills.reduce((sum, f, i) => sum + (e.pays[i] ? f.cost : 0), 0));
  const active = (chosen ?? lit.indexOf(Math.max(...lit)) + Math.min(turn, many)) % many;
  const pays = shown[active].pays;
  const trap = catchOf(basket, quote);
  const lost = !pays.some(Boolean);

  const cards = order.length > SHOWN ? order.slice(0, SHOWN - 1) : quote.fills.map((f, i) => ({ f, i }));
  const rest = order.length > SHOWN ? order.slice(SHOWN - 1) : [];

  const alike = rest.every(({ f }) => f.leg.buy === rest[0].f.leg.buy);

  const [ref, width] = useWidth();
  const strips = layout(stripsOf(basket, quote), width);
  const pairUp = narrow && cards.length === 2 && !rest.length;
  const columns = cards.length + (rest.length ? 1 : 0) + 1;
  const gutter = 16;
  const col = (width - gutter * (columns - 1)) / (columns + (rest.length ? 1 : 0)); // the rest take two
  const flow = narrow || (width > 0 && col < 130); // no room for all in one row
  const target = (fill: number | null) => {
    if (fill === null) return { x: width - col, w: col };
    const at = cards.findIndex((c) => c.i === fill);
    return { x: (at >= 0 ? at : cards.length) * (col + gutter), w: at >= 0 ? col : 2 * col };
  };
  const tie = 34;
  const year = yearly(quote, basket.days);
  const { who, what } = nameOfBasket(basket.title, basket.group_title);
  // The subject is already the headline; a ticket only says what sets it apart.
  const labelOf = (f: Fill) => {
    const label = tidy(f.leg.label);
    return basket.kind === "pair" || label === f.leg.buy || label === who || what.includes(label) ? "" : label;
  };
  const pictureOf = (f: Fill) => (labelOf(f) && basket.slots[f.slot].image !== basket.image ? basket.slots[f.slot].image : undefined);
  const tools = [["sums", "What to buy", Receipt], ["rules", "The rules", Scales]] as const;

  return (
    <section className="hero" aria-label="Best open now">
      <header>
        <Face src={basket.image} about={basket.title} size={narrow ? 52 : 64} lit />
        <div className="about">
          <h2 title={tidy(basket.title)}>{who}{trap && <span className="warn" data-tip="With a catch"><Warn size={22} /></span>}{basket.play && <i className="playing" data-tip="In play" />}</h2>
          {what && <p>{what}</p>}
        </div>
        <ul className="facts">
          <li data-tip={basket.ends && basket.days ? `Your money is back on ${date(basket.ends, now)}` : "When your money is back"}><Hourglass size={22} />{basket.days === null ? "Open" : basket.days <= 0 ? "At once" : duration(basket.days)}</li>
          {year !== null && basket.days !== 0 && <li data-tip="What that comes to over a year"><Trend size={22} />{percent(year)}<small>/yr</small></li>}
        </ul>
        {several && <nav aria-label="Other bets">
          <button onClick={() => onStep(-1)} aria-label="Previous"><Left size={24} /></button>
          <button onClick={() => onStep(1)} aria-label="Next"><Right size={24} /></button>
        </nav>}
      </header>

      <Note basket={basket} quote={quote} lit={pays} height={narrow ? 128 : 214} />

      <div className={`ties${flow ? " none" : ""}`} ref={ref} aria-hidden>
        {!flow && (
          <svg width={width} height={tie}>
            {strips.map((s) => {
              const { x: c, w } = target(s.fill);
              const mid = tie / 2;
              return <path key={s.key} className={`${s.ink}${s.fill !== null && pays[s.fill] ? " on" : ""}`} d={`M${s.x} 0C${s.x} ${mid} ${c} ${mid} ${c} ${tie}H${c + w}C${c + w} ${mid} ${s.x + s.w} ${mid} ${s.x + s.w} 0Z`} />;
            })}
          </svg>
        )}
      </div>

      <div className={`tickets${pairUp ? " two" : flow ? " flow" : ""}${pairUp || (!flow && col < 320) ? " tall" : ""}${!flow && col < 180 ? " tight" : ""}`} style={{ gridTemplateColumns: flow ? undefined : `repeat(${cards.length}, 1fr)${rest.length ? " 2fr" : ""} 1fr` }}>
        {cards.map(({ f, i }) => <Ticket key={f.slot} fill={f} pays={pays[i]} lost={lost} back={quote.size} label={labelOf(f)} image={pictureOf(f)} />)}
        {rest.length > 0 && (
          <button className="ticket more" onClick={() => setPanel("sums")}>
            <span className="where">+{rest.length}{alike && <b className={`side ${rest[0].f.leg.side}`}>{rest[0].f.leg.buy}</b>}</span>
            <strong>{dollars(rest.reduce((sum, { f }) => sum + f.cost, 0))}</strong>
            <span className="crowd">
              {rest.slice(0, rest.length > NAMED ? NAMED - 1 : NAMED).map(({ f, i }) => <span key={f.slot} className={pays[i] ? "on" : undefined}>{!alike && <b className={`side ${f.leg.side}`}>{f.leg.buy}</b>}{tidy(f.leg.label)}</span>)}
              {rest.length > NAMED && <span className="on">+{rest.length - NAMED + 1}<Down size={14} /></span>}
            </span>
          </button>
        )}
        <div className="keep">
          <span className="where">{lost ? "You could lose" : "You keep"}</span>
          <strong><Rolling value={lost ? quote.cost : quote.profit} format={dollars} /></strong>
          <span className="result">{lost ? "" : `+${percent(quote.profit / quote.cost)}`}</span>
        </div>
      </div>

      <footer>
        <div className="endings" role="group" aria-label="How it can end">
          {shown.map((e, i) => {
            const bad = trap !== "" && i === many - 1;
            return <button key={i} className={bad ? "trap" : undefined} aria-pressed={i === active} aria-label={e.label} data-tip={e.drawn && !bad ? e.label : undefined} onClick={() => setChosen(i)}>{bad ? <Warn size={20} /> : <EndingFace ending={e} basket={basket} />}</button>;
          })}
        </div>
        {trap && active === many - 1 && <p className="trap">{trap}</p>}
        <div className="tools">
          {tools.map(([key, name, Icon]) => <button key={key} aria-expanded={panel === key} aria-label={name} data-tip={name} onClick={() => setPanel(panel === key ? null : key)}><Icon size={22} /><Down size={14} /></button>)}
        </div>
      </footer>
      {panel === "sums" && <Sums quote={quote} />}
      {panel === "rules" && <RulesOf key={basket.id} quote={quote} />}
    </section>
  );
}
