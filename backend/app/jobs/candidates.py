"""Find events that may be the same on both exchanges and nobody has compared.

    python -m app.jobs.candidates --out review/           list what is new
    python -m app.jobs.candidates --add review/done.jsonl take verdicts in

Games and thresholds are matched by their structured fields. Everything else
(elections, awards, "will X happen by ...") only goes live once somebody has
read both sets of rules. This writes them side by side, most traded first:

    ### 23784 | KXPRESPARTY-2028

A verdict is one JSON object per line:

    {"polymarket": "23784", "kalshi": "KXPRESPARTY-2028", "relation": "same",
     "pairs": [["<polymarket market id>", "<kalshi ticker>"]], "note": "..."}

`relation` is `same`, `pm_in_k` (whenever Polymarket pays YES, Kalshi must
too, but not the reverse), `k_in_pm`, or `different` to stop asking about it.
A wrong match is far worse than a missed one: in doubt, `different`.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import math
import re
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Sequence, Set, Tuple

from app.clients.kalshi import Kalshi
from app.clients.polymarket import Polymarket
from app.core.matching.games import match_games
from app.core.matching.reviewed import FILE, fingerprint
from app.core.model import Event, Market

FILLER = set(
    "will the a an of in on by be to for and or who what when which how many is are at before after vs their his her "
    "with from do does did have has this that it its".split()
)
RELATIONS = ("same", "pm_in_k", "k_in_pm", "different")
ALIKE = 0.55


def words(text: str) -> Set[str]:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return {w for w in re.findall(r"[a-z0-9]+", re.sub(r"'s\b|[.,]", "", plain)) if w not in FILLER}


def name(market: Market) -> str:
    return " ".join(sorted(words(market.label)))


def candidates(polymarket: Sequence[Event], kalshi: Sequence[Event], known: Set[Tuple[str, str]]) -> List[Tuple[float, Event, Event]]:
    """Pairs whose titles share their rare words and whose outcomes overlap."""
    in_games = {e.key for g in match_games(polymarket, kalshi) for e in (*g.polymarket, *(row[0] for row in g.kalshi))}
    ours = [(e, words(e.title)) for e in polymarket if e.key not in in_games and not e.game_id]
    theirs = [(e, words(f"{e.title} {e.subtitle}")) for e in kalshi if e.key not in in_games]
    seen = Counter(w for _, ws in (*ours, *theirs) for w in ws)
    weight = {w: math.log((len(ours) + len(theirs)) / n) for w, n in seen.items()}

    def length(ws: Set[str]) -> float:
        return math.sqrt(sum(weight[w] ** 2 for w in ws)) or 1.0

    has: Dict[str, List[int]] = defaultdict(list)
    for i, (_, ws) in enumerate(theirs):
        for w in ws:
            has[w].append(i)
    lengths = [length(ws) for _, ws in theirs]
    out = []
    for event, ws in ours:
        shared: Dict[int, float] = defaultdict(float)
        for w in ws:
            if len(has[w]) < 2500:
                for i in has[w]:
                    shared[i] += weight[w] ** 2
        own = length(ws)
        best = sorted(((s / (own * lengths[i]), i) for i, s in shared.items()), reverse=True)[:3]
        for score, i in best:
            other = theirs[i][0]
            if score < ALIKE or (event.id, other.id) in known:
                continue
            overlap = {name(m) for m in event.markets} & {name(m) for m in other.markets}
            if overlap or (len(event.markets) == 1 and len(other.markets) == 1) or score > 0.8:
                out.append((score, event, other))
    out.sort(key=lambda c: -min(c[1].volume_24h, c[2].volume_24h))
    return out


def side_by_side(event: Event, other: Event) -> str:
    theirs = {name(m): m for m in other.markets}
    pairs = [(m, theirs[name(m)]) for m in event.markets if name(m) in theirs]
    a, b = pairs[0] if pairs else (event.markets[0], other.markets[0])
    paired = {m.key for pair in pairs for m in pair}
    lines = [
        f"### {event.id} | {other.id}",
        f"POLYMARKET {event.title}\n{event.url}\n{a.question}\n{a.rules.strip()}",
        f"KALSHI {other.title} {other.subtitle}\n{other.url}\n{b.question}\n{b.rules.strip()}",
    ]
    if pairs:
        lines.append("SAME NAME\n" + "\n".join(f"{m.id} {k.id}  {m.label}" for m, k in pairs))
    for title, markets in (("ONLY ON POLYMARKET", event.markets), ("ONLY ON KALSHI", other.markets)):
        rest = [m for m in markets if m.key not in paired]
        if rest:
            lines.append(title + "\n" + "\n".join(f"{m.id}  {m.label}" for m in rest[:40]))
    return "\n\n".join(lines)


def add(verdicts: Sequence[Dict[str, Any]], polymarket: Sequence[Event], kalshi: Sequence[Event], saved: Dict[str, Any]) -> Dict[str, Any]:
    """Put verdicts into the match list, with fingerprints of today's rules."""
    ours, theirs = {e.id: e for e in polymarket}, {e.id: e for e in kalshi}
    matches = {(m["polymarket"], m["kalshi"]): m for m in saved["matches"]}
    different = {tuple(d) for d in saved.get("different", [])}
    for v in verdicts:
        key = (v["polymarket"], v["kalshi"])
        if v["relation"] not in RELATIONS:
            raise ValueError(f"{key}: unknown relation {v['relation']!r}")
        if v["relation"] == "different":
            matches.pop(key, None)
            different.add(key)
            continue
        a, b = {m.id: m for m in ours[key[0]].markets}, {m.id: m for m in theirs[key[1]].markets}
        pairs = [[x, y, fingerprint(a[x], b[y])] for x, y in v["pairs"]]
        if not pairs or len({x for x, _, _ in pairs}) < len(pairs) or len({y for _, y, _ in pairs}) < len(pairs):
            raise ValueError(f"{key}: every market must be paired once")
        matches[key] = {"polymarket": key[0], "kalshi": key[1], "relation": v["relation"], "pairs": pairs, **({"note": v["note"]} if v.get("note") else {})}
        different.discard(key)
    return {"matches": list(matches.values()), "different": sorted(map(list, different))}


async def main(out: Path | None, done: Path | None) -> None:
    clients = Polymarket(), Kalshi()
    try:
        polymarket, kalshi = await asyncio.gather(*(c.crawl() for c in clients))
    finally:
        await asyncio.gather(*(c.close() for c in clients))
    saved = json.loads(FILE.read_text())
    if done:
        verdicts = [json.loads(line) for line in done.read_text().splitlines() if line.strip()]
        saved = add(verdicts, polymarket, kalshi, saved)
        FILE.write_text(json.dumps(saved, ensure_ascii=False, separators=(",", ":")))
        print(f"{len(verdicts)} verdicts in; {len(saved['matches'])} matched events")
    if out:
        known = {(m["polymarket"], m["kalshi"]) for m in saved["matches"]} | {tuple(d) for d in saved.get("different", [])}
        new = candidates(polymarket, kalshi, known)
        out.mkdir(parents=True, exist_ok=True)
        for i in range(0, len(new), 20):
            (out / f"{i // 20:03d}.txt").write_text("\n\n\n".join(side_by_side(a, b) for _, a, b in new[i : i + 20]))
        print(f"{len(new)} pairs to read in {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, help="write the unread pairs here")
    parser.add_argument("--add", type=Path, help="a .jsonl file of verdicts")
    args = parser.parse_args()
    asyncio.run(main(args.out, args.add))
