"use client";
// Polymarket's public live feed, straight from the visitor's browser. It moves
// the prices of whatever is on screen between two answers of our own API.
// Kalshi's feed needs an account, so its side moves with the API.
import { useEffect, useMemo, useState } from "react";
import type { Basket, Offer } from "./types";

const FEED = "wss://ws-subscriptions-clob.polymarket.com/ws/market";

interface Book {
  asks: Map<string, number>;
  bids: Map<string, number>;
}
export type Books = Map<string, Book>;

interface Level {
  price: string;
  size: string;
}
interface Message {
  event_type?: string;
  asset_id?: string;
  asks?: Level[];
  bids?: Level[];
  price_changes?: (Level & { asset_id: string; side: "BUY" | "SELL" })[];
}

export function applyMessage(books: Books, message: Message): boolean {
  if (message.event_type === "book" && message.asset_id) {
    const side = (levels?: Level[]) => new Map((levels ?? []).map((l) => [String(Number(l.price)), Number(l.size)]));
    books.set(message.asset_id, { asks: side(message.asks), bids: side(message.bids) });
    return true;
  }
  if (message.event_type === "price_change") {
    let changed = false;
    for (const change of message.price_changes ?? []) {
      const book = books.get(change.asset_id);
      if (!book) continue;
      const side = change.side === "SELL" ? book.asks : book.bids;
      const key = String(Number(change.price));
      if (Number(change.size) > 0) side.set(key, Number(change.size));
      else side.delete(key);
      changed = true;
    }
    return changed;
  }
  return false;
}

/** What can be bought, cheapest first. NO is the YES bids seen from behind. */
export function offersOf(book: Book, side: "yes" | "no"): Offer[] {
  const levels = [...(side === "yes" ? book.asks : book.bids)].map(
    ([p, n]): Offer => [side === "yes" ? Number(p) : Math.round((1 - Number(p)) * 1e6) / 1e6, n],
  );
  return levels.sort((a, b) => a[0] - b[0]);
}

export function withLiveOffers(basket: Basket, books: Books): Basket {
  let touched = false;
  const slots = basket.slots.map((slot) => ({
    ...slot,
    legs: slot.legs.map((leg) => {
      const book = leg.venue === "polymarket" ? books.get(leg.book) : undefined;
      if (!book) return leg;
      touched = true;
      return { ...leg, offers: offersOf(book, leg.side).slice(0, 40) };
    }),
  }));
  return touched ? { ...basket, slots } : basket;
}

/** Live books for these tokens, refreshed on screen at most four times a second. */
export function useLiveBooks(tokens: string[]): { books: Books; on: boolean } {
  const [books, setBooks] = useState<Books>(() => new Map());
  const key = useMemo(() => [...new Set(tokens)].sort().join(","), [tokens]);

  useEffect(() => {
    if (!key) return;
    let socket: WebSocket | null = null;
    let ping = 0;
    let retry = 0;
    let tries = 0;
    let pending = 0;
    let done = false;
    const wanted = key.split(",");
    const fresh: Books = new Map();

    const open = () => {
      const mine = new WebSocket(FEED);
      socket = mine;
      mine.onopen = () => {
        tries = 0;
        mine.send(JSON.stringify({ type: "market", assets_ids: wanted }));
        ping = window.setInterval(() => mine.readyState === 1 && mine.send("PING"), 10_000);
      };
      mine.onmessage = (event) => {
        if (typeof event.data !== "string" || event.data === "PONG") return;
        let parsed: Message | Message[];
        try {
          parsed = JSON.parse(event.data);
        } catch {
          return;
        }
        const changed = (Array.isArray(parsed) ? parsed : [parsed]).map((m) => applyMessage(fresh, m)).some(Boolean);
        if (changed && !pending) {
          pending = window.setTimeout(() => {
            pending = 0;
            setBooks(new Map(fresh));
          }, 250);
        }
      };
      mine.onclose = () => {
        window.clearInterval(ping);
        window.clearTimeout(pending);
        pending = 0;
        socket = null;
        // Books that no longer move must not pass for live ones.
        fresh.clear();
        if (done) return;
        setBooks(new Map());
        if (!document.hidden) retry = window.setTimeout(open, Math.min(60_000, 1000 * 2 ** tries++));
      };
    };

    const visibility = () => {
      if (document.hidden) socket?.close();
      else if (!socket) {
        window.clearTimeout(retry);
        open();
      }
    };
    open();
    document.addEventListener("visibilitychange", visibility);
    return () => {
      done = true;
      document.removeEventListener("visibilitychange", visibility);
      window.clearTimeout(retry);
      window.clearTimeout(pending);
      window.clearInterval(ping);
      socket?.close();
    };
  }, [key]);

  return { books, on: books.size > 0 };
}
