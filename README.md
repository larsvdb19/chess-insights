# chess-insights

[![CI](https://github.com/larsvdb19/chess-insights/actions/workflows/ci.yml/badge.svg)](https://github.com/larsvdb19/chess-insights/actions/workflows/ci.yml)

Analyse your own online chess games with Stockfish and turn the results into a
concrete training plan.

`chess-insights` downloads every game a player has played on **Chess.com** and
**Lichess** in a given period, runs **Stockfish** over every position, and
produces a self-contained HTML dashboard plus a Markdown report with:

- results per **time control, colour and opening**, compared with the score the
  rating difference predicts (so you see where you *lose* points, not just where
  you lose games);
- **inaccuracies, mistakes and blunders per game phase** (opening / middlegame /
  endgame) and average centipawn loss;
- **time usage**: thinking time per phase, blunder rate by remaining clock, time
  trouble, games lost on time, mistakes made too quickly;
- **recurring patterns** in your mistakes (hanging pieces, missed forks, allowed
  combinations, missed mates, endgame technique, ...);
- **conversion**: how often you win won positions and save lost ones;
- a **personal training plan**: openings to revise, tactical themes to drill, a
  weekly schedule and a ranked list of your own most instructive games.

The example report in [`reports/`](reports/) is generated from my own games
(Chess.com / Lichess user `larsvdb16`, ~2000 rapid/blitz).
Open [`reports/index.html`](reports/index.html) in a browser or read
[`reports/REPORT.md`](reports/REPORT.md) directly on GitHub.

> The generated report and CLI messages are in Dutch; code and documentation are in English.

![Dashboard screenshot](reports/screenshot.png)

### Key findings from my own games (3,196 games, Dec 2024 – Nov 2026)

- **Middlegame** is the weakest phase: 4.3 mistakes+blunders per 100 moves
  (opening 1.1, endgame 3.8) and the decisive mistake in 36% of losses.
- **Clock pressure**: with <10% of the clock left the blunder rate is 4× higher
  than with >50% left (3.9 vs 0.9 per 100 moves); 208 games lost on time.
- **Conversion**: 209 of 1,498 winning positions (≥85% win probability) were
  not won, worth ~180 points.
- **Openings** losing the most points vs. expectation: 1.d4 d5 2.Nf3 as Black,
  1.c4 e5 2.Nc3 Nf6 as Black, and the Philidor (1.e4 e5 2.Nf3 d6) as White.
- Most frequent pattern behind mistakes: **leaving a piece en prise** (773×).

## Quick start

```bash
# 1. Stockfish (any recent version)
sudo apt install stockfish        # macOS: brew install stockfish
                                  # Windows: download from stockfishchess.org and pass --stockfish

# 2. Install
git clone https://github.com/larsvdb19/chess-insights.git
cd chess-insights
pip install -e ".[dev]"

# 3. Everything in one go: download, analyse, report
chess-insights all <username> --years 2

# Or start the interactive app (see below)
./start.sh
```

Or step by step:

```bash
chess-insights fetch   <username> --years 2 --platforms chesscom lichess
chess-insights analyse --nodes 30000 --workers 4      # resumable: re-run to continue
chess-insights report  <username> --out reports
```

The analysis is cached in `data/analysis.jsonl` (one line per game). Interrupt
it at any time and re-run: finished games are skipped, and a later run with a
higher `--nodes` re-analyses games that were done with a lower budget.

## Interactive app (localhost) with automatic sync

Besides the static report there is a local web app that keeps itself up to date.

![Interactive app](reports/app-screenshot.png)

```bash
./start.sh            # macOS / Linux   (or: make run, or double-click start.command on macOS)
start.bat             # Windows         (double-click in Explorer)
```

The first start creates a virtualenv in `.venv`, installs the package, asks for
your username once (stored in `data/config.json`) and opens
<http://localhost:8765> in your browser. Starting it again while it is already
running just opens the browser.

**What it does**

- **Filters** on period, time control, colour, opening family and game phase;
  every number, chart and the training plan are recomputed for the selection
  (the filter state lives in the URL, so views can be bookmarked).
- **Progress over time**: rating per time control, accuracy, mistakes and
  blunders per 100 moves and score, per month (per week for short periods) with
  a rolling average.
- **Weak spots**: errors per phase, blunder rate by remaining clock, recurring
  tactical patterns, conversion of winning positions, phase of the decisive
  mistake in losses.
- **Openings** ranked by points lost versus rating expectation, with the
  weakest move order; click a row to filter on it.
- **Most instructive games** with the critical move, the engine's better move
  and a link to the game; tick them off once reviewed (kept in the browser).
- **Training plan** and weekly schedule, recalculated for the current filters.
- **Ask Claude**: a chat panel where Claude answers questions using your data (see below).

**Automatic sync.** While the app runs it syncs every 6 hours (change with
`./start.sh --every 3`, disable with `--every 0`), and the *Nu synchroniseren*
button syncs on demand. A sync is incremental: it only downloads the window
since your newest stored game (with a two-day overlap), drops duplicates by
game id, appends new games to `data/games.jsonl` and analyses only games that
are not in `data/analysis.jsonl` yet. The dashboard picks up the new games
without a restart. A lock file prevents two syncs from running at once, and the
outcome of each run is written to `data/sync_state.json` and `data/sync.log`.

```bash
chess-insights sync              # one incremental sync from the command line
```

### Ask Claude about your games

The *Vraag Claude* button opens a chat panel. Claude (`claude-opus-5-5`, Anthropic
Messages API) answers questions such as "why do I lose points with Black against
1.d4?" or "walk me through my last rapid loss" by calling local tools that query
the analysed games:

| Tool | Returns |
|---|---|
| `get_overview` | score vs. rating expectation, errors per phase, clock usage, conversion, mistake patterns, progress per month (filterable) |
| `list_games` | games filtered by time control, colour, opening, period, result or opponent, sortable by accuracy or biggest mistake |
| `get_game` | one game move by move: SAN, clock, engine evaluation before/after each own move, win-% lost, best move, pattern tags |
| `get_openings`, `get_instructive_games`, `get_training_plan` | the same tables the dashboard shows |

The dashboard's active filters are passed along with each question, and every
instructive game and game row has a shortcut to ask about that game. The chat
loop runs in the local server (manual tool-use loop, full assistant content
appended each turn, server-side refusal fallback enabled); only the tool results
Claude asks for are sent to the API.

**Sign-in** (usage is billed to a Claude Console account, separate from a claude.ai subscription):

1. `ant auth login` in a terminal (browser sign-in, no key needed), or
2. create an API key at <https://platform.claude.com/keys/api-keys> and paste it
   via the ⚙ button in the chat panel. It is stored only in `data/secrets.json`
   (git-ignored); `ANTHROPIC_API_KEY` in the environment works too.

POST endpoints require a custom header and a same-origin `Origin`, so other web
pages cannot trigger syncs or spend credits through the local server.

### Use your Claude plan instead of the API (MCP)

The same tools are also available as an MCP server, so you can ask the
questions in a normal Claude Desktop (or Claude Code) conversation; usage then
counts against your Claude plan instead of pay-per-use API credits.

```bash
chess-insights mcp install     # Windows: .venv\Scripts\chess-insights mcp install
```

This adds a `schaaktool` entry to `claude_desktop_config.json` (a `.bak` copy of
the old file is kept; on Windows both the regular and the Microsoft Store
location are handled) and prints the matching `claude mcp add` command for
Claude Code. Restart Claude Desktop completely and ask e.g. *"Wat is mijn
grootste zwakte in blitz?"*. The server (`chess-insights mcp serve`) re-reads the
data on every call, so games added by a sync show up without a restart.

### Desktop shortcut

```bash
chess-insights shortcut      # Windows: .venv\Scripts\chess-insights shortcut
```

Creates a *Schaaktool* shortcut with the app icon (`assets/icon.ico`) on the
desktop: a `.lnk` to `start.bat` on Windows (console starts minimised), a
`.desktop` launcher on Linux and a `.command` launcher on macOS.

### Syncing when the app is closed

To keep syncing in the background, register the sync with the operating
system's scheduler (uses the Python of the current virtualenv):

```bash
.venv/bin/chess-insights schedule install --every 6     # macOS / Linux
.venv\Scripts\chess-insights schedule install --every 6  # Windows
chess-insights schedule status | remove
```

| OS | What `schedule install` does | Manual alternative |
|---|---|---|
| Linux | adds a tagged line to your crontab (`crontab -l`) | `17 */6 * * * /path/.venv/bin/chess-insights sync --data /path/data` |
| macOS | writes `~/Library/LaunchAgents/com.chess-insights.sync.plist` (`StartInterval`) and loads it with `launchctl` | `launchctl load` / `unload` that plist |
| Windows | creates the Task Scheduler task `chess-insights-sync` with `schtasks /SC HOURLY /MO 6` | Task Scheduler → *Create Basic Task* → run `.venv\Scripts\chess-insights.exe sync --data C:\path\data` |

Scheduled runs log to `data/sync.out.log`. If Stockfish is not on your `PATH`,
start once with `--stockfish /path/to/stockfish` (or set `STOCKFISH_PATH`); the
path is remembered in `data/config.json` for scheduled runs.

### Reusing an existing analysis

Analysing two years of games takes about an hour. If you already have
`games.jsonl` and `analysis.jsonl` from an earlier run, copy them into `data/`
before the first start: the sync then only adds what is new.

### Architecture of the app

| Module | Responsibility |
|---|---|
| `sync.py` | Incremental fetch per platform, de-duplication, append-only storage, lock file, sync state/log. |
| `app.py` | Standard-library HTTP server (no extra dependencies), JSON API, in-memory rows with an on-disk pickle cache so restarts take < 1 s, background scheduler. |
| `web/index.html` | Single-file front end (vanilla JS, inline SVG charts with hover tooltips, light/dark mode). |
| `schedule.py` | Installs/removes the cron, launchd or Task Scheduler entry. |
| `mcp_server.py` | The same tools as an MCP server (stdio) plus `mcp install` for Claude Desktop. |
| `assistant.py` | Claude chat: tool definitions over the local data, tool-use loop, credential handling. |
| `shortcut.py` | Desktop shortcut with the app icon (`assets/`, regenerated by `assets/make_icon.py`). |

## How it works

```
Chess.com / Lichess API
  → fetch.py   (raw PGN)
  → parse.py   (game records)
  → engine.py  (Stockfish, cached)
  → moves.py   (judge every move)
  → stats.py → plan.py
  → report.py  (index.html, REPORT.md, summary.json)
```

| Module | Responsibility |
|---|---|
| `fetch.py` | Public Chess.com monthly archives and Lichess game export (with clocks), with rate-limit back-off. |
| `parse.py` | PGN → normalised game records: colour, result, ratings, time class, opening family, moves (UCI), clock after each move. |
| `engine.py` | Runs Stockfish in a process pool (one single-threaded engine per worker) with a JSONL cache. |
| `moves.py` | Judges every move: win-probability loss, error class, game phase, time spent, pattern tags. |
| `stats.py` | Aggregates moves and games into the report statistics. |
| `plan.py` | Rule-based training plan derived from the statistics. |
| `report.py` | Self-contained HTML dashboard (inline SVG charts, light/dark mode) and Markdown report. |
| `sync.py`, `app.py`, `schedule.py` | Incremental sync, local web app and OS scheduling (see above). |

### Methodology

**Engine budget.** Every position is searched with a fixed node budget
(default **30,000 nodes**, roughly depth 13-15 for Stockfish 16) on a single
thread. A node limit is deterministic and independent of machine load, so
results are reproducible. Each game needs N+1 searches for N moves, since the
evaluation of the position after a move is the evaluation of that move. On a
4-core laptop ~3,200 games (~245,000 positions) take about 50 minutes. Raise
`--nodes` for more depth; blunder detection at club level is already stable at
this budget.

**Move quality.** Scores are converted to a win probability for the side to move
with the Lichess model `50 + 50·(2/(1+e^(−0.00368208·cp)) − 1)`. A move that loses
≥10 / ≥20 / ≥30 percentage points is an inaccuracy / mistake / blunder (the
Lichess definitions). Accuracy per move uses the Lichess accuracy formula.

**Game phase** (simplified version of Lichess' *Divider*): endgame once at most
six queens/rooks/minor pieces remain; opening for the first 15 moves as long as
the position is neither simplified (≤10 pieces) nor has a cleared back rank;
middlegame otherwise.

**Expected score.** Each game's expected score comes from the Elo formula and
the two ratings. *Points vs. expected* (actual − expected) per opening shows
where you lose points against equally rated opponents.

**Pattern tags** for mistakes and blunders are heuristics on the engine output:

| Tag | Rule |
|---|---|
| missed mate / mate allowed | engine saw a forced mate before / after the move |
| back rank | allowed mate delivered by a rook or queen on the first/last rank |
| hanging piece | opponent's best reply captures a piece (≥ minor) that is undefended or worth more than the capturer |
| fork allowed / missed fork | the (opponent's) best move attacks two pieces it gains on, or the king plus a piece |
| missed material win | the best move captured a piece (≥ minor) |
| missed pin, missed promotion | the best move creates a new pin / promotes |
| combination allowed / missed combination | the engine's principal variation wins ≥2 pawns of material within a few moves |
| king attack allowed | the opponent's principal variation contains repeated checks |
| endgame technique / positional | none of the above, by phase |

**Instructive games** are ranked by the size of the decisive mistake, how much
advantage was thrown away and the time control (slower games weigh more, pure
time scrambles less).

## Development

```bash
pip install -e ".[dev]"
pytest -q            # unit tests; the engine test runs when Stockfish is installed
ruff check src tests
```

CI runs lint and tests on Python 3.10, 3.12 and 3.13 with Stockfish installed.

## Limitations

- Pattern tags are heuristics, not a full tactical classifier; read them as
  "where to look", not as ground truth.
- Chess.com PGNs contain clock times but no thinking time for daily games, so
  time statistics only cover bullet, blitz and rapid.
- Opening names differ slightly between platforms; common aliases are merged
  (`parse.FAMILY_ALIASES`).

## License

MIT
