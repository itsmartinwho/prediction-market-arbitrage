// The page calls the API on its own origin: on Vercel /api/* goes to the
// Python service, elsewhere next.config.js passes it on to BACKEND_URL.
import type { Article, Board, Field, History, MarketLists, Rules, SearchHit, Trade } from "./types";

const TIMEOUT_MS = 28_000;

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number | null,
  ) {
    super(message);
  }
}

async function get<T>(path: string, signal?: AbortSignal): Promise<T> {
  const limit = AbortSignal.timeout(TIMEOUT_MS);
  let response: Response;
  try {
    response = await fetch(path, { signal: signal ? AbortSignal.any([signal, limit]) : limit });
  } catch {
    throw new ApiError("No answer", null);
  }
  if (!response.ok) throw new ApiError(`Answered ${response.status}`, response.status);
  return response.json() as Promise<T>;
}

export const getBoard = () => get<Board>("/api/board");
export const getField = () => get<Field>("/api/field");
export const getHistory = () => get<History>("/api/history?days=14");
export const getTrades = () => get<{ at: number; trades: Trade[] }>("/api/trades?min_dollars=5000&limit=80");
export const getMarkets = () => get<MarketLists>("/api/markets");
export const getSearch = (q: string, signal?: AbortSignal) =>
  get<{ searched: number; total: number; results: SearchHit[] }>(`/api/search?q=${encodeURIComponent(q)}&limit=24`, signal);
export const getNews = (title: string) => get<{ articles: Article[] }>(`/api/news?title=${encodeURIComponent(title.slice(0, 200))}`);
export const getRules = (pm?: string, k?: string) => {
  const query = new URLSearchParams();
  if (pm) query.set("pm", pm);
  if (k) query.set("k", k);
  return get<Rules>(`/api/rules?${query}`);
};
