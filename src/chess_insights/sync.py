"""Incremental sync: fetch only games played since the last sync, analyse them
with Stockfish and append them to the data folder.

Safe to run from cron / launchd / Task Scheduler and from the web app at the
same time: a lock file makes concurrent runs skip instead of corrupting data.
"""

from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Callable
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

from . import engine, parse
from .fetch import fetch_chesscom, fetch_lichess

log = logging.getLogger(__name__)

OVERLAP = timedelta(days=2)       # re-fetch a small window; duplicates are dropped by id
STALE_LOCK_S = 6 * 3600           # a lock older than this is left over from a crash
FETCHERS: dict[str, Callable[[str, datetime, datetime], str]] = {
    "chesscom": fetch_chesscom, "lichess": fetch_lichess}


def games_path(data: Path) -> Path:
    return data / "games.jsonl"


def state_path(data: Path) -> Path:
    return data / "sync_state.json"


def config_path(data: Path) -> Path:
    return data / "config.json"


def load_config(data: Path) -> dict:
    p = config_path(data)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def save_config(data: Path, **values) -> dict:
    cfg = load_config(data) | {k: v for k, v in values.items() if v is not None}
    data.mkdir(parents=True, exist_ok=True)
    config_path(data).write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return cfg


def load_state(data: Path) -> dict:
    p = state_path(data)
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except json.JSONDecodeError:
        return {}


def _save_state(data: Path, state: dict) -> None:
    tmp = state_path(data).with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
    os.replace(tmp, state_path(data))


def load_games(data: Path) -> list[dict]:
    p = games_path(data)
    if not p.exists():
        return []
    return [json.loads(line) for line in p.open(encoding="utf-8") if line.strip()]


class SyncLocked(RuntimeError):
    pass


class _Lock:
    """Exclusive lock file (``O_EXCL``), portable across Linux, macOS and Windows."""

    def __init__(self, path: Path):
        self.path = path

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists() and time.time() - self.path.stat().st_mtime > STALE_LOCK_S:
            self.path.unlink(missing_ok=True)
        try:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise SyncLocked("Er loopt al een sync.") from None
        os.write(fd, str(os.getpid()).encode())
        os.close(fd)
        return self

    def __exit__(self, *exc):
        self.path.unlink(missing_ok=True)


def _since_per_platform(games: list[dict], now: datetime, years: float) -> dict[str, datetime]:
    """Start of the fetch window per platform: last known game minus a small overlap."""
    default = now - timedelta(days=round(365.25 * years))
    out: dict[str, datetime] = {}
    for g in games:
        try:
            d = datetime.strptime(g["date"], "%Y-%m-%d").replace(tzinfo=timezone.utc)
        except (KeyError, ValueError):
            continue
        if g["platform"] not in out or d > out[g["platform"]]:
            out[g["platform"]] = d
    return {p: max(default, out[p] - OVERLAP) if p in out else default for p in FETCHERS}


def fetch_new(user: str, games: list[dict], platforms: tuple[str, ...], years: float = 2.0,
              now: datetime | None = None, fetchers: dict | None = None) -> list[dict]:
    """Download the recent window per platform and return games not seen before."""
    now = now or datetime.now(timezone.utc)
    fetchers = fetchers or FETCHERS
    known = {g["id"] for g in games}
    since = _since_per_platform(games, now, years)
    new: dict[str, dict] = {}
    for name in platforms:
        try:
            pgn = fetchers[name](user, since[name], now)
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 404:
                log.info("%s: gebruiker %r niet gevonden, overgeslagen", name, user)
                continue
            raise
        for g in parse.iter_games(pgn, user, name):
            if g.id not in known:
                new[g.id] = g.to_dict()
    return sorted(new.values(), key=lambda g: (g["date"], g["id"]))


def sync(user: str, data: Path, platforms: tuple[str, ...] = ("chesscom", "lichess"),
         years: float = 2.0, nodes: int = engine.DEFAULT_NODES, workers: int | None = None,
         stockfish: str | None = None, fetchers: dict | None = None,
         analyse: bool = True) -> dict:
    """Fetch new games, append them to ``games.jsonl`` and analyse every
    game that is not in the engine cache yet. Returns the new sync state."""
    data.mkdir(parents=True, exist_ok=True)
    started = datetime.now(timezone.utc)
    state = load_state(data)
    state.update(running=True, started=started.isoformat(timespec="seconds"), error=None)
    with _Lock(data / ".sync.lock"):
        _save_state(data, state)
        try:
            games = load_games(data)
            new = fetch_new(user, games, platforms, years=years, now=started, fetchers=fetchers)
            if new:
                with games_path(data).open("a", encoding="utf-8") as fh:
                    fh.writelines(json.dumps(g) + "\n" for g in new)
                games += new
            log.info("%d nieuwe partijen (totaal %d)", len(new), len(games))
            pending = 0
            if analyse:
                cache = engine.analyse_all(games, data / "analysis.jsonl", nodes=nodes,
                                           workers=workers, stockfish=stockfish)
                pending = sum(1 for g in games if g["id"] not in cache)
            state.update(new_games=len(new), total_games=len(games), pending_analysis=pending,
                         new_ids=[g["id"] for g in new][-50:])
        except Exception as exc:
            state["error"] = f"{type(exc).__name__}: {exc}"
            log.exception("Sync mislukt")
        finally:
            state.update(running=False, last_sync=datetime.now(timezone.utc)
                         .isoformat(timespec="seconds"),
                         duration_s=round((datetime.now(timezone.utc) - started)
                                          .total_seconds(), 1))
            _save_state(data, state)
            with (data / "sync.log").open("a", encoding="utf-8") as fh:
                fh.write(f"{state['last_sync']} nieuw={state.get('new_games', 0)} "
                         f"totaal={state.get('total_games', '?')} "
                         f"fout={state['error'] or '-'}\n")
    return state
