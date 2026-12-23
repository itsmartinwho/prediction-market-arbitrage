"use client";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { getMarkets } from "@/lib/api";
import { count, percent, tidy, VENUE } from "@/lib/format";
import { nameOf } from "@/lib/names";
import type { MarketRow, Venue as VenueName } from "@/lib/types";
import { Face } from "../Face";
import { Down, Fall, Up, Venue } from "../Icons";
import { Detail } from "./Detail";
import { ART, type PanelProps } from "./kit";

const ROWS = 6;

interface Mark {
  venue: VenueName;
  price: number;
}
/** A market as it is drawn: where it sits on the 0 to 100 line, and the one figure. */
interface Drawn {
  row: MarketRow;
  size: number;
}
interface Gap extends Drawn {
  marks: [Mark, Mark];
}
interface Move extends Drawn {
  from: number;
  to: number;
  up: boolean;
}

const useMarkets = () => useQuery({ queryKey: ["markets"], queryFn: getMarkets, refetchInterval: 60_000 });

/** The two exchanges' odds, lower first, the widest gap first. */
function gaps(rows: MarketRow[] = []): Gap[] {
  return rows
    .flatMap((row) => {
      const { price, twin } = row;
      if (price === null || twin?.price == null) return [];
      const marks: [Mark, Mark] = [{ venue: row.venue, price }, { venue: twin.venue, price: twin.price }];
      marks.sort((a, b) => a.price - b.price);
      return [{ row, marks, size: marks[1].price - marks[0].price }];
    })
    .sort((a, b) => b.size - a.size);
}

function moves(rows: MarketRow[] = [], venue: VenueName | null = null): Move[] {
  return rows
    .flatMap((row) => {
      const { price, change } = row;
      if (price === null || !change || (venue && row.venue !== venue)) return [];
      return [{ row, from: Math.min(1, Math.max(0, price - change)), to: price, up: change > 0, size: Math.abs(change) }];
    })
    .sort((a, b) => b.size - a.size);
}

const odds = (p: number) => percent(p, p < 0.1 || p > 0.9 ? 1 : 0);
const points = (size: number) => (size < 0.0995 ? (size * 100).toFixed(1) : count(size * 100));
const at = (p: number) => `${p * 100}%`;
const from = (p: number) => ({ "--from": at(p) }) as React.CSSProperties;

function GapTrack({ marks, size, widest }: Gap & { widest: number }) {
  const [low, high] = marks;
  const middle = from((low.price + high.price) / 2);
  return (
    <span className="scale">
      <i className="bar-of" style={{ ...middle, left: at(low.price), width: at(size), height: 4 + (size / widest) * 10 }} />
      {marks.map((m, i) => (
        <span key={m.venue} className={`at ${m.venue} ${i ? "after" : "before"}`} style={{ ...middle, left: at(m.price) }} data-tip={VENUE[m.venue]}>
          <Venue venue={m.venue} size={22} /><em>{odds(m.price)}</em>
        </span>
      ))}
    </span>
  );
}

function MoveTrack({ row, from: was, to, up }: Move) {
  const start = from(was);
  return (
    <span className={`scale ${up ? "up" : "down"}`}>
      <i className="shaft" style={{ ...start, left: at(Math.min(was, to)), width: at(Math.abs(to - was)) }} />
      <span className="was" style={{ left: at(was) }} data-tip={`A day ago ${odds(was)}`}><i /></span>
      <span className={`at ${row.venue} ${up ? "after" : "before"}`} style={{ ...start, left: at(to) }} data-tip={VENUE[row.venue]}>
        <Venue venue={row.venue} size={22} /><em>{odds(to)}</em>
      </span>
    </span>
  );
}

interface Line extends Drawn {
  says: string;
  track: React.ReactNode;
  figure: React.ReactNode;
}

function List({ lines, now, loading }: { lines: Line[]; now: number; loading: boolean }) {
  const [open, setOpen] = useState<string | null>(null);
  const [all, setAll] = useState(false);
  const more = lines.length - ROWS;
  return (
    <div className="rows">
      <div className="rows-ticks" aria-hidden><span className="track"><span className="scale">{[0, 0.5, 1].map((p) => <i key={p} style={{ left: at(p) }} />)}</span></span></div>
      <ol>
        {loading && Array.from({ length: ROWS }, (_, i) => <li key={i} className="waiting" aria-hidden />)}
        {(all ? lines : lines.slice(0, ROWS)).map(({ row, says, track, figure }) => {
          const { who, what } = nameOf(row.title, row.label);
          const shown = open === row.key;
          return (
            <li key={row.key}>
              <button aria-expanded={shown} aria-label={`${who}${what ? `, ${what}` : ""}: ${says}`} onClick={() => setOpen(shown ? null : row.key)}>
                <Face src={row.image} about={row.title} size={42} lit={shown} />
                <span className="name" title={tidy(row.title)}><b>{who}</b>{what && <small>{what}</small>}</span>
                <span className="track">{track}</span>
                {figure}
              </button>
              {shown && <Detail row={row} now={now} face={false} />}
            </li>
          );
        })}
      </ol>
      {more > 0 && <button className="all" aria-expanded={all} aria-label={all ? "Show fewer" : `Show ${more} more`} onClick={() => setAll(!all)}>{all ? <Up size={18} /> : <>+{count(more)}<Down size={18} /></>}</button>}
      {!loading && lines.length === 0 && <p className="empty">None right now.</p>}
    </div>
  );
}

export function ApartPanel({ now }: PanelProps) {
  const query = useMarkets();
  const rows = gaps(query.data?.apart);
  const lines = rows.map((g) => ({
    ...g,
    says: `${g.marks.map((m) => `${VENUE[m.venue]} ${odds(m.price)}`).join(", ")}, ${points(g.size)} points apart`,
    track: <GapTrack {...g} widest={rows[0].size} />,
    figure: <span className="figure-of gap" data-tip="Points apart"><b>{points(g.size)}</b><small>pts</small></span>,
  }));
  return <List lines={lines} now={now} loading={!query.data} />;
}

export function MovingPanel({ now, venue }: PanelProps) {
  const query = useMarkets();
  const lines = moves(query.data?.movers, venue).map((m) => ({
    ...m,
    says: `${VENUE[m.row.venue]} ${odds(m.to)}, ${m.up ? "up" : "down"} ${points(m.size)} points in a day`,
    track: <MoveTrack {...m} />,
    figure: <span className={`figure-of ${m.up ? "up" : "down"}`} data-tip="Points in a day">{m.up ? <Up size={22} /> : <Fall size={22} />}<b>{points(m.size)}</b></span>,
  }));
  return <List lines={lines} now={now} loading={!query.data} />;
}

export function ApartMini() {
  const [widest] = gaps(useMarkets().data?.apart);
  if (!widest) return <><svg {...ART} /><b>&nbsp;</b></>;
  const x = (p: number) => 8 + p * (ART.width - 16);
  const [low, high] = widest.marks;
  return (
    <>
      <svg {...ART} className="apart-mini" aria-hidden>
        <path d={`M8 19H${ART.width - 8}`} className="line" />
        <path d={`M${x(low.price)} 19H${x(high.price)}`} className="between" />
        {widest.marks.map((m, i) => <g key={m.venue} transform={`translate(${x(m.price) - 7} ${i ? 23 : 1})`}><Venue venue={m.venue} size={14} /></g>)}
      </svg>
      <b>{points(widest.size)} pts</b>
    </>
  );
}

export function MovingMini() {
  const top = moves(useMarkets().data?.movers).slice(0, 5);
  if (!top.length) return <><svg {...ART} /><b>&nbsp;</b></>;
  return (
    <>
      <svg {...ART} className="moving-mini" aria-hidden>
        <path d={`M2 19H${ART.width - 2}`} className="line" />
        {top.map((m, i) => {
          const x = 12 + i * 20;
          const way = m.up ? -1 : 1;
          const tip = 19 + way * Math.max(6, (m.size / top[0].size) * 17);
          return <path key={m.row.key} className={m.up ? "up" : "down"} style={{ animationDelay: `${i * 70}ms` }} d={`M${x} 19V${tip}M${x - 5} ${tip - way * 5}L${x} ${tip}L${x + 5} ${tip - way * 5}`} />;
        })}
      </svg>
      <b>{top[0].up ? "+" : "−"}{points(top[0].size)} pts</b>
    </>
  );
}
