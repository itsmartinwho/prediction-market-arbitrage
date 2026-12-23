"use client";
import { roundDollars } from "@/lib/format";
import { Rolling } from "./Rolling";

export const AMOUNTS = [50, 100, 250, 500, 1000, 2500, 5000, 10_000, 25_000, 50_000];
const LAST = AMOUNTS.length - 1;

/** Where a sum falls between the slider's steps, from 0 to 1. */
function placeOf(sum: number) {
  const next = AMOUNTS.findIndex((a) => a >= sum);
  if (next <= 0) return next < 0 ? 1 : 0;
  const [low, high] = [AMOUNTS[next - 1], AMOUNTS[next]];
  return (next - 1 + Math.log(sum / low) / Math.log(high / low)) / LAST;
}

/** Your money: a stack that grows, and a notch where the bet on show is full. */
export function Amount({ step, onStep, most }: { step: number; onStep: (step: number) => void; most: number | null }) {
  const notch = most !== null && most < AMOUNTS[LAST] ? placeOf(most) : null;
  const said = roundDollars(AMOUNTS[step]);
  return (
    <label className="amount">
      <svg width="46" height="52" viewBox="0 0 46 52" aria-hidden>
        {AMOUNTS.map((a, i) => (
          <g key={a} className={i <= step ? "coin" : "coin off"} style={{ transform: `translateY(${i <= step ? 0 : -14}px)` }}>
            <path d={`M3 ${45 - i * 4}v3c0 2.6 9 4 20 4s20-1.4 20-4v-3`} /><ellipse cx="23" cy={45 - i * 4} rx="20" ry="4.2" />
          </g>
        ))}
      </svg>
      <span className="track">
        <strong><Rolling value={AMOUNTS[step]} format={roundDollars} /></strong>
        <input type="range" min={0} max={LAST} step={1} value={step} aria-label="Spend up to" aria-valuetext={said} onChange={(e) => onStep(Number(e.target.value))} style={{ "--at": `${(step / LAST) * 100}%` } as React.CSSProperties} />
        {notch !== null && <i className="notch" style={{ left: `calc(13px + (100% - 26px) * ${notch.toFixed(4)})` }} data-tip={`This bet is full at ${roundDollars(most!)}`} />}
      </span>
    </label>
  );
}
