"use client";
import { memo, useId, useState } from "react";
import { band, rosette } from "@/lib/guilloche";
import { roundDollars } from "@/lib/format";
import { small } from "@/lib/pictures";
import { useWidth } from "@/lib/hooks";
import type { Quote } from "@/lib/price";
import type { Basket } from "@/lib/types";

export interface Strip {
  key: string;
  ink: "polymarket" | "kalshi" | "keep";
  share: number;
  /** position in quote.fills; null for what you keep */
  fill: number | null;
}

export function stripsOf(basket: Basket, quote: Quote): Strip[] {
  const strips: Strip[] = quote.fills.map((f, i) => ({ key: String(f.slot), ink: f.leg.venue, share: f.cost / quote.back, fill: i }));
  if (quote.profit > 0) strips.push({ key: "keep", ink: "keep", share: quote.profit / quote.back, fill: null });
  return strips;
}

const GAP = 3;
const LIFT = 16;

/** Where each strip sits on a note `width` wide, true to scale. */
export function layout(strips: Strip[], width: number) {
  const usable = width - GAP * (strips.length - 1) - LIFT;
  let x = 0;
  return strips.map((strip) => {
    const w = Math.max(1.5, strip.share * usable);
    const at = { ...strip, cut: x, w, x: 0 };
    x += w;
    return at;
  }).map((s, i) => ({ ...s, x: s.cut + i * GAP + (s.ink === "keep" ? LIFT : 0) }));
}

/** Where the figure stands: beside the portrait when there is room for only one. */
const middle = (paper: number, h: number) => (paper > 520 && paper <= 900 ? (paper + h * 0.9) / 2 : paper / 2);

/** The lines of the note, the same for every basket on one subject. */
const Engraving = memo(function Engraving({ id, seed, title, image, paper, height: h }: { id: string; seed: string; title: string; image?: string; paper: number; height: number }) {
  // the small copy, then the original, then the pattern without a portrait
  const [failed, setFailed] = useState<[string, number]>(["", 0]);
  const tries = failed[0] === image ? failed[1] : 0;
  const spots = paper > 900 ? [h * 0.62, paper - h * 0.62] : paper > 520 ? [h * 0.55] : [];
  const reach = Math.min(paper * 0.47, h * 1.9);
  const edge = [...band(`${seed}t`, 0, paper, 13, 15, 7), ...band(`${seed}b`, 0, paper, h - 13, 15, 7)];
  const tiny = `${title.toUpperCase()} · `.repeat(60).slice(0, Math.floor(paper / 4.1));
  return (
    <g id={id}>
      <g fill="none" stroke="currentColor" strokeWidth=".55" opacity=".5">{rosette(`${seed}m`, middle(paper, h), h / 2, reach, (h * 0.41) / reach).map((d, i) => <path key={i} d={d} />)}</g>
      <g fill="none" stroke="currentColor" strokeWidth=".7" opacity=".7">{edge.map((d, i) => <path key={i} d={d} />)}</g>
      {spots.map((x, k) => (
        <g key={k} fill="none" stroke="currentColor" strokeWidth=".8" opacity=".85">{rosette(`${seed}${k}`, x, h / 2, h * 0.343).map((d, i) => <path key={i} d={d} />)}</g>
      ))}
      {image && tries < 2 && spots.slice(0, 1).map((x) => (
        <g key={x} className="portrait">
          <clipPath id={`${id}oval`}><circle cx={x} cy={h / 2} r={h * 0.3} /></clipPath>
          <circle cx={x} cy={h / 2} r={h * 0.3} fill="#f4f4ee" stroke="currentColor" strokeWidth="1.5" />
          <g clipPath={`url(#${id}oval)`}>
            <image href={tries ? image : small(image)} onError={() => setFailed([image, tries + 1])} x={x - h * 0.3} y={h * 0.2} width={h * 0.6} height={h * 0.6} preserveAspectRatio="xMidYMid slice" filter="url(#ink)" />
            <rect x={x - h * 0.3} y={h * 0.2} width={h * 0.6} height={h * 0.6} fill="url(#engraved)" />
          </g>
        </g>
      ))}
      <text x="0" y={31} fontSize="5" textLength={paper} fill="currentColor" opacity=".8">{tiny}</text>
      <text x="0" y={h - 26} fontSize="5" textLength={paper} fill="currentColor" opacity=".8">{tiny}</text>
    </g>
  );
});

/** A banknote worth what the basket pays back, cut into what each part costs. */
export function Note({ basket, quote, lit, height }: { basket: Basket; quote: Quote; lit: boolean[] | null; height: number }) {
  const [ref, width] = useWidth();
  const id = useId().replace(/[^a-zA-Z0-9]/g, "");
  const strips = layout(stripsOf(basket, quote), width);
  const paper = Math.round(strips.reduce((sum, s) => sum + s.w, 0));
  const face = Math.min(height * 0.56, paper * 0.2);

  return (
    <div className="note" ref={ref} style={{ height: height + 10 }}>
      <svg width={width} height={height + 10} role="img" aria-label={`Pays back ${roundDollars(quote.back)}, costs ${roundDollars(quote.cost)}`}>
        <defs>
          <linearGradient id={`${id}iris`} x1="0" x2="1">
            <stop offset="0" stopColor="#cfe0ea" />
            <stop offset=".3" stopColor="#e4e6e2" />
            <stop offset=".52" stopColor="#f6dcc4" />
            <stop offset=".74" stopColor="#e6e6e0" />
            <stop offset="1" stopColor="#c9dde6" />
          </linearGradient>
          <linearGradient id={`${id}foil`} x1="0" y1="0" x2=".35" y2="1">
            <stop offset="0" stopColor="#7c2f10" />
            <stop offset=".18" stopColor="#d9793f" />
            <stop offset=".34" stopColor="#ffe3c2" />
            <stop offset=".5" stopColor="#c8602a" />
            <stop offset=".68" stopColor="#f3b98a" />
            <stop offset=".84" stopColor="#a9481b" />
            <stop offset="1" stopColor="#e89a63" />
          </linearGradient>
          <pattern id={`${id}hatch`} width="3" height="3" patternUnits="userSpaceOnUse">
            <rect width="3" height="3" fill="#1d2b33" />
            <rect width="3" height=".8" y="1.1" fill="#8ea1a8" />
          </pattern>
          <filter id="ink" colorInterpolationFilters="sRGB"><feColorMatrix values="0 0 0 0 .114  0 0 0 0 .169  0 0 0 0 .2  -.2126 -.7152 -.0722 1 0" /><feComponentTransfer><feFuncA type="table" tableValues="0 .35 .75 1 1" /></feComponentTransfer></filter>
          <pattern id="engraved" width="3" height="2.4" patternUnits="userSpaceOnUse" patternTransform="rotate(-8)"><rect width="3" height=".8" fill="#f4f4ee" opacity=".6" /></pattern>
          <Engraving id={`${id}art`} seed={basket.group} title={basket.group_title} image={basket.image} paper={paper} height={height} />
          {strips.map((s, i) => (
            <clipPath key={s.key} id={`${id}c${i}`}><rect x={s.cut} y="0" width={s.w} height={height} /></clipPath>
          ))}
        </defs>
        {strips.map((s, i) => {
          const lost = lit !== null && !lit.some(Boolean);
          const dim = lit !== null && (s.fill === null ? lost : !lit[s.fill]);
          return (
            <g key={s.key} className={`strip ${s.ink}${dim ? " dim" : ""}${lost ? " lost" : ""}`} data-strip={s.key} style={{ transform: `translate(${s.x - s.cut}px, ${s.ink === "keep" ? 0 : 5}px)` }}>
              <g className="paper" clipPath={`url(#${id}c${i})`}>
                <rect x="0" width={paper} height={height} fill={s.ink === "keep" ? `url(#${id}foil)` : `url(#${id}iris)`} />
                <use href={`#${id}art`} />
              </g>
              <rect className="cut" x={s.cut + 0.5} y=".5" width={Math.max(0.5, s.w - 1)} height={height - 1} />
              <g className="face" clipPath={`url(#${id}c${i})`}>
                <text className="says" x={middle(paper, height)} y={height / 2 - face * 0.5} fontSize={Math.max(13, face * 0.15)} textAnchor="middle">You get back</text>
                <g className="figure" fontSize={face} textAnchor="middle">
                  <text x={middle(paper, height)} y={height / 2 + face * 0.42} stroke="#fbfcfb" strokeWidth={face * 0.12} strokeLinejoin="round" fill="none">{roundDollars(Math.floor(quote.back))}</text>
                  <text x={middle(paper, height)} y={height / 2 + face * 0.42} fill={`url(#${id}hatch)`} stroke="#1d2b33" strokeWidth="1">{roundDollars(Math.floor(quote.back))}</text>
                </g>
              </g>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
