"use client";
import { useEffect, useRef, useState } from "react";
import { useStill } from "@/lib/hooks";

/** A figure that rolls to its new value instead of jumping to it. */
export function Rolling({ value, format }: { value: number; format: (n: number) => string }) {
  const still = useStill();
  const [shown, setShown] = useState(value);
  const from = useRef(value);
  useEffect(() => {
    if (still) {
      from.current = value;
      return;
    }
    const start = from.current;
    const began = performance.now();
    let frame = 0;
    const step = (t: number) => {
      const p = Math.min(1, Math.max(0, (t - began) / 450));
      from.current = start + (value - start) * (1 - (1 - p) ** 3);
      setShown(from.current);
      if (p < 1) frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [value, still]);
  return <>{format(still ? value : shown)}</>;
}
