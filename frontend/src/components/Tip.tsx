"use client";
import { useState } from "react";

export interface TipAt {
  x: number;
  y: number;
  lines: React.ReactNode;
}

/** One small card that follows whatever is pointed at inside a chart. */
export function useTip() {
  const [tip, setTip] = useState<TipAt | null>(null);
  // Centred on what it is about, but never past the edges of the chart.
  const place = (card: HTMLDivElement | null) => {
    if (!card || !tip) return;
    const half = card.offsetWidth / 2;
    card.style.left = `${Math.max(half, Math.min((card.offsetParent?.clientWidth ?? Infinity) - half, tip.x))}px`;
  };
  const node = tip && (
    <div ref={place} className={`tip${tip.y < 90 ? " under" : ""}`} style={{ top: tip.y }} role="status">{tip.lines}</div>
  );
  return { setTip, node };
}
