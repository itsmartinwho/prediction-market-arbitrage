const LOCALE = "en-US";

const whole = new Intl.NumberFormat(LOCALE, { maximumFractionDigits: 0 });
const cents = new Intl.NumberFormat(LOCALE, { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const compact = new Intl.NumberFormat(LOCALE, { notation: "compact", maximumFractionDigits: 1 });

export const count = (n: number) => whole.format(n);
/** $1,234 from a hundred up, $12.34 below; never rounds a small sum to 0. */
export const dollars = (n: number) => `${n < 0 ? "−" : ""}$${Math.abs(n) >= 1000 ? whole.format(Math.abs(n)) : cents.format(Math.abs(n))}`;
export const roundDollars = (n: number) => `$${whole.format(n)}`;
export const compactDollars = (n: number) => `$${compact.format(n)}`;
/** A price between 0 and 1 the way both exchanges write it: 87.3¢ */
export const price = (p: number) => {
  const c = p * 100;
  return `${c < 1 || c > 99 ? c.toFixed(c * 10 === Math.round(c * 10) ? 1 : 2).replace(/\.?0+$/, "") : c.toFixed(1).replace(/\.0$/, "")}¢`;
};
export const percent = (x: number, digits?: number) => {
  const v = x * 100;
  const d = digits ?? (Math.abs(v) >= 9.95 ? 0 : Math.abs(v) >= 0.995 ? 1 : 2);
  return `${v.toFixed(d)}%`;
};

export function duration(days: number): string {
  if (days <= 0) return "at once";
  if (days < 1 / 24) return `${Math.max(1, Math.round(days * 1440))} min`;
  if (days < 1.5) return `${Math.round(days * 24)} hours`;
  if (days < 60) return `${Math.round(days)} days`;
  if (days < 365) return `${Math.round(days / 30.4)} months`;
  const years = (days / 365).toFixed(1).replace(/\.0$/, "");
  return `${years} ${years === "1" ? "year" : "years"}`;
}

/** The same, for a narrow column. */
export function short(days: number): string {
  if (days <= 0) return "now";
  if (days < 1.5) return `${Math.max(1, Math.round(days * 24))} h`;
  if (days < 60) return `${Math.round(days)} d`;
  if (days < 365) return `${Math.round(days / 30.4)} mo`;
  return `${(days / 365).toFixed(1).replace(/\.0$/, "")} yr`;
}

export function lasted(seconds: number): string {
  if (seconds < 90) return `${Math.max(1, Math.round(seconds))} s`;
  if (seconds < 5400) return `${Math.round(seconds / 60)} min`;
  if (seconds < 129_600) return `${Math.round(seconds / 3600)} h`;
  return `${Math.round(seconds / 86_400)} days`;
}

export const ago = (at: number, now: number) => {
  const seconds = Math.max(0, now - at);
  return seconds < 5 ? "now" : `${lasted(seconds)} ago`;
};

const day = new Intl.DateTimeFormat(LOCALE, { month: "short", day: "numeric" });
const dayYear = new Intl.DateTimeFormat(LOCALE, { month: "short", day: "numeric", year: "numeric" });
const clock = new Intl.DateTimeFormat(LOCALE, { hour: "numeric", minute: "2-digit" });
export const date = (at: number, now: number) => (Math.abs(at - now) > 300 * 86_400 ? dayYear : day).format(at * 1000);
export const time = (at: number) => clock.format(at * 1000);

/** Titles as the exchanges write them, without what is only there for forms. */
export const tidy = (title: string) => title.replace(/\?: /g, "? ").replace(/_{2,}/g, "…").replace(/\.\.\.\?/g, "…?");

export const VENUE = { polymarket: "Polymarket", kalshi: "Kalshi" } as const;
