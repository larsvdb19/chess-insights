"""Download games from the public Chess.com and Lichess APIs.

Both APIs are public and need no authentication. Games are stored as raw PGN
so that every later step (parsing, analysis) can be re-run offline.
"""

from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import requests

log = logging.getLogger(__name__)

USER_AGENT = "chess-insights/0.1 (+https://github.com/larsvdb19/chess-insights)"
CHESSCOM_API = "https://api.chess.com/pub/player/{user}/games/archives"
LICHESS_API = "https://lichess.org/api/games/user/{user}"


def _session() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = USER_AGENT
    return s


def _get(session: requests.Session, url: str, **kwargs) -> requests.Response:
    """GET with a simple retry/backoff for rate limits (HTTP 429)."""
    for attempt in range(5):
        resp = session.get(url, timeout=60, **kwargs)
        if resp.status_code == 429:
            wait = 60 if "lichess" in url else 2 ** attempt
            log.warning("Rate limited by %s, waiting %ss", url, wait)
            time.sleep(wait)
            continue
        resp.raise_for_status()
        return resp
    raise RuntimeError(f"Giving up on {url} after repeated rate limiting")


def archive_months(since: datetime, until: datetime) -> list[tuple[int, int]]:
    """Return all (year, month) tuples between two datetimes, inclusive."""
    months = []
    y, m = since.year, since.month
    while (y, m) <= (until.year, until.month):
        months.append((y, m))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return months


def fetch_chesscom(user: str, since: datetime, until: datetime) -> str:
    """Return all Chess.com games of ``user`` in the window as one PGN string."""
    session = _session()
    archives = _get(session, CHESSCOM_API.format(user=user.lower())).json()["archives"]
    wanted = {f"{y}/{m:02d}" for y, m in archive_months(since, until)}
    pgns: list[str] = []
    for url in archives:
        if url[-7:] not in wanted:
            continue
        for game in _get(session, url).json().get("games", []):
            if game.get("rules", "chess") != "chess" or "pgn" not in game:
                continue  # skip Chess960, bughouse, ...
            end = datetime.fromtimestamp(game.get("end_time", 0), tz=timezone.utc)
            if since <= end <= until:
                pgns.append(game["pgn"].strip())
    log.info("Chess.com: %d games", len(pgns))
    return "\n\n".join(pgns) + ("\n" if pgns else "")


def fetch_lichess(user: str, since: datetime, until: datetime) -> str:
    """Return all standard Lichess games of ``user`` in the window as PGN."""
    params = {
        "since": int(since.timestamp() * 1000),
        "until": int(until.timestamp() * 1000),
        "clocks": "true",
        "opening": "true",
        "evals": "false",
        "perfType": "ultraBullet,bullet,blitz,rapid,classical,correspondence",
    }
    resp = _get(_session(), LICHESS_API.format(user=user), params=params,
                headers={"Accept": "application/x-chess-pgn"})
    text = resp.text.strip()
    n = text.count('[Event "')
    log.info("Lichess: %d games", n)
    return text + ("\n" if text else "")


def fetch_all(user: str, out_dir: Path, years: float = 2.0,
              platforms: tuple[str, ...] = ("chesscom", "lichess"),
              now: datetime | None = None) -> dict[str, Path]:
    """Fetch games from each platform into ``out_dir/<platform>.pgn``."""
    until = now or datetime.now(timezone.utc)
    since = until - timedelta(days=round(365.25 * years))
    out_dir.mkdir(parents=True, exist_ok=True)
    fetchers = {"chesscom": fetch_chesscom, "lichess": fetch_lichess}
    written = {}
    for name in platforms:
        try:
            pgn = fetchers[name](user, since, until)
        except requests.HTTPError as exc:
            if exc.response is not None and exc.response.status_code == 404:
                log.warning("%s: user %r not found, skipping", name, user)
                continue
            raise
        path = out_dir / f"{name}.pgn"
        path.write_text(pgn, encoding="utf-8")
        written[name] = path
    return written
