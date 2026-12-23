"use client";
import { useState } from "react";
import { lasted, tidy, time } from "@/lib/format";
import { useWidth } from "@/lib/hooks";
import type { MarketRow, Venue } from "@/lib/types";
import { Face } from "../Face";
import { useTip } from "../Tip";
import { chance, Opened, said, useMarkets } from "./Busy";
import { ART, type PanelProps } from "./kit";

const DAY = 86_400;
type Live = MarketRow & { ends: number; price: number };

const ending = (rows: MarketRow[], now: number, venue: Venue | null) =>
  rows.filter((r): r is Live => r.price !== null && r.ends !== null && r.ends > now && r.ends - now <= DAY && (!venue || r.venue === venue));

const soonest = (rows: Live[]) => rows.reduce<Live | undefined>((a, r) => (!a || r.ends < a.ends ? r : a), undefined);

export function EndingMini({ now, venue }: PanelProps) {
  const rows = ending(useMarkets().data?.closing ?? [], now, venue);
  const next = soonest(rows);
  return (
    <>
      <svg {...ART} aria-hidden>
        <line className="grid" x1="3" x2={ART.width - 3} y1={ART.height / 2} y2={ART.height / 2} />
        {rows.map((r) => <circle key={r.key} cx={4 + ((r.ends - now) / DAY) * (ART.width - 8)} cy={ART.height - 4 - r.price * (ART.height - 8)} r={r === next ? 3.5 : 2.5} fill={`var(--${r.venue})`} />)}
        <line x1="1" x2="1" y1="2" y2={ART.height - 2} stroke="var(--copper)" strokeWidth="2" />
      </svg>
      <b>{next ? lasted(next.ends - now) : "–"}</b>
    </>
  );
}

interface Area { x0: number; x1: number; y0: number; y1: number }
const hits = (a: Area, b: Area) => a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;

/** The largest get their picture wherever it covers no larger one; the rest are dots. */
function place(rows: Live[], x: (ends: number) => number, y: (p: number) => number, small: boolean) {
  const most = Math.max(1, ...rows.map((r) => r.volume));
  const taken: { cx: number; cy: number; r: number }[] = [];
  return [...rows].sort((a, b) => b.volume - a.volume).map((row) => {
    const cx = x(row.ends);
    const cy = y(row.price);
    const share = Math.sqrt(row.volume / most);
    const r = Math.round((small ? 12 : 15) + share * (small ? 12 : 19));
    const pictured = taken.every((o) => Math.hypot(o.cx - cx, o.cy - cy) > o.r + r + 3);
    if (pictured) taken.push({ cx, cy, r });
    return { row, cx, cy, r: pictured ? r : 5 + Math.round(share * 3), pictured };
  });
}

/** A name under or beside the largest circles, only where there is room for it. */
function labelled(marks: ReturnType<typeof place>, frame: Area) {
  const busy: Area[] = marks.map((m) => ({ x0: m.cx - m.r, x1: m.cx + m.r, y0: m.cy - m.r, y1: m.cy + m.r }));
  const names: { key: string; text: string; x: number; y: number; anchor: "start" | "middle" | "end" }[] = [];
  for (const m of marks) {
    if (names.length === 5 || !m.pictured) continue;
    const who = said(m.row, 0).who;
    const text = who.length > 18 ? `${who.slice(0, 17).trimEnd()}…` : who;
    const w = text.length * 8.2;
    const spots = [
      { x: m.cx, y: m.cy + m.r + 17, anchor: "middle" as const, x0: m.cx - w / 2 },
      { x: m.cx + m.r + 7, y: m.cy + 5, anchor: "start" as const, x0: m.cx + m.r + 7 },
      { x: m.cx - m.r - 7, y: m.cy + 5, anchor: "end" as const, x0: m.cx - m.r - 7 - w },
      { x: m.cx, y: m.cy - m.r - 8, anchor: "middle" as const, x0: m.cx - w / 2 },
    ];
    for (const s of spots) {
      const area = { x0: s.x0, x1: s.x0 + w, y0: s.y - 13, y1: s.y + 4 };
      if (area.x0 < frame.x0 || area.x1 > frame.x1 || area.y0 < frame.y0 || area.y1 > frame.y1 || busy.some((b) => hits(area, b))) continue;
      busy.push(area);
      names.push({ key: m.row.key, text, x: s.x, y: s.y, anchor: s.anchor });
      break;
    }
  }
  return names;
}

/** Decided within a day: when across, the chance now upwards. */
export function EndingPanel({ now, venue }: PanelProps) {
  const [ref, width] = useWidth(0);
  const [chosen, setChosen] = useState<string | null>(null);
  const { setTip, node } = useTip();
  const { data } = useMarkets();
  const narrow = width < 600;
  const height = 460;
  const pad = { l: 46, r: 26, t: 34, b: 34 };
  const floor = height - pad.b;
  const right = width - pad.r;
  // half a minute at a time, so nothing creeps every second
  const from = Math.floor(now / 30) * 30;
  const lead = narrow ? 20 : 32; // room for a circle that ends right away
  const x = (ends: number) => pad.l + lead + (Math.max(0, ends - from) / DAY) * (right - pad.l - lead);
  const y = (p: number) => floor - 22 - p * (floor - 22 - pad.t);
  const rows = width ? ending(data?.closing ?? [], now, venue) : [];
  const marks = place(rows, x, y, narrow);
  const names = labelled(marks, { x0: pad.l, x1: width - 2, y0: 4, y1: floor - 2 });
  const next = soonest(rows)?.key;
  const step = (narrow ? 8 : 4) * 3600;
  const zone = new Date(from * 1000).getTimezoneOffset() * 60;
  const first = Math.ceil((from - zone) / step) * step + zone;
  const ticks = width ? Array.from({ length: DAY / step + 1 }, (_, i) => first + i * step).filter((t) => x(t) > pad.l + 66 && x(t) < right - 26) : [];
  // the page keeps one order, so a mark glides and is not put in again
  const shown = marks.map((m, rank) => ({ ...m, rank })).sort((a, b) => a.row.key.localeCompare(b.row.key));
  return (
    <>
      <div className="plot ending" ref={ref} style={{ height }} onPointerLeave={() => setTip(null)} onBlur={() => setTip(null)}>
        {width > 0 && (
          <svg width={width} height={height} aria-hidden>
            {[0, 0.5, 1].map((p) => <g key={p}><line className="grid" x1={pad.l} x2={right} y1={y(p)} y2={y(p)} /><text x={pad.l - 10} y={y(p) + 5} textAnchor="end">{p * 100}%</text></g>)}
            {ticks.map((t) => <g key={t}><line className="grid" x1={x(t)} x2={x(t)} y1={floor - 6} y2={floor} /><text x={x(t)} y={height - 10} textAnchor="middle">{time(t)}</text></g>)}
            <line className="ending-axis" x1={pad.l} x2={right} y1={floor} y2={floor} />
            <line className="ending-now" x1={pad.l} x2={pad.l} y1={pad.t - 14} y2={floor} />
            <circle className="ending-marker" cx={pad.l} cy={floor} r="6" />
            <text className="ending-word" x={pad.l} y={height - 10} textAnchor="middle">now</text>
            {names.map((n) => <text key={n.key} className="says" x={n.x} y={n.y} textAnchor={n.anchor}>{n.text}</text>)}
          </svg>
        )}
        {shown.map(({ row, cx, cy, r, pictured, rank }) => {
          const point = () => setTip({ x: cx, y: cy - r, lines: said(row, now).lines });
          const size = pictured ? r * 2 : Math.max(18, r * 2);
          return (
            <button key={row.key} className={`ending-mark ${row.venue}${pictured ? "" : " dot"}${row.key === next ? " next" : ""}`} style={{ left: cx - size / 2, top: cy - size / 2, width: size, height: size, zIndex: row.key === next ? 3 : pictured ? 2 : 1, animationDelay: `${Math.min(rank, 20) * 35}ms` }}
              aria-label={`${said(row, now).label}, chance ${chance(row.price)}`} aria-pressed={row.key === chosen} title={tidy(row.title)} onPointerEnter={point} onFocus={point} onClick={() => setChosen(row.key === chosen ? null : row.key)}>
              {pictured ? <Face src={row.image} about={row.title} size={r * 2 - 6} lit={row.key === chosen} /> : <i style={{ width: r * 2, height: r * 2 }} />}
            </button>
          );
        })}
        {node}
      </div>
      <Opened row={rows.find((r) => r.key === chosen)} now={now} />
    </>
  );
}
