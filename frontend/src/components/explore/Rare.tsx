"use client";
import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { getField } from "@/lib/api";
import { count, percent, tidy } from "@/lib/format";
import { useWidth } from "@/lib/hooks";
import { nameOfBasket } from "@/lib/names";
import type { Basket, Field } from "@/lib/types";
import { Face } from "../Face";
import { Down, Up } from "../Icons";
import { useTip } from "../Tip";
import { ART, type PanelProps } from "./kit";

const useField = () => useQuery({ queryKey: ["field"], queryFn: getField, refetchInterval: 120_000 }).data;

/** The bins, cheapest first, and how many cost less than the dollar they pay. */
function read(field: Field) {
  const bars = field.bins.both
    .map((both, i) => {
      const edge = field.low + i * field.bin;
      return { both, one: field.bins.one[i], cost: 1 - edge - field.bin, pays: edge > -field.bin / 2 };
    })
    .reverse();
  const under = bars.reduce((sum, b) => (b.pays ? sum + b.both + b.one : sum), field.beyond.high);
  // a square root keeps the handful that pay visible beside the thousands that do not
  const top = Math.sqrt(Math.max(1, ...bars.map((b) => b.both + b.one)));
  return { bars, under, wall: bars.filter((b) => b.pays).length, tall: (v: number) => Math.sqrt(v) / top };
}

export function RareMini() {
  const field = useField();
  if (!field?.total) return <><svg {...ART} /><b>–</b></>;
  const { bars, under, wall, tall } = read(field);
  const w = ART.width / bars.length;
  return (
    <>
      <svg {...ART} aria-hidden>
        {bars.map((b, i) => b.both + b.one > 0 && <rect key={i} className={b.pays ? "ra-mini pays" : "ra-mini"} x={i * w} width={w - 0.6} y={ART.height - tall(b.both + b.one) * ART.height} height={tall(b.both + b.one) * ART.height} />)}
        <line className="ra-wall" x1={wall * w - 0.3} x2={wall * w - 0.3} y1={0} y2={ART.height} />
      </svg>
      <b>{percent(under / field.total, 1)}</b>
    </>
  );
}

function Wall({ field }: { field?: Field }) {
  const [ref, width] = useWidth(1200);
  const { setTip, node } = useTip();
  const height = 270;
  const floor = height - 28;
  if (!field?.total) return <div className="plot" ref={ref} style={{ height }} />;
  const { bars, under, wall, tall } = read(field);
  const w = width / bars.length;
  const x = (cost: number) => ((cost - (1 - field.high)) / (field.high - field.low)) * width;
  return (
    <div className="plot" ref={ref} style={{ height }} onPointerLeave={() => setTip(null)}>
      <svg width={width} height={height} role="img" aria-label={`${count(under)} of ${count(field.total)} combinations cost less than a dollar`}>
        {bars.map((b, i) => {
          const all = tall(b.both + b.one) * (floor - 20);
          const both = b.both + b.one ? (all * b.both) / (b.both + b.one) : 0;
          return (
            <g key={i} className={`ra-bar${b.pays ? " pays" : ""}`} onPointerEnter={() => setTip({ x: (i + 0.5) * w, y: floor - all, lines: <><b>{(b.cost * 100).toFixed(2)}¢ to {((b.cost + field.bin) * 100).toFixed(2)}¢</b><span>{count(b.both)} across both exchanges</span><span>{count(b.one)} within one</span></> })}>
              <rect className="ra-hit" x={i * w} y={0} width={w} height={floor} />
              <g style={{ animationDelay: `${Math.abs(i + 0.5 - wall) * 22}ms` }}>
                {b.one > 0 && <rect className="one" x={i * w + 1} width={w - 2} y={floor - all} height={all - both} />}
                {b.both > 0 && <rect className="two" x={i * w + 1} width={w - 2} y={floor - both} height={both} />}
              </g>
            </g>
          );
        })}
        <line className="ra-floor" x1={0} x2={width} y1={floor} y2={floor} />
        <line className="ra-wall" x1={x(1)} x2={x(1)} y1={0} y2={floor + 6} />
        {[0.96, 0.98, 1, 1.02, 1.04].map((c) => <text key={c} className={c === 1 ? "ra-one" : ""} x={x(c)} y={height - 5} textAnchor="middle">${c.toFixed(2)}</text>)}
      </svg>
      <strong className="ra-share figure" style={{ right: width - x(1) + 14 }} tabIndex={0} data-tip={`${count(under)} of ${count(field.total)} combinations cost under $1, fees included. Tall bars are squeezed so small ones show.`}>{percent(under / field.total, 1)}</strong>
      {node}
    </div>
  );
}

const SHOWN = 6;

function Misses({ near }: { near: Basket[] }) {
  const [all, setAll] = useState(false);
  // two baskets of one question read the same, so the nearer one stands for both
  const list = near.filter((b, i) => near.findIndex((o) => o.title === b.title) === i).slice(0, 30);
  const left = list.length - SHOWN;
  return (
    <>
      <ol className="ra-near">
        {list.slice(0, all ? 30 : SHOWN).map((b) => {
          const { who, what } = nameOfBasket(b.title, b.group_title);
          const slot = b.slots.find((s) => s.pick !== null);
          return (
            <li key={b.id}>
              <a href={slot?.legs[slot.pick!].url} target="_blank" rel="noopener noreferrer" title={tidy(b.title)}>
                <Face src={b.image} about={b.title} size={40} />
                <span className="name"><b>{who}</b>{what && <small>{what}</small>}</span>
                <strong data-tip="What a sure dollar costs here">${(1 - b.edge).toFixed(4)}</strong>
              </a>
            </li>
          );
        })}
      </ol>
      {left > 0 && <button className="all" aria-expanded={all} aria-label={all ? "Show fewer" : `Show ${left} more`} onClick={() => setAll(!all)}>{all ? <Up size={18} /> : <>+{left}<Down size={18} /></>}</button>}
    </>
  );
}

export function RarePanel({ board }: PanelProps) {
  const field = useField();
  return (
    <div className="ra">
      <figure className="chart"><Wall field={field} /></figure>
      {board && <Misses near={board.near} />}
    </div>
  );
}
