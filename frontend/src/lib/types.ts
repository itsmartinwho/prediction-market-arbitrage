// What the API sends. Written by backend/app/core/shapes.py and sweep.py.

export type Venue = "polymarket" | "kalshi";
export type Side = "yes" | "no";
/** pair: the same question on both exchanges. every: YES on all outcomes.
 *  against: NO on several outcomes. order: a wider claim and a narrower one. */
export type Kind = "pair" | "every" | "against" | "order";
export type Offer = [price: number, contracts: number];

export interface Leg {
  venue: Venue;
  side: Side;
  buy: string; // what the button on the exchange says
  id: string;
  book: string;
  label: string;
  event: string;
  url: string;
  rate: number;
  offers: Offer[];
}

export interface Slot {
  label: string;
  image?: string;
  legs: Leg[];
  pick: number | null;
  price: number | null;
  limit: number | null;
  cost: number | null;
}

export interface Basket {
  id: string;
  kind: Kind;
  title: string;
  group: string;
  group_title: string;
  image?: string;
  note: string;
  off: "" | "half" | "fair";
  late: string;
  play: boolean;
  both: boolean;
  ends: number | null;
  days: number | null;
  at: number;
  size: number;
  back: number;
  cost: number;
  fees: number;
  profit: number;
  edge: number;
  slots: Slot[];
}

export interface Counts {
  polymarket_markets?: number;
  kalshi_markets?: number;
  polymarket_events?: number;
  kalshi_events?: number;
  same_question?: number;
  both_exchanges?: number;
  games?: number;
  reviewed?: number;
  baskets?: number;
  books?: number;
  priced?: number;
  seconds?: number;
}

export interface Board {
  at: number;
  swept_at: number;
  counts: Counts;
  sources: Record<Venue, { ok: boolean; error: string | null }>;
  gaps: Basket[];
  held: Basket[];
  near: Basket[];
}

export type Dot = [id: string, title: string, kind: number, both: number, edge: number, profit: number, cost: number, days: number | null];

export interface Field {
  at: number;
  bin: number;
  low: number;
  high: number;
  bins: { both: number[]; one: number[] };
  beyond: { low: number; high: number };
  dots: Dot[];
  total: number;
}

export interface Episode {
  id: string;
  kind: Kind;
  title: string;
  image?: string;
  play: boolean;
  both: boolean;
  catch: boolean;
  first: number;
  last: number;
  ended: number | null;
  seen: number;
  profit: number;
  cost: number;
  edge: number;
  days: number | null;
}

/** when, gaps open, of them without a catch, dollars in all, best edge */
export type Pulse = [number, number, number, number, number];

export interface History {
  at: number;
  since: number | null;
  episodes: Episode[];
  pulses: Pulse[];
}

export interface Trade {
  id: string;
  at: number;
  side: "buy" | "sell";
  dollars: number;
  price: number;
  outcome: string;
  title: string;
  url: string;
  image: string;
  trader: string;
  trader_url: string;
}

export interface MarketRow {
  key: string;
  venue: Venue;
  title: string;
  label: string;
  url: string;
  image: string;
  price: number | null;
  change: number | null;
  volume: number;
  ends: number | null;
  live?: boolean;
  twin?: { key: string; venue: Venue; url: string; price: number | null; live?: boolean };
}

export interface MarketLists {
  at: number;
  apart: MarketRow[];
  hot: MarketRow[];
  movers: MarketRow[];
  closing: MarketRow[];
}

export interface SearchHit {
  venue: Venue;
  title: string;
  subtitle: string;
  url: string;
  volume: number;
  ends: number;
  markets: number;
  label: string;
  price: number | null;
  both: boolean;
}

export interface Rules {
  polymarket: RuleText | null;
  kalshi: RuleText | null;
}
export interface RuleText {
  question: string;
  rules: string;
  source: string;
  ends: string | null;
}

export interface Article {
  title: string;
  url: string;
  source: string;
  published_at?: string | null;
}
