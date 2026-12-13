"""Aggregate per-move judgements into the numbers shown in the report."""

from __future__ import annotations

from collections import Counter, defaultdict
from statistics import mean, median

import chess

from .moves import MoveEval, evaluate_game

PHASES = ("opening", "middlegame", "endgame")
TIME_CLASSES = ("bullet", "blitz", "rapid", "classical", "daily")
SCORE = {"win": 1.0, "draw": 0.5, "loss": 0.0}
CLOCK_BUCKETS = ((0.5, "> 50%"), (0.2, "20-50%"), (0.1, "10-20%"), (0.0, "< 10%"))


def expected_score(me: int | None, opp: int | None) -> float | None:
    if me is None or opp is None:
        return None
    return 1 / (1 + 10 ** ((opp - me) / 400))


def _rate(n: int, d: int, per: int = 100) -> float:
    return round(per * n / d, 2) if d else 0.0


def _cpl(m: MoveEval) -> int:
    clamp = lambda x: max(-1000, min(1000, x))  # noqa: E731
    return max(0, clamp(m.cp_before) - clamp(m.cp_after))


def clock_bucket(m: MoveEval, base: int) -> str | None:
    if m.clock is None or not base:
        return None
    frac = m.clock / base
    for lo, name in CLOCK_BUCKETS:
        if frac > lo:
            return name
    return CLOCK_BUCKETS[-1][1]


def game_row(g: dict, a: dict) -> dict | None:
    """Judge every move of one game and condense it into a report row."""
    ev = evaluate_game(g, a)
    if not ev:
        return None
    late = [m for m in ev if m.ply >= 10]
    return {"game": g, "moves": ev, "score": SCORE[g["result"]],
            "expected": expected_score(g["my_rating"], g["opp_rating"]),
            "accuracy": mean(m.accuracy for m in ev),
            "acpl": mean(_cpl(m) for m in ev),
            "max_wp": max((m.wp_after for m in late), default=50),
            "min_wp": min((m.wp_after for m in late), default=50)}


def prepare_rows(games: list[dict], analyses: dict[str, dict]) -> list[dict]:
    """One row per analysed game (the expensive step: replays every move)."""
    rows = []
    for g in games:
        a = analyses.get(g["id"])
        if a:
            r = game_row(g, a)
            if r:
                rows.append(r)
    return rows


def build(games: list[dict], analyses: dict[str, dict]) -> dict:
    """Compute every statistic for the report from games + engine analyses."""
    return aggregate(prepare_rows(games, analyses))


def aggregate(rows: list[dict]) -> dict:
    """Statistics for a (possibly filtered) list of rows from :func:`prepare_rows`."""
    all_moves: list[tuple[dict, MoveEval]] = [(r["game"], m) for r in rows for m in r["moves"]]

    return {
        "n_games": len(rows),
        "overview": _overview(rows),
        "by_time_class": _group(rows, lambda r: r["game"]["time_class"]),
        "by_color": _group(rows, lambda r: r["game"]["color"]),
        "by_platform": _group(rows, lambda r: r["game"]["platform"]),
        "openings": _openings(rows),
        "phases": _phases(all_moves),
        "time": _time(rows, all_moves),
        "conversion": _conversion(rows),
        "motifs": _motifs(all_moves),
        "losses": _losses(rows),
        "rating": _rating(rows),
        "lessons": _lessons(rows),
        "_rows": rows,
    }


def _summary(rs: list[dict]) -> dict:
    n = len(rs)
    res = Counter(r["game"]["result"] for r in rs)
    exp = [r["expected"] for r in rs if r["expected"] is not None]
    act = [r["score"] for r in rs if r["expected"] is not None]
    return {
        "games": n, "win": res["win"], "draw": res["draw"], "loss": res["loss"],
        "score": round(100 * sum(r["score"] for r in rs) / n, 1) if n else 0,
        "vs_expected": round(sum(act) - sum(exp), 1) if exp else 0.0,
        "accuracy": round(mean(r["accuracy"] for r in rs), 1) if n else 0,
        "acpl": round(mean(r["acpl"] for r in rs), 1) if n else 0,
    }


def _overview(rows):
    s = _summary(rows)
    dates = sorted(r["game"]["date"] for r in rows)
    s["first"], s["last"] = (dates[0], dates[-1]) if dates else ("", "")
    return s


def _group(rows, key):
    groups = defaultdict(list)
    for r in rows:
        groups[key(r)].append(r)
    return {k: _summary(v) for k, v in sorted(groups.items(), key=lambda kv: -len(kv[1]))}


def _openings(rows, min_games: int = 12):
    out = []
    groups = defaultdict(list)
    for r in rows:
        groups[(r["game"]["color"], r["game"]["family"])].append(r)
    for (color, fam), rs in groups.items():
        if len(rs) < min_games or fam == "Unknown":
            continue
        s = _summary(rs)
        op_moves = [m for r in rs for m in r["moves"] if m.phase == "opening"]
        s.update(color=color, family=fam,
                 opening_acpl=round(mean(_cpl(m) for m in op_moves), 1) if op_moves else 0,
                 opening_errors=_rate(sum(m.cls in ("mistake", "blunder") for m in op_moves),
                                      len(op_moves)),
                 per_game_vs_exp=round(s["vs_expected"] / len(rs), 3))
        variations = Counter(r["game"]["opening"] for r in rs)
        s["top_lines"] = [v for v, _ in variations.most_common(3)]
        s["move_lines"] = _move_lines(rs)
        out.append(s)
    out.sort(key=lambda s: s["vs_expected"])
    return out


def san_line(moves: list[str], plies: int = 4) -> str:
    """'1.d4 d5 2.Nf3 Nf6' for the first ``plies`` UCI moves."""
    board = chess.Board()
    out = []
    for i, uci in enumerate(moves[:plies]):
        move = chess.Move.from_uci(uci)
        out.append((f"{i // 2 + 1}." if i % 2 == 0 else "") + board.san(move))
        board.push(move)
    return " ".join(out)


def _move_lines(rs, min_games: int = 6, top: int = 3):
    """Most common first-4-ply sequences in a group, worst-scoring first."""
    groups = defaultdict(list)
    for r in rs:
        groups[san_line(r["game"]["moves"])].append(r["score"])
    lines = [{"line": k, "games": len(v), "score": round(100 * sum(v) / len(v), 1)}
             for k, v in groups.items() if len(v) >= min_games]
    lines.sort(key=lambda x: -x["games"])
    return sorted(lines[:5], key=lambda x: x["score"])[:top]


def _phases(all_moves):
    out = {}
    for ph in PHASES:
        ms = [m for _, m in all_moves if m.phase == ph]
        n = len(ms)
        c = Counter(m.cls for m in ms)
        out[ph] = {"moves": n, "acpl": round(mean(_cpl(m) for m in ms), 1) if n else 0,
                   "inaccuracy": _rate(c["inaccuracy"], n), "mistake": _rate(c["mistake"], n),
                   "blunder": _rate(c["blunder"], n),
                   "accuracy": round(mean(m.accuracy for m in ms), 1) if n else 0}
    by_tc = {}
    for tc in TIME_CLASSES:
        sub = {}
        for ph in PHASES:
            ms = [m for g, m in all_moves if m.phase == ph and g["time_class"] == tc]
            if ms:
                sub[ph] = _rate(sum(m.cls in ("mistake", "blunder") for m in ms), len(ms))
        if sub:
            by_tc[tc] = sub
    out["errors_by_time_class"] = by_tc
    return out


def _time(rows, all_moves):
    timed = [(g, m) for g, m in all_moves if g["time_class"] in ("bullet", "blitz", "rapid")
             and m.clock is not None and g["base_s"]]
    buckets = {}
    for _, name in CLOCK_BUCKETS:
        ms = [m for g, m in timed if clock_bucket(m, g["base_s"]) == name]
        buckets[name] = {"moves": len(ms),
                         "blunder": _rate(sum(m.cls == "blunder" for m in ms), len(ms)),
                         "mistake_or_blunder": _rate(sum(m.cls in ("mistake", "blunder")
                                                         for m in ms), len(ms))}
    spent_by_phase = {}
    for tc in ("bullet", "blitz", "rapid"):
        sub = {}
        for ph in PHASES:
            sp = [m.spent for g, m in timed if g["time_class"] == tc and m.phase == ph
                  and m.spent is not None]
            if sp:
                base = median(g["base_s"] for g, _ in timed if g["time_class"] == tc)
                sub[ph] = {"median_s": round(median(sp), 1), "mean_s": round(mean(sp), 1),
                           "share_of_base": round(100 * mean(sp) / base, 2)}
        if sub:
            spent_by_phase[tc] = sub
    # Fast errors: mistakes played in < 3 s while the clock still had > 30 %.
    errs = [(g, m) for g, m in timed if m.cls in ("mistake", "blunder")]
    fast = [1 for g, m in errs if m.spent is not None and m.spent < 3
            and m.clock / g["base_s"] > 0.3]
    trouble_games = [r for r in rows if r["game"]["time_class"] in ("bullet", "blitz", "rapid")
                     and r["game"]["base_s"]
                     and any(m.clock is not None and m.clock / r["game"]["base_s"] < 0.1
                             for m in r["moves"])]
    timed_rows = [r for r in rows if r["game"]["time_class"] in ("bullet", "blitz", "rapid")]
    lost_on_time = [r for r in rows if r["game"]["result"] == "loss"
                    and "time" in r["game"]["termination"].lower()]
    won_on_time = [r for r in rows if r["game"]["result"] == "win"
                   and "time" in r["game"]["termination"].lower()]
    return {
        "clock_buckets": buckets,
        "spent_by_phase": spent_by_phase,
        "fast_error_share": round(100 * len(fast) / len(errs), 1) if errs else 0,
        "time_trouble_games": round(100 * len(trouble_games) / len(timed_rows), 1)
        if timed_rows else 0,
        "time_trouble_score": _summary(trouble_games)["score"] if trouble_games else 0,
        "lost_on_time": len(lost_on_time),
        "lost_on_time_while_better": sum(1 for r in lost_on_time
                                         if r["moves"][-1].wp_after >= 50),
        "won_on_time": len(won_on_time),
    }


def _conversion(rows):
    winning = [r for r in rows if r["max_wp"] >= 85]
    losing = [r for r in rows if r["min_wp"] <= 15]
    c_w = Counter(r["game"]["result"] for r in winning)
    c_l = Counter(r["game"]["result"] for r in losing)
    return {
        "winning_games": len(winning), "converted": c_w["win"],
        "drawn_from_winning": c_w["draw"], "lost_from_winning": c_w["loss"],
        "points_thrown": round(sum(1 - r["score"] for r in winning), 1),
        "losing_games": len(losing), "saved_draw": c_l["draw"], "comeback_win": c_l["win"],
    }


def _motifs(all_moves):
    total = Counter()
    by_phase = defaultdict(Counter)
    for _, m in all_moves:
        if m.cls in ("mistake", "blunder"):
            for t in m.motifs:
                total[t] += 1
                by_phase[m.phase][t] += 1
    return {"total": total.most_common(), "by_phase": {k: v.most_common(5)
                                                       for k, v in by_phase.items()}}


def _losses(rows):
    lost = [r for r in rows if r["game"]["result"] == "loss"]
    how = Counter()
    for r in lost:
        t = r["game"]["termination"].lower()
        how["tijd" if "time" in t else "mat" if "checkmate" in t else
            "opgave" if "resign" in t else "verlaten" if "abandon" in t else "anders"] += 1
    # Which phase held the decisive mistake (largest win% drop) in each loss?
    decisive = Counter()
    for r in lost:
        worst = max(r["moves"], key=lambda m: m.drop)
        if worst.drop >= 20:
            decisive[worst.phase] += 1
        else:
            decisive["geleidelijk (geen grote fout)"] += 1
    return {"count": len(lost), "how": dict(how.most_common()), "decisive_phase": dict(decisive)}


def _rating(rows):
    """Last known rating per month per time class (Chess.com only, most games)."""
    series = defaultdict(dict)
    for r in sorted(rows, key=lambda r: r["game"]["date"]):
        g = r["game"]
        if g["platform"] == "chesscom" and g["my_rating"] and g["time_class"] != "daily":
            series[g["time_class"]][g["date"][:7]] = g["my_rating"]
    return {k: sorted(v.items()) for k, v in series.items()}


LESSON_WEIGHT = {"rapid": 1.3, "classical": 1.4, "daily": 1.2, "blitz": 1.0, "bullet": 0.5}


def _lessons(rows, n: int = 15):
    """Rank games by how much there is to learn: big, decisive own mistakes in
    games that were close or won, preferably at slower time controls."""
    scored = []
    for r in rows:
        g = r["game"]
        worst = max(r["moves"], key=lambda m: m.drop)
        if worst.drop < 25:
            continue
        lost_pts = 1 - r["score"]
        thrown = max(0.0, (r["max_wp"] - 50) / 50) * lost_pts
        score = (worst.drop / 100 + thrown + 0.5 * lost_pts) * LESSON_WEIGHT.get(g["time_class"], 1)
        if worst.clock is not None and g["base_s"] and worst.clock / g["base_s"] < 0.05:
            score *= 0.6  # pure time scrambles teach less about chess
        scored.append((score, r, worst))
    scored.sort(key=lambda t: -t[0])
    out = []
    for score, r, worst in scored[:n]:
        g = r["game"]
        out.append({
            "url": g["url"], "date": g["date"], "time_class": g["time_class"],
            "color": g["color"], "opponent": g["opponent"], "opp_rating": g["opp_rating"],
            "result": g["result"], "opening": g["opening"],
            "move_no": worst.ply // 2 + 1, "san": worst.san, "best": worst.best_san,
            "phase": worst.phase, "drop": round(worst.drop),
            "eval_before": worst.cp_before, "eval_after": worst.cp_after,
            "motifs": worst.motifs, "max_wp": round(r["max_wp"]), "score": round(score, 2),
        })
    return out
