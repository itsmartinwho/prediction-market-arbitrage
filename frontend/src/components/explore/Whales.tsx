"use client";
import { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { getTrades } from "@/lib/api";
import { ago, compactDollars, dollars, lasted, price, tidy } from "@/lib/format";
import { useWidth } from "@/lib/hooks";
import { nameOf } from "@/lib/names";
import type { Trade } from "@/lib/types";
import { Face } from "../Face";
import { Down, Fall, TopicIcon, Up } from "../Icons";
import { useTip } from "../Tip";
import { ART, type PanelProps } from "./kit";

const ROWS = 6;
const FACES = 12;
const NONE: Trade[] = [];

function useTrades() {
  const query = useQuery({ queryKey: ["trades"], queryFn: getTrades, refetchInterval: 20_000 });
  // At 99¢ the question is settled and money is only being moved out.
  const trades = useMemo(() => query.data?.trades.filter((t) => t.price < 0.985 && t.price > 0.015).sort((a, b) => b.at - a.at) ?? NONE, [query.data]);
  return { ...query, trades };
}

const trader = (name: string) => (/^0x.{12}/.test(name) ? `${name.slice(0, 8)}…` : name);
const bought = (t: Trade) => `${t.outcome || "Combo"} ${price(t.price)}`;

export function WhalesMini() {
  const { trades } = useTrades();
  const last = trades.slice(0, 9).reverse();
  const top = Math.max(0, ...trades.map((t) => t.dollars));
  return (
    <>
      <svg {...ART} aria-hidden>
        {last.map((t, i) => <circle key={t.id} className={`wh-dot ${t.side}`} cx={8 + i * 11} cy={31 - t.price * 24} r={Math.max(2.5, 7.5 * Math.sqrt(t.dollars / Math.max(...last.map((l) => l.dollars))))} />)}
      </svg>
      <b>{top ? compactDollars(Math.round(top / 1000) * 1000) : "–"}</b>
    </>
  );
}

/** The ids that were not there at the refresh before. */
function useFresh(data: unknown, trades: Trade[]) {
  const [seen, setSeen] = useState<{ data: unknown; ids: Set<string>; fresh: Set<string> }>();
  if (data && seen?.data !== data) {
    const ids = new Set(trades.map((t) => t.id));
    setSeen({ data, ids, fresh: new Set(seen ? trades.filter((t) => !seen.ids.has(t.id)).map((t) => t.id) : []) });
  }
  return seen?.fresh;
}

function Picture({ trades, fresh, now }: { trades: Trade[]; fresh?: Set<string>; now: number }) {
  const [ref, width] = useWidth(720);
  const { setTip, node } = useTip();
  const height = width > 520 ? 440 : 340;
  const scale = Math.min(width > 520 ? 11 : 8, (width > 520 ? 38 : 27) / Math.sqrt(Math.max(5000, ...trades.map((t) => t.dollars)) / 5000));
  const r = (t: Trade) => scale * Math.sqrt(t.dollars / 5000);
  const pad = { l: 44, r: 30, t: 30, b: 32 };
  const start = trades.length ? trades[trades.length - 1].at : now - 3600;
  const x = (at: number) => pad.l + 24 + ((at - start) / Math.max(60, now - start)) * (width - pad.l - 24 - pad.r);
  const y = (p: number) => height - pad.b - p * (height - pad.t - pad.b);
  const placed: { cx: number; cy: number; r: number }[] = [];
  const marks = [...trades].sort((a, b) => b.dollars - a.dollars).map((t) => {
    const m = { t, cx: x(t.at), cy: y(t.price), r: r(t) };
    const pictured = placed.length < FACES && m.r >= 11 && placed.every((o) => Math.hypot(o.cx - m.cx, o.cy - m.cy) > o.r + m.r + 6);
    if (pictured) placed.push(m);
    return { ...m, pictured };
  });
  const show = ({ t, cx, cy, r }: (typeof marks)[number]) =>
    setTip({ x: cx, y: cy - r, lines: <><b>{nameOf(t.title).who}</b><span>{t.side === "buy" ? "Bought" : "Sold"} {bought(t)}</span><span className="pair"><em>{dollars(t.dollars)}</em>{ago(t.at, now)}</span><span>{trader(t.trader)}</span></> });
  const open = (t: Trade) => window.open(t.url, "_blank", "noopener");
  return (
    <figure className="chart">
      <div className="plot" ref={ref} style={{ height }} onPointerLeave={() => setTip(null)}>
        <svg width={width} height={height} role="img" aria-label="Trades of $5,000 or more: time across, price up, circle size by dollars, filled for buys and hollow for sells">
          {[0, 0.5, 1].map((p) => <g key={p}><line className="grid" x1={pad.l} x2={width} y1={y(p)} y2={y(p)} /><text x={pad.l - 10} y={y(p) + 5} textAnchor="end">{p * 100}¢</text></g>)}
          {trades.length > 0 && <><text x={pad.l} y={height - 6}>{lasted(now - start)} ago</text><text x={width} y={height - 6} textAnchor="end">now</text></>}
          {marks.filter((m) => !m.pictured).map((m) => <circle key={m.t.id} className={`wh-dot ${m.t.side}`} cx={m.cx} cy={m.cy} r={m.r} onPointerEnter={() => show(m)} onClick={() => open(m.t)} />)}
        </svg>
        {marks.filter((m) => m.pictured).map((m) => (
          <button key={m.t.id} tabIndex={-1} aria-hidden className={`wh-face ${m.t.side}`} style={{ left: m.cx - m.r, top: m.cy - m.r }} onPointerEnter={() => show(m)} onClick={() => open(m.t)}>
            <Face src={m.t.image} about={m.t.title} size={m.r * 2} />
          </button>
        ))}
        {marks.filter((m) => fresh?.has(m.t.id)).map((m) => <i key={m.t.id} className="wh-splash" style={{ left: m.cx - m.r, top: m.cy - m.r, width: m.r * 2, height: m.r * 2 }} />)}
        {node}
      </div>
    </figure>
  );
}

export function WhalesPanel({ now }: PanelProps) {
  const { trades, data, isError } = useTrades();
  const fresh = useFresh(data, trades);
  const [all, setAll] = useState(false);
  const left = trades.length - ROWS;
  if (isError && !data) return <p className="empty">Polymarket is not answering.</p>;
  return (
    <div className="wh">
      <Picture trades={trades} fresh={fresh} now={now} />
      <div>
        <ol className={`wh-list${all ? " long" : ""}`}>
          {(all ? trades : trades.slice(0, ROWS)).map((t) => {
            const { who } = nameOf(t.title);
            const buy = t.side === "buy";
            return (
              <li key={t.id} className={fresh?.has(t.id) ? "new" : ""}>
                <a className="wh-go" href={t.url} target="_blank" rel="noopener noreferrer" title={tidy(t.title)}>
                  <Face src={t.image} about={t.title} size={44} />
                  <span className="name"><b>{who}</b><small>{bought(t)}</small></span>
                  <strong>{compactDollars(t.dollars)}</strong>
                  <span className={`wh-way ${t.side}`} role="img" aria-label={buy ? "Bought" : "Sold"}>{buy ? <Up size={16} /> : <Fall size={16} />}</span>
                </a>
                <a className="wh-who" href={t.trader_url} target="_blank" rel="noopener noreferrer" data-tip={trader(t.trader)} aria-label={`Trader ${trader(t.trader)}, ${ago(t.at, now)}`}>
                  <small>{lasted(Math.max(1, now - t.at))}</small><TopicIcon topic="person" size={17} />
                </a>
              </li>
            );
          })}
        </ol>
        {left > 0 && <button className="all" aria-expanded={all} aria-label={all ? "Show fewer" : `Show ${left} more`} onClick={() => setAll(!all)}>{all ? <Up size={18} /> : <>+{left}<Down size={18} /></>}</button>}
      </div>
    </div>
  );
}
