"use client";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { getMarkets } from "@/lib/api";
import { compactDollars, lasted, percent, tidy } from "@/lib/format";
import { useWidth } from "@/lib/hooks";
import { nameOf } from "@/lib/names";
import { treemap, type Box } from "@/lib/treemap";
import type { MarketRow, Venue } from "@/lib/types";
import { Face } from "../Face";
import { useTip } from "../Tip";
import { Detail } from "./Detail";
import { ART, type PanelProps } from "./kit";

export const useMarkets = () => useQuery({ queryKey: ["markets"], queryFn: getMarkets, refetchInterval: 60_000 });

export const chance = (p: number) => percent(p, p < 0.1 || p > 0.9 ? 1 : 0);

export function said(row: MarketRow, now: number) {
  const { who, what } = nameOf(row.title, row.label);
  const left = row.ends ? row.ends - now : 0;
  const figures = [row.price === null ? "" : chance(row.price), compactDollars(row.volume), left > 0 ? lasted(left) : ""].filter(Boolean);
  return { who, what, label: [who, what, ...figures].filter(Boolean).join(", "), lines: <><b>{who}</b>{what && <span>{what}</span>}<span className="pair">{figures.map((f, i) => (i ? <span key={i}>{f}</span> : <em key={i}>{f}</em>))}</span></> };
}

/** The clicked market, in a place that is kept for it under its chart. */
export function Opened({ row, now }: { row?: MarketRow; now: number }) {
  const show = (node: HTMLDivElement | null) => node?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  return <div className="opened">{row && <div key={row.key} ref={show}><Detail row={row} now={now} /></div>}</div>;
}

const busiest = (rows: MarketRow[], venue: Venue | null) => rows.filter((r) => r.volume > 0 && (!venue || r.venue === venue)).sort((a, b) => b.volume - a.volume);

export function BusyMini({ venue }: PanelProps) {
  const rows = busiest(useMarkets().data?.hot ?? [], venue).slice(0, 7);
  const boxes = treemap(rows.map((r) => r.volume), ART.width, ART.height);
  return (
    <>
      <svg {...ART} aria-hidden>{boxes.map((b, i) => <rect key={rows[i].key} x={b.x + 1} y={b.y + 1} width={Math.max(0, b.w - 2)} height={Math.max(0, b.h - 2)} rx="1.5" fill={`var(--${rows[i].venue})`} />)}</svg>
      <b>{rows[0] ? compactDollars(rows[0].volume) : "–"}</b>
    </>
  );
}

const sizeOf = ({ w, h }: Box) => (w >= 230 && h >= 170 ? "large" : w >= 132 && h >= 104 ? "medium" : w >= 76 && h >= 84 ? "small" : "tiny");
const FACE = { large: 60, medium: 36, small: 32, tiny: 36 };

function Tile({ row, box, rank, now, chosen, onPoint, onClick }: { row: MarketRow; box: Box; rank: number; now: number; chosen: boolean; onPoint: () => void; onClick: () => void }) {
  const size = sizeOf(box);
  const { who, what, label } = said(row, now);
  const face = Math.max(0, Math.min(size === "medium" && box.w < 170 ? 28 : FACE[size], box.w - 10, box.h - 14));
  return (
    <button className={`busy-tile ${size} ${row.venue}`} style={{ left: box.x, top: box.y, width: box.w, height: box.h, animationDelay: `${rank * 35}ms` }} aria-label={label} aria-pressed={chosen} title={tidy(row.title)} onPointerEnter={onPoint} onFocus={onPoint} onClick={onClick}>
      <span className="busy-who">
        <Face src={row.image} about={row.title} size={face} lit={chosen} />
        {(size === "large" || size === "medium") && <span className="name"><b>{who}</b>{what && (size === "large" || box.h >= 150) && <small>{what}</small>}</span>}
      </span>
      {size !== "tiny" && (
        <span className="busy-figures">
          {row.price !== null && <strong className="figure">{chance(row.price)}</strong>}
          {size !== "small" && <small>{compactDollars(row.volume)}</small>}
        </span>
      )}
      {row.price !== null && <i className="busy-odds"><i style={{ width: `${row.price * 100}%` }} /></i>}
    </button>
  );
}

/** Where the money is today: each market as large as what was traded on it. */
export function BusyPanel({ now, venue }: PanelProps) {
  const [ref, width] = useWidth(0);
  const [chosen, setChosen] = useState<string | null>(null);
  const { setTip, node } = useTip();
  const { data } = useMarkets();
  const narrow = width < 600;
  const height = narrow ? 560 : 440;
  const rows = width ? busiest(data?.hot ?? [], venue).slice(0, narrow ? 10 : width < 1000 ? 13 : 16) : [];
  // laid out in a squeezed frame and stretched back, so tiles come out wider than tall
  const wide = narrow ? 1.15 : 1.35;
  const boxes = treemap(rows.map((r) => r.volume), width / wide, height).map((b) => ({ ...b, x: b.x * wide, w: b.w * wide }));
  // the page keeps one order, so a tile that changes rank glides and is not put in again
  const tiles = rows.map((row, rank) => ({ row, rank, box: boxes[rank] })).sort((a, b) => a.row.key.localeCompare(b.row.key));
  return (
    <>
      <div className="busy-map" ref={ref} style={{ height }} onPointerLeave={() => setTip(null)} onBlur={() => setTip(null)}>
        {tiles.map(({ row, rank, box }) => (
          <Tile key={row.key} row={row} box={box} rank={rank} now={now} chosen={row.key === chosen}
            onPoint={() => setTip({ x: box.x + box.w / 2, y: box.y + box.h / 2, lines: said(row, now).lines })}
            onClick={() => setChosen(row.key === chosen ? null : row.key)} />
        ))}
        {node}
      </div>
      <Opened row={rows.find((r) => r.key === chosen)} now={now} />
    </>
  );
}
