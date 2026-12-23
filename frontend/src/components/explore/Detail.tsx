"use client";
import { useQuery } from "@tanstack/react-query";
import { getNews } from "@/lib/api";
import { compactDollars, lasted, percent, tidy } from "@/lib/format";
import { nameOf } from "@/lib/names";
import type { MarketRow } from "@/lib/types";
import { Face } from "../Face";
import { Coins, Fall, Hourglass, Out, Paper, Up, Venue } from "../Icons";

/** One market, opened: its odds where it can be bought, what trades, when it
 *  ends, and the latest headlines. */
export function Detail({ row, now, face = true }: { row: MarketRow; now: number; face?: boolean }) {
  const news = useQuery({ queryKey: ["news", row.title, row.label], queryFn: () => getNews(row.label ? `${row.title} ${row.label}` : row.title), staleTime: 600_000, refetchInterval: false });
  const { who, what } = nameOf(row.title, row.label);
  const change = row.change ?? 0;
  const ends = row.ends ? row.ends - now : 0;
  const odds = [{ venue: row.venue, price: row.price, url: row.url }, ...(row.twin ? [row.twin] : [])];
  return (
    <div className="detail">
      {face && <div className="subject"><Face src={row.image} about={row.title} size={52} lit /><span title={tidy(row.title)}><b>{who}</b>{what && <small>{what}</small>}</span></div>}
      <div className="odds-at">
        {odds.map((o) => <a key={o.venue} className={o.venue} href={o.url} target="_blank" rel="noopener noreferrer"><Venue venue={o.venue} size={18} /><b>{o.price === null ? "–" : percent(o.price, o.price < 0.1 || o.price > 0.9 ? 1 : 0)}</b><Out size={14} /></a>)}
      </div>
      <ul className="facts-of">
        {Math.abs(change) >= 0.005 && <li data-tip="In a day">{change > 0 ? <Up size={16} /> : <Fall size={16} />}{Math.abs(change * 100).toFixed(0)}</li>}
        <li data-tip="Traded in a day"><Coins size={18} />{compactDollars(row.volume)}</li>
        {ends > 0 && <li data-tip="Until it ends"><Hourglass size={18} />{lasted(ends)}</li>}
      </ul>
      {news.data && news.data.articles.length > 0 && <ul className="headlines">{news.data.articles.slice(0, 3).map((a) => <li key={a.url}><Paper size={16} /><a href={a.url} target="_blank" rel="noopener noreferrer">{a.title}</a></li>)}</ul>}
    </div>
  );
}
