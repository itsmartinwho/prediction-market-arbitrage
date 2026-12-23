# prediction-market-arbitrage

Bets on Polymarket and Kalshi that cost less than they must pay back, found by reading every open market on both exchanges and priced live from their order books, fees included. It reads public data only and cannot place an order.

[![The page: a banknote cut into what each ticket costs and what is left over](docs/dashboard.jpg)](docs/dashboard.jpg)

Live at [prediction-market-arbitrage.vercel.app](https://prediction-market-arbitrage.vercel.app).

## What it looks for

| | What is bought | Why it pays |
| --- | --- | --- |
| **Same bet, two prices** | YES on one exchange, NO on the other | One of the two is right |
| **Contradiction** | YES on "by March", NO on "by January" | If it happens by January, it has happened by March |
| **Whole set** | YES on every outcome, or NO on several, when exactly one can win | One wins, the rest lose |

When these cost less than $1 for every $1 they return, the difference is the gain. Each one is priced by walking the order books level by level to the size that earns the most, with each exchange's own fee.

Two exchanges can word the same question alike and still settle it differently: a tie, a late result, who is sworn in rather than who is elected. A bet with such a corner sits under **Risky**, says which corner it is, and is never counted among the sure ones.

## What is on the page

- **The note.** The best bet as a banknote, cut to scale into what each ticket costs and what is left, with what every possible outcome pays. A slider sets your amount and everything re-prices in the browser; its notch is where the bet is full.
- **The bets.** All of them, sure or risky, by what they keep, their yearly rate or how soon the money comes back, next to a map of gain against waiting time. Any of them opens on the note, with its receipt and both sets of rules.
- **Seven ways in.** Where the two exchanges disagree, what moves, where the money is today, what ends within a day, the latest large trades on Polymarket, how rare a sure bet is, and how long one lasts. Each is a small live picture that opens into a full one; a market opens into its odds, its volume and its headlines.
- **Search** over every open event on both exchanges.

## How it works

```
every 15 min   GitHub Actions ── python -m app.jobs.sweep
               every open event on both exchanges ─▶ matches ─▶ about 35,000 order books
               ─▶ the `data` branch: the 450 or so combinations worth watching, the history, the lists

on request     browser ── /api/board ─▶ FastAPI on Vercel: re-reads those order books
                                         from both exchanges, in about a second
               browser ◀─ wss ── Polymarket's public feed moves its side between answers
```

**The sweep** (`backend/app/core/sweep.py`) reads every open market: on 23 December 2026, 80,221 on Polymarket and 140,309 on Kalshi. It builds 32,930 combinations that must pay, 10,414 of them across both exchanges, reads 34,848 order books and prices 14,507 combinations, in about a minute and a half. The rest have no book to buy from.

**Matching** never goes by similar titles alone. Games are matched by their teams, date and line, thresholds and dates by structured fields. Elections, awards and other worded questions are matched only from `backend/app/data/matches.json`, 564 pairs of events whose rules were read side by side, each with what differs. A match holds a fingerprint of the rules that were read; if either exchange edits them, it is dropped until somebody reads them again. `python -m app.jobs.candidates` lists new pairs to read.

**Sets** are only trusted when the exchange itself says that one outcome wins: Polymarket's `negRisk`, Kalshi's mutually exclusive events. "Every outcome" also needs the list to be complete, with an "Other" that is on sale or number ranges with no hole.

**Too good to be true.** A gap above 12 cents (8 in a set) is more often a misread rule than a gift. It is held back and named at the foot of the page.

**When something fails.** Every call has retries with back-off and keeps to each exchange's published or measured limits. If one exchange is down, or answers only in part, the other's bets stay up and what was last known about it is kept; gaps that could not be read are neither closed nor counted as new, and the last results are served from the `data` branch or, failing that, from the copy that ships with the code.

## Read-only

The code has no setting for a wallet or an exchange key, no signing and no order placement; tests fail if any of that is added. Every request is a GET except Polymarket's `/books`, which takes its list in a POST body. This is for research, not financial advice.

## Run it locally

Python 3.11 or newer (tests run on 3.13) and Node 20.9 or newer.

```
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --port 8000
```

```
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000`. On your machine the backend does the scheduled job's work itself: a full sweep every 10 minutes, the best order books every 20 seconds, the history in `backend/data/`, and an alert in the console, or on Telegram, when a gap opens.

### Tests

```
cd backend && pip install -r requirements-dev.txt && pytest
cd frontend && npm test && npm run lint
```

They run offline against fakes of both exchanges. The page and the backend each do the pricing arithmetic, and a shared file of cases holds them to the same answers.

## Deploy your own

[![Deploy with Vercel](https://vercel.com/button)](https://vercel.com/new/clone?repository-url=https%3A%2F%2Fgithub.com%2Fitsmartinwho%2Fprediction-market-arbitrage&project-name=prediction-market-arbitrage)

1. Import the repository. Leave **Root Directory** empty and, if asked, choose the **Services** preset: `vercel.json` names both halves. No environment variable is needed.
2. In the GitHub repository, open **Actions**, enable workflows if it is a fork, and run **Sweep** once. After that each run starts the next, 15 minutes after it began.
3. Under **Settings > Environments**, give `between-sweeps` a wait timer of 12 minutes. The pause between two sweeps then takes no machine; without the timer, a machine sits waiting.

Both are free: Vercel's Hobby plan, and GitHub Actions on a public repository. GitHub's own schedule is there only to start the chain again if it ever breaks: on 23 December 2026 it started 1 of 40 runs. GitHub also pauses schedules in a repository with no activity for 60 days. `gh workflow disable sweep.yml` stops everything.

## Settings

All optional.

| Variable | Default | What it does |
| --- | --- | --- |
| `SCANNER_MODE` | `auto` | `continuous`, `on_request`, or `auto`: on request on Vercel, continuous elsewhere |
| `CACHE_TTL_SECONDS` | `20` | How long an answer is reused, and the CDN's `s-maxage` |
| `LIVE_INTERVAL_SECONDS` | `20` | Continuous: between readings of the best order books |
| `SWEEP_INTERVAL_SECONDS` | `600` | Continuous: between full sweeps |
| `DATA_DIR` | `backend/data` | Continuous: where results and history are kept |
| `DATA_URL` | the repository's `data` branch | On request: where the scheduled job publishes |
| `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` | none | Continuous: also send alerts to Telegram |
| `ALERT_MIN_PROFIT` | `5` | Smallest gap, in dollars, worth an alert |
| `BACKEND_URL` | `http://localhost:8000` | Frontend outside Vercel: where `/api/*` goes |

## API

`GET /api/board` is everything open now, with the order book levels each bet was priced from. Also `/api/field` (what every combination costs), `/api/history?days=`, `/api/rules?pm=&k=`, `/api/trades`, `/api/markets`, `/api/search?q=`, `/api/news?title=`, `/api/status` and `/api/health`. Docs at `/api/docs`.

## Where things are

```
backend/app/
  clients/        Polymarket and Kalshi: crawling, order books, pacing, retries
  core/matching/  games, names, and the reviewed matches
  core/ladders.py claims inside one exchange that contain each other
  core/detect.py  from related claims to combinations that must pay
  core/price.py   walking the books; core/fees.py each exchange's fee
  core/sweep.py   the full pass; core/live.py the quick one; core/record.py the history
  services/       continuous mode and alerts
  jobs/           the scheduled sweep, and the list of pairs to read
frontend/src/
  components/     the page, one file a section
  lib/price.ts    the same arithmetic, for your amount
```

## Limits

- Reviewed matches expire with their markets. New ones appear on the page only after somebody reads their rules.
- Kalshi's live feed needs an account, so its prices move every 20 seconds, not continuously.
- Both tickets have to be bought before either price moves, and moving money between exchanges can cost more than a small gap earns.

## Licence

MIT, see [LICENSE](LICENSE).

By José (JJ) Martín Quesada, [@itsmartinwho](https://github.com/itsmartinwho).
