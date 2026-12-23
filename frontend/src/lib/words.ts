import type { Basket, Kind, Venue } from "./types";
import { VENUE } from "./format";
import type { Quote } from "./price";

export const KIND: Record<Kind, string> = {
  pair: "Same bet, two prices",
  order: "Contradiction",
  every: "Whole set",
  against: "Whole set",
};
export type Family = "pair" | "order" | "set";
export const FAMILY: Record<Kind, Family> = { pair: "pair", order: "order", every: "set", against: "set" };
export const FAMILY_NAME: Record<Family, string> = { pair: KIND.pair, order: KIND.order, set: KIND.every };

/** What sets two claims of one contradiction apart, when the title does not. */
export function between(basket: Basket): string {
  if (basket.kind !== "order") return "";
  const [wide, narrow] = basket.slots.map((s) => s.label.replace(/^Not /, ""));
  return wide === narrow ? "" : `${wide} / ${narrow}`;
}

/** Where the two exchanges' rules part, so that the bet could fail. Empty when
 *  it pays whatever happens. */
export function catchOf(basket: Basket, quote: Quote): string {
  if (new Set(quote.fills.map((f) => f.leg.venue)).size < 2) return "";
  const off = { "": "", half: "If the game is never played, Polymarket pays half and Kalshi its last fair price.", fair: "If the game is never played, each exchange sets its own fair price." }[basket.off];
  // Only a YES bought on Polymarket loses to a late result; a NO wins on it.
  const late = basket.late && quote.fills.some((f) => f.leg.venue === "polymarket" && f.leg.side === "yes")
    ? `If there is no result by ${basket.late}, Polymarket counts every name as No.` : "";
  return [basket.note, off, late].filter(Boolean).join(" ");
}

export interface Ending {
  label: string;
  /** which of the bought tickets pay, by position in quote.fills */
  pays: boolean[];
  /** how to draw it: the subject with a tick or a cross, one outcome by its
   *  picture, or what each exchange says */
  drawn?: { yes: boolean } | { slot: number } | { says: [Venue, boolean][] };
}

const lower = (s: string) => s.replace(/^Not /, "not ");

/** Everything that can happen, and which tickets pay when it does. The catch,
 *  if there is one, comes last, with no ticket sure to pay. */
export function endings(basket: Basket, quote: Quote): Ending[] {
  const trap = catchOf(basket, quote);
  return [...expected(basket, quote), ...(trap ? [{ label: trap, pays: quote.fills.map(() => false) }] : [])];
}

function expected(basket: Basket, quote: Quote): Ending[] {
  const label = (i: number) => basket.slots[quote.fills[i].slot].label;
  const all = quote.fills.map((_, i) => i);
  if (basket.kind === "pair") {
    const dated = /^(Not )?(before |by )?((January|February|March|April|May|June|July|August|September|October|November|December) \d|(19|20)\d\d$)/i;
    const when = quote.fills.every((_, i) => dated.test(label(i))); // a deadline is not an outcome
    const one = when || label(1) === `Not ${label(0)}`; // otherwise two teams
    return [
      { label: when ? "It happens" : label(0), pays: [true, false], ...(one && { drawn: { yes: true } }) },
      { label: when ? "It does not" : lower(label(1)), pays: [false, true], ...(one && { drawn: { yes: false } }) },
    ];
  }
  if (basket.kind === "order") {
    const wide = label(0);
    const narrow = label(1).replace(/^Not /, "");
    const where = VENUE[quote.fills[0].leg.venue];
    const [a, b] = quote.fills.map((f) => f.leg.venue);
    const same = wide === narrow || a !== b;
    const says = (first: boolean, second: boolean) => (a !== b ? { drawn: { says: [[a, first], [b, second]] as [Venue, boolean][] } } : {});
    return [
      { label: same ? "Both say yes" : narrow, pays: [true, false], ...says(true, true) },
      { label: same ? `Only ${where} says yes` : `Only ${wide}`, pays: [true, true], ...says(true, false) },
      { label: same ? "Both say no" : "Neither", pays: [false, true], ...says(false, false) },
    ];
  }
  if (basket.kind === "every") return all.map((i) => ({ label: label(i), pays: all.map((j) => j === i), drawn: { slot: quote.fills[i].slot } }));
  return [
    ...all.map((i) => ({ label: label(i).replace(/^Not /, ""), pays: all.map((j) => j !== i), drawn: { slot: quote.fills[i].slot } })),
    { label: "None of these", pays: all.map(() => true) },
  ];
}
