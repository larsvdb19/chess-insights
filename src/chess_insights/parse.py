"""Turn raw PGN files into normalised game records (plain dicts, JSON-ready)."""

from __future__ import annotations

import io
import re
from collections.abc import Iterator
from dataclasses import asdict, dataclass, field
from pathlib import Path

import chess
import chess.pgn

CLK_RE = re.compile(r"\[%clk\s+(\d+):(\d+):(\d+(?:\.\d+)?)\]")
# Words that end the "family" part of an opening name.
FAMILY_END = {"Defense", "Defence", "Opening", "Game", "Gambit", "Attack", "System",
              "Countergambit", "Reversed"}


@dataclass
class Game:
    id: str
    platform: str
    url: str
    date: str                 # YYYY-MM-DD (UTC)
    time_class: str           # bullet / blitz / rapid / classical / daily
    base_s: int               # base time in seconds (0 for daily)
    inc_s: int
    color: str                # "white" or "black" (the analysed player)
    opponent: str
    my_rating: int | None
    opp_rating: int | None
    result: str               # win / draw / loss
    termination: str
    eco: str
    opening: str              # full opening name
    family: str               # opening family, e.g. "Sicilian Defense"
    moves: list[str] = field(default_factory=list)   # UCI
    clocks: list[float | None] = field(default_factory=list)  # seconds left after each ply

    def to_dict(self) -> dict:
        return asdict(self)


def parse_clock(comment: str) -> float | None:
    m = CLK_RE.search(comment or "")
    if not m:
        return None
    h, mi, s = m.groups()
    return int(h) * 3600 + int(mi) * 60 + float(s)


def parse_time_control(tc: str) -> tuple[str, int, int]:
    """Classify a PGN TimeControl tag (Chess.com thresholds on base + 40*inc)."""
    if not tc or tc == "-" or "/" in tc:
        return "daily", 0, 0
    base, _, inc = tc.partition("+")
    base_s, inc_s = int(base), int(inc or 0)
    est = base_s + 40 * inc_s
    if est < 180:
        cls = "bullet"
    elif est < 600:
        cls = "blitz"
    elif est < 3600:
        cls = "rapid"
    else:
        cls = "classical"
    return cls, base_s, inc_s


def opening_name(headers: chess.pgn.Headers) -> str:
    """Readable opening name from Lichess ``Opening`` or Chess.com ``ECOUrl``."""
    if headers.get("Opening") and headers["Opening"] != "?":
        return headers["Opening"].replace("'", "")
    url = headers.get("ECOUrl", "")
    if "/openings/" in url:
        slug = url.rsplit("/openings/", 1)[1]
        words = []
        for w in slug.split("-"):
            if w and (w[0].isdigit() or "..." in w):
                break  # trailing move list such as "3...Nf6-4.d4"
            words.append(w)
        return " ".join(words) or "Unknown"
    return "Unknown"


# Chess.com and Lichess sometimes name the same family differently.
FAMILY_ALIASES = {
    "Giuoco Piano": "Italian Game",
    "Giuoco Piano Game": "Italian Game",
    "Ruy Lopez Opening": "Ruy Lopez",
    "London": "London System",
    "Queens Pawn": "Queens Pawn Opening",
    "Queens Pawn Game": "Queens Pawn Opening",
    "Kings Pawn": "Kings Pawn Opening",
    "Kings Pawn Game": "Kings Pawn Opening",
    "Petrovs Defense": "Petrov Defense",
    "Russian Game": "Petrov Defense",
    "Caro Kann Defense": "Caro-Kann Defense",
}


def opening_family(name: str) -> str:
    """Collapse a full opening name to its family ("Sicilian Defense")."""
    name = name.split(":")[0].replace("-", " ").strip()
    words = name.split()
    family = " ".join(words[:3])
    for i, w in enumerate(words):
        if w in FAMILY_END:
            family = " ".join(words[: i + 1])
            break
    return FAMILY_ALIASES.get(family, family) or "Unknown"


def _result_for(color: str, result: str) -> str:
    if result == "1/2-1/2":
        return "draw"
    white_won = result == "1-0"
    return "win" if white_won == (color == "white") else "loss"


def _int(v: str | None) -> int | None:
    try:
        return int(v) if v else None
    except ValueError:
        return None


def game_from_pgn(pg: chess.pgn.Game, user: str, platform: str) -> Game | None:
    h = pg.headers
    if h.get("Variant", "Standard") not in ("Standard", "Standard Chess"):
        return None
    if h.get("Result") not in ("1-0", "0-1", "1/2-1/2"):
        return None
    if h.get("White", "").lower() == user.lower():
        color, opp = "white", h.get("Black", "?")
    elif h.get("Black", "").lower() == user.lower():
        color, opp = "black", h.get("White", "?")
    else:
        return None
    if pg.headers.get("FEN") and h.get("SetUp") == "1":
        return None  # non-standard start position

    moves, clocks = [], []
    for node in pg.mainline():
        moves.append(node.move.uci())
        clocks.append(node.clock())
    if len(moves) < 2:
        return None

    tclass, base, inc = parse_time_control(h.get("TimeControl", ""))
    if platform == "lichess" and "correspondence" in h.get("Event", "").lower():
        tclass = "daily"
    url = h.get("Link") or h.get("Site", "")
    gid = f"{platform}:{url.rstrip('/').rsplit('/', 1)[-1]}"
    date = (h.get("UTCDate") or h.get("Date", "")).replace(".", "-")
    name = opening_name(h)
    mine, theirs = ("WhiteElo", "BlackElo") if color == "white" else ("BlackElo", "WhiteElo")
    return Game(
        id=gid, platform=platform, url=url, date=date, time_class=tclass,
        base_s=base, inc_s=inc, color=color, opponent=opp,
        my_rating=_int(h.get(mine)), opp_rating=_int(h.get(theirs)),
        result=_result_for(color, h["Result"]),
        termination=h.get("Termination", ""), eco=h.get("ECO", "?"),
        opening=name, family=opening_family(name), moves=moves, clocks=clocks,
    )


def iter_games(pgn_text: str, user: str, platform: str) -> Iterator[Game]:
    stream = io.StringIO(pgn_text)
    while True:
        pg = chess.pgn.read_game(stream)
        if pg is None:
            return
        g = game_from_pgn(pg, user, platform)
        if g is not None:
            yield g


def load_raw(raw_dir: Path, user: str) -> list[Game]:
    """Parse every ``<platform>.pgn`` in ``raw_dir`` and de-duplicate by id."""
    games: dict[str, Game] = {}
    for path in sorted(raw_dir.glob("*.pgn")):
        for g in iter_games(path.read_text(encoding="utf-8"), user, path.stem):
            games[g.id] = g
    return sorted(games.values(), key=lambda g: (g.date, g.id))
