// The same arithmetic as backend/app/core/price.py and fees.py, for the
// visitor's own amount. tests/lib.test.mjs holds the two to the same answers.
import type { Basket, Leg, Offer, Venue } from "./types";

export const SMALLEST = 5; // contracts; Polymarket takes no smaller order

export function feeFor(venue: Venue, rate: number, fills: Offer[]): number {
  const raw = fills.reduce((sum, [p, n]) => sum + rate * n * p * (1 - p), 0);
  if (raw <= 0) return 0;
  if (venue === "kalshi") {
    const cost = fills.reduce((sum, [p, n]) => sum + p * n, 0);
    return Math.ceil((cost + raw) * 10_000 - 1e-6) / 10_000 - cost;
  }
  return Math.ceil(raw * 100_000 - 1e-6) / 100_000;
}

export interface Fill {
  slot: number;
  leg: Leg;
  size: number;
  paid: number;
  fee: number;
  cost: number;
  limit: number;
}

export interface Quote {
  size: number;
  fills: Fill[];
  cost: number;
  fees: number;
  back: number;
  profit: number;
}

function buy(slot: number, leg: Leg, size: number): Fill | null {
  let left = size;
  const taken: Offer[] = [];
  for (const [price, available] of leg.offers) {
    const amount = Math.min(left, available);
    taken.push([price, amount]);
    left -= amount;
    if (left <= 1e-9) {
      const paid = taken.reduce((sum, [p, n]) => sum + p * n, 0);
      const fee = feeFor(leg.venue, leg.rate, taken);
      return { slot, leg, size, paid, fee, cost: paid + fee, limit: taken[taken.length - 1][0] };
    }
  }
  return null;
}

/** What `size` contracts of everything in the basket would cost right now. */
export function quoteAt(basket: Basket, size: number): Quote | null {
  const fills: Fill[] = [];
  for (const [i, slot] of basket.slots.entries()) {
    let best: Fill | null = null;
    for (const leg of slot.legs) {
      const fill = buy(i, leg, size);
      if (fill && (!best || fill.cost < best.cost)) best = fill;
    }
    if (basket.kind === "against") {
      if (best && best.cost < size) fills.push(best);
    } else if (!best) {
      return null;
    } else {
      fills.push(best);
    }
  }
  if (basket.kind === "against" && fills.length < 2) return null;
  const cost = fills.reduce((sum, f) => sum + f.cost, 0);
  const fees = fills.reduce((sum, f) => sum + f.fee, 0);
  const back = basket.kind === "against" ? size * (fills.length - 1) : size;
  return { size, fills, cost, fees, back, profit: back - cost };
}

/** The most profitable size that costs no more than `budget`; the smallest
 *  order if even that is over it. */
export function quoteFor(basket: Basket, budget: number): Quote | null {
  const smallest = quoteAt(basket, SMALLEST);
  if (!smallest || smallest.cost > budget) return smallest;
  const most = Math.max(SMALLEST, Math.floor(basket.size));
  const affordable = (size: number) => {
    const quote = quoteAt(basket, size);
    return quote && quote.cost <= budget ? quote : null;
  };
  // the largest size the budget reaches
  let low = SMALLEST;
  let high = most;
  while (low < high) {
    const middle = Math.ceil((low + high) / 2);
    if (affordable(middle)) low = middle;
    else high = middle - 1;
  }
  const sizes = new Set<number>([low]);
  for (const slot of basket.slots) {
    for (const leg of slot.legs) {
      let total = 0;
      for (const [, available] of leg.offers) {
        total += available;
        for (const size of [Math.floor(total), Math.ceil(total)]) if (size >= SMALLEST && size <= low) sizes.add(size);
      }
    }
  }
  let best = smallest;
  for (const size of sizes) {
    const quote = affordable(size);
    if (quote && quote.profit > best.profit) best = quote;
  }
  return best;
}

/** What that profit would be over a whole year, as a share of the money put in. */
export function yearly(quote: Quote, days: number | null): number | null {
  if (days === null || quote.cost <= 0) return null;
  return (quote.profit / quote.cost) * (365 / Math.max(days, 1));
}
