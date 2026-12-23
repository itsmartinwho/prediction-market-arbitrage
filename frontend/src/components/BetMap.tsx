"use client";
import { memo, useMemo } from "react";
import { dollars, percent, short } from "@/lib/format";
import { useWidth } from "@/lib/hooks";
import { nameOfBasket } from "@/lib/names";
import type { Priced } from "./Bets";
import { Face } from "./Face";
import { Coins, Hourglass } from "./Icons";
import { useTip } from "./Tip";

const DAYS = [365, 30, 7, 90, 730, 1, 1460, 180, 14, 3]; // the first ones win the room for a label
const RATES = [0.01, 0.04, 0.1, 0.3];
const GAINS = [0.001, 0.003, 0.01, 0.03, 0.1];

/** Every open bet: how much it earns against how long it takes. */
export const BetMap = memo(function BetMap({ items, chosen, hover, onHover, onChoose }: { items: Priced[]; chosen: string | null; hover: string | null; onHover: (id: string | null) => void; onChoose: (id: string) => void }) {
  const [ref, width] = useWidth(520);
  const { setTip, node } = useTip();
  const height = width > 460 ? 470 : 380;
  const pad = { l: 44, r: 56, t: 30, b: 34 };
  const { x, y, days, dots, top } = useMemo(() => {
    const timed = items.filter((p) => p.basket.days !== null).sort((a, b) => b.quote.profit - a.quote.profit);
    const all = timed.map((p) => Math.max(0.8, p.basket.days!));
    const gains = timed.map((p) => p.quote.profit / p.quote.cost);
    const x0 = Math.log(Math.min(30, ...all) * 0.75);
    const x1 = Math.log(Math.max(400, ...all) * 1.25);
    const y0 = Math.log(Math.max(0.0004, Math.min(0.004, ...gains) * 0.7));
    const y1 = Math.log(Math.min(0.2, Math.max(0.03, ...gains) * 1.5));
    const inside = (v: number, a: number, b: number) => Math.min(b, Math.max(a, v));
    const x = (d: number) => pad.l + inside((Math.log(d) - x0) / (x1 - x0), 0, 1) * (width - pad.l - pad.r);
    const y = (g: number) => height - pad.b - inside((Math.log(g) - y0) / (y1 - y0), 0, 1) * (height - pad.t - pad.b);
    const seen = (d: number) => Math.log(d) > x0 && Math.log(d) < x1;
    const days = DAYS.reduce<number[]>((kept, d) => (seen(d) && kept.every((k) => Math.abs(x(k) - x(d)) > 52) ? [...kept, d] : kept), []);
    // The best get a picture, wherever it does not cover a better one.
    const placed: { cx: number; cy: number; r: number }[] = [];
    const dots = timed.map((p) => {
      const cx = x(Math.max(0.8, p.basket.days!));
      const cy = y(p.quote.profit / p.quote.cost);
      const r = Math.min(30, 11 + Math.sqrt(p.quote.profit) * 4);
      const pictured = placed.length < 14 && placed.every((o) => Math.hypot(o.cx - cx, o.cy - cy) > o.r + r + 1);
      if (pictured) placed.push({ cx, cy, r });
      return { ...p, cx, cy, r: pictured ? r : Math.min(9, 3.5 + Math.sqrt(p.quote.profit) * 1.5), pictured };
    });
    return { x, y, days, dots, top: Math.exp(y1) };
  }, [items, width, height, pad.l, pad.r, pad.t, pad.b]);
  const right = width - pad.r;
  const floor = height - pad.b;
  const show = (d: (typeof dots)[number]) => {
    const { who, what } = nameOfBasket(d.basket.title, d.basket.group_title);
    onHover(d.basket.id);
    setTip({ x: d.cx, y: d.cy - d.r, lines: <><b>{who}</b>{what && <span>{what}</span>}<span className="pair"><em>{dollars(d.quote.profit)}</em>{short(d.basket.days!)}</span></> });
  };
  return (
    <figure className="chart map">
      <div className="plot" ref={ref} onPointerLeave={() => { setTip(null); onHover(null); }}>
        <span className="axis-y" data-tip="What you keep, on what you spend"><Coins size={18} /></span>
        <span className="axis-x" data-tip="Until your money is back"><Hourglass size={18} /></span>
        <svg width={width} height={height} role="img" aria-label="What each bet earns against how long the money is away">
          <clipPath id="map"><rect x={pad.l} y={pad.t} width={right - pad.l} height={floor - pad.t} /></clipPath>
          {GAINS.filter((g) => y(g) > pad.t && y(g) < floor).map((g) => <g key={g}><line className="grid" x1={pad.l} x2={right} y1={y(g)} y2={y(g)} /><text x={pad.l - 8} y={y(g) + 4} textAnchor="end">{percent(g, g < 0.01 ? 1 : 0)}</text></g>)}
          {days.map((d) => <text key={d} x={x(d)} y={height - 10} textAnchor="middle">{short(d)}</text>)}
          {dots.length > 0 && RATES.map((r, i) => {
            // a straight line on two log scales: read it off at both edges
            const line = Array.from({ length: 41 }, (_, i) => Math.exp(Math.log(0.8) + (i / 40) * Math.log(2500))).map((d) => [x(d), y((r * d) / 365)]).filter(([a, b]) => a > pad.l && a < right && b > pad.t && b < floor);
            if (line.length < 3) return null;
            const [ex, ey] = line[line.length - 1];
            const out = right - ex > 16;
            if (out && i > 0 && x((365 * top) / RATES[i - 1]) - ex < 66) return null; // no room for its label
            return <g key={r} className="rate"><path clipPath="url(#map)" d={`M${line.map((p) => p.map((v) => v.toFixed(1)).join(" ")).join("L")}`} /><text x={out ? ex : right + 6} y={out ? pad.t - 8 : ey + 4} textAnchor={out ? "middle" : "start"}>{percent(r, 0)}/yr</text></g>;
          })}
          {dots.filter((d) => !d.pictured).map((d) => <circle key={d.basket.id} cx={d.cx} cy={d.cy} r={d.r} className={`dot${d.basket.id === chosen ? " chosen" : ""}${d.basket.id === hover ? " hot" : ""}`} onPointerEnter={() => show(d)} onClick={() => onChoose(d.basket.id)} />)}
        </svg>
        {dots.filter((d) => d.pictured).map((d, i) => (
          <button key={d.basket.id} tabIndex={-1} aria-hidden className={`bubble${d.basket.id === chosen ? " chosen" : ""}${d.basket.id === hover ? " hot" : ""}`} style={{ left: d.cx - d.r, top: d.cy - d.r, animationDelay: `${i * 40}ms` }} onPointerEnter={() => show(d)} onClick={() => onChoose(d.basket.id)}>
            <Face src={d.basket.image} about={d.basket.title} size={d.r * 2} lit={d.basket.id === chosen || d.basket.id === hover} />
          </button>
        ))}
        {node}
      </div>
    </figure>
  );
});
