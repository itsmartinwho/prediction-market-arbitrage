"use client";
import { useEffect, useState } from "react";

/** What an icon means, for whoever points at it, tabs to it or taps it: one
 *  small label for every `data-tip` on the page, kept inside the window. */
export function Hints() {
  const [hint, setHint] = useState<{ text: string; x: number; top: number; bottom: number } | null>(null);
  useEffect(() => {
    let timer = 0;
    const later = (run: () => void, ms: number) => {
      window.clearTimeout(timer);
      timer = window.setTimeout(run, ms);
    };
    const hide = () => {
      window.clearTimeout(timer);
      setHint(null);
    };
    const about = (e: Event) => (e.target as Element | null)?.closest?.<HTMLElement>("[data-tip]") ?? null;
    const show = (of: HTMLElement) => {
      const box = of.getBoundingClientRect();
      if (of.isConnected && of.dataset.tip) setHint({ text: of.dataset.tip, x: box.left + box.width / 2, top: box.top, bottom: box.bottom });
    };
    const over = (e: PointerEvent) => {
      const of = about(e);
      if (!of) return hide();
      if (e.pointerType !== "touch") return later(() => show(of), 250);
      show(of);
      later(() => setHint(null), 1800);
    };
    const focus = (e: FocusEvent) => {
      const of = about(e);
      if (of?.matches(":focus-visible")) show(of);
    };
    const press = (e: PointerEvent) => e.pointerType !== "touch" && hide();
    const on = [["pointerover", over], ["pointerdown", press], ["focusin", focus], ["focusout", hide], ["scroll", hide]] as [string, EventListener][];
    on.forEach(([name, run]) => document.addEventListener(name, run, { passive: true }));
    document.documentElement.addEventListener("pointerleave", hide);
    return () => {
      hide();
      on.forEach(([name, run]) => document.removeEventListener(name, run));
      document.documentElement.removeEventListener("pointerleave", hide);
    };
  }, []);
  const place = (label: HTMLDivElement | null) => {
    if (!label || !hint) return;
    const half = label.offsetWidth / 2 + 8;
    label.style.left = `${Math.max(half, Math.min(document.documentElement.clientWidth - half, hint.x))}px`;
    // over it, or under it where the header would be in the way
    label.style.top = `${hint.top - label.offsetHeight - 8 > 4 ? hint.top - label.offsetHeight - 8 : hint.bottom + 8}px`;
  };
  return hint && <div key={hint.text + hint.x} ref={place} className="hint" aria-hidden>{hint.text}</div>;
}
