import { count } from "@/lib/format";
import type { Board } from "@/lib/types";

/** From every open market down to the few that cannot lose, on a log scale. */
export function Funnel({ board, caught, sure }: { board: Board; caught: number; sure: number }) {
  const c = board.counts;
  const steps: [number, string, string][] = [
    [(c.polymarket_markets ?? 0) + (c.kalshi_markets ?? 0), "open markets", "all"],
    [c.baskets ?? 0, "combinations that must pay", "all"],
    [c.priced ?? 0, "with something on sale", "all"],
    [sure + caught, "cost less than they pay", "gap"],
    [sure, "can’t lose", "sure"],
  ];
  const most = Math.log(Math.max(2, steps[0][0]));
  return (
    <ol className="funnel">
      {steps.map(([n, name, tone]) => <li key={name}><i className={tone} style={{ width: `${(100 * Math.log(Math.max(1.2, n))) / most}%` }} /><b>{count(n)}</b><span>{name}</span></li>)}
    </ol>
  );
}
