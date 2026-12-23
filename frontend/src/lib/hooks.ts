"use client";
import { useCallback, useEffect, useState, useSyncExternalStore } from "react";

/** Seconds since 1970, moving every `every` ms. */
export function useNow(every = 1000): number {
  const [now, setNow] = useState(() => Date.now() / 1000);
  useEffect(() => {
    const timer = window.setInterval(() => setNow(Date.now() / 1000), every);
    return () => window.clearInterval(timer);
  }, [every]);
  return now;
}

/** An element's width in pixels, so charts can be drawn at their real size. */
export function useWidth(fallback = 1200): [(node: HTMLElement | null) => void, number] {
  const [width, setWidth] = useState(fallback);
  const [node, setNode] = useState<HTMLElement | null>(null);
  useEffect(() => {
    if (!node) return;
    const observer = new ResizeObserver(([entry]) => setWidth(Math.round(entry.contentRect.width)));
    observer.observe(node);
    return () => observer.disconnect();
  }, [node]);
  return [useCallback((n: HTMLElement | null) => setNode(n), []), width];
}

function subscribe(query: string) {
  return (notify: () => void) => {
    const list = window.matchMedia(query);
    list.addEventListener("change", notify);
    return () => list.removeEventListener("change", notify);
  };
}
export function useMedia(query: string): boolean {
  return useSyncExternalStore(
    subscribe(query),
    () => window.matchMedia(query).matches,
    () => false,
  );
}
export const useStill = () => useMedia("(prefers-reduced-motion: reduce)");
