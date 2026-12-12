"""Run Stockfish over every position of every game, with a resumable cache.

For each game we store one entry per position (start position + after every
ply): the engine score from White's point of view and the engine's best move.
The score of the position *after* a move is the evaluation of that move, so
N+1 searches per game are enough to judge all N moves.

Search budget is a fixed node count per position (default 30k nodes, roughly
depth 13-15 for Stockfish 16). A node limit is deterministic, independent of
machine load, and makes results reproducible.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
from functools import partial
from multiprocessing import Pool
from pathlib import Path

import chess
import chess.engine

log = logging.getLogger(__name__)

DEFAULT_NODES = 30_000
_engine: chess.engine.SimpleEngine | None = None


def find_stockfish(explicit: str | None = None) -> str:
    candidates = [explicit, os.environ.get("STOCKFISH_PATH"), shutil.which("stockfish"),
                  "/usr/games/stockfish", "/usr/local/bin/stockfish"]
    for c in candidates:
        if c and Path(c).exists():
            return c
    raise FileNotFoundError(
        "Stockfish not found. Install it (apt install stockfish / brew install stockfish) "
        "or pass --stockfish /path/to/stockfish or set STOCKFISH_PATH.")


def _init_worker(path: str, hash_mb: int) -> None:
    global _engine
    _engine = chess.engine.SimpleEngine.popen_uci(path)
    _engine.configure({"Threads": 1, "Hash": hash_mb})


def score_to_json(score: chess.engine.PovScore) -> dict:
    w = score.white()
    if w.is_mate():
        return {"cp": None, "mate": w.mate()}
    return {"cp": w.score(), "mate": None}


def analyse_game(game: dict, nodes: int) -> dict:
    """Analyse one game dict (from :mod:`parse`) in the worker's engine."""
    assert _engine is not None
    board = chess.Board()
    positions = []
    _engine.configure({"Clear Hash": None})
    for i in range(len(game["moves"]) + 1):
        if board.is_game_over(claim_draw=False):
            outcome = board.outcome()
            if outcome and outcome.winner is not None:
                # Side to move is mated: mate already delivered.
                positions.append({"cp": None, "mate": None, "best": None,
                                  "over": "white" if outcome.winner else "black"})
            else:
                positions.append({"cp": 0, "mate": None, "best": None, "over": "draw"})
        else:
            info = _engine.analyse(board, chess.engine.Limit(nodes=nodes))
            entry = score_to_json(info["score"])
            pv = info.get("pv") or []
            entry["best"] = pv[0].uci() if pv else None
            entry["pv"] = [m.uci() for m in pv[:6]]
            positions.append(entry)
        if i < len(game["moves"]):
            board.push_uci(game["moves"][i])
    return {"id": game["id"], "nodes": nodes, "positions": positions}


def _work(game: dict, nodes: int) -> dict:
    return analyse_game(game, nodes)


def load_cache(path: Path) -> dict[str, dict]:
    cache: dict[str, dict] = {}
    if path.exists():
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    rec = json.loads(line)
                    cache[rec["id"]] = rec
    return cache


def analyse_all(games: list[dict], cache_path: Path, nodes: int = DEFAULT_NODES,
                workers: int | None = None, stockfish: str | None = None,
                hash_mb: int = 64, limit: int | None = None) -> dict[str, dict]:
    """Analyse every game not yet in the cache; append results as JSON lines."""
    path = find_stockfish(stockfish)
    cache = load_cache(cache_path)
    todo = [g for g in games if g["id"] not in cache or cache[g["id"]]["nodes"] < nodes]
    if limit is not None:
        todo = todo[:limit]
    workers = workers or max(1, (os.cpu_count() or 2))
    log.info("%d games cached, %d to analyse (%d nodes/position, %d workers)",
             len(cache), len(todo), nodes, workers)
    if not todo:
        return cache
    cache_path.parent.mkdir(parents=True, exist_ok=True)
    done = 0
    # multiprocessing.Pool (not ProcessPoolExecutor): its __exit__ terminates
    # workers, so the engine subprocesses cannot keep the pool alive.
    with Pool(workers, initializer=_init_worker, initargs=(path, hash_mb)) as pool, \
            cache_path.open("a", encoding="utf-8") as out:
        for rec in pool.imap_unordered(partial(_work, nodes=nodes), todo):
            cache[rec["id"]] = rec
            out.write(json.dumps(rec, separators=(",", ":")) + "\n")
            out.flush()
            done += 1
            if done % 50 == 0 or done == len(todo):
                log.info("analysed %d/%d games", done, len(todo))
    return cache
