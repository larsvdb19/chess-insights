"""Judge individual moves: win-probability loss, error class, phase and motif.

Conventions follow Lichess: an engine score is turned into a win probability
for the side to move, and a move is judged by how much win probability it
throws away compared to the engine's best move.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import chess

MATE_CP = 10_000
PIECE_VALUE = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5,
               chess.QUEEN: 9, chess.KING: 0}

# Win-probability drop thresholds (percentage points), as on Lichess.
INACCURACY, MISTAKE, BLUNDER = 10.0, 20.0, 30.0


def pos_cp(pos: dict) -> int:
    """Centipawn score from White's point of view, mates mapped to +-10000."""
    if pos.get("over") == "white":
        return MATE_CP
    if pos.get("over") == "black":
        return -MATE_CP
    if pos.get("over") == "draw":
        return 0
    if pos.get("mate") is not None:
        m = pos["mate"]
        return (MATE_CP - 10 * abs(m)) * (1 if m > 0 else -1)
    return int(pos.get("cp") or 0)


def win_pct(cp: int) -> float:
    """Lichess win% model: 50 + 50 * (2 / (1 + e^(-0.00368208 * cp)) - 1)."""
    cp = max(-1000, min(1000, cp))
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * cp)) - 1)


def move_accuracy(wp_before: float, wp_after: float) -> float:
    """Lichess per-move accuracy from the mover's win% before/after."""
    drop = max(0.0, wp_before - wp_after)
    return max(0.0, min(100.0, 103.1668 * math.exp(-0.04354 * drop) - 3.1669))


def classify(drop: float) -> str | None:
    if drop >= BLUNDER:
        return "blunder"
    if drop >= MISTAKE:
        return "mistake"
    if drop >= INACCURACY:
        return "inaccuracy"
    return None


def phase(board: chess.Board, ply: int) -> str:
    """Opening / middlegame / endgame, a simplified version of Lichess' Divider.

    * endgame: at most 6 minor+major pieces left on the board;
    * opening: first 30 plies unless the position is already simplified
      (<= 10 minor+major pieces) or a back rank has been cleared out;
    * everything else is middlegame.
    """
    majors_minors = sum(len(board.pieces(pt, c)) for pt in
                        (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN)
                        for c in (chess.WHITE, chess.BLACK))
    if majors_minors <= 6:
        return "endgame"
    back_rank_sparse = (
        sum(1 for sq in chess.SquareSet(chess.BB_RANK_1) if board.color_at(sq) == chess.WHITE) < 4
        or sum(1 for sq in chess.SquareSet(chess.BB_RANK_8) if board.color_at(sq) == chess.BLACK) < 4)
    if ply < 30 and majors_minors > 10 and not back_rank_sparse:
        return "opening"
    return "middlegame"


@dataclass
class MoveEval:
    ply: int
    san: str
    best_san: str | None
    phase: str
    cp_before: int          # mover's POV
    cp_after: int           # mover's POV
    wp_before: float
    wp_after: float
    drop: float
    accuracy: float
    cls: str | None
    motifs: list[str]
    clock: float | None     # seconds left after the move
    spent: float | None     # seconds used on the move


def _attacked_valuable(board: chess.Board, sq: chess.Square) -> list[int]:
    """Values of enemy pieces attacked from ``sq`` that the attacker gains on."""
    piece = board.piece_at(sq)
    if piece is None:
        return []
    out = []
    for target in board.attacks(sq):
        t = board.piece_at(target)
        if t is None or t.color == piece.color:
            continue
        if t.piece_type == chess.KING:
            out.append(100)
        elif PIECE_VALUE[t.piece_type] > PIECE_VALUE[piece.piece_type] or \
                not board.is_attacked_by(t.color, target):
            out.append(PIECE_VALUE[t.piece_type])
    return out


def detect_motifs(board_before: chess.Board, played: chess.Move, best: chess.Move | None,
                  reply: chess.Move | None, pos_before: dict, pos_after: dict,
                  mover: chess.Color) -> list[str]:
    """Heuristic labels for *why* a mistake was a mistake.

    ``best`` is the engine's best move in the position before; ``reply`` is the
    engine's best answer for the opponent after the move that was played.
    """
    motifs: list[str] = []
    sign = 1 if mover == chess.WHITE else -1
    mate_before = pos_before.get("mate")
    mate_after = pos_after.get("mate")

    if mate_before is not None and mate_before * sign > 0 and not (
            mate_after is not None and mate_after * sign > 0):
        motifs.append("gemiste mat")
    if mate_after is not None and mate_after * sign < 0 and not (
            mate_before is not None and mate_before * sign < 0):
        motifs.append("mat toegestaan")
        after = board_before.copy()
        after.push(played)
        if reply is not None and after.piece_at(reply.from_square) and \
                after.piece_at(reply.from_square).piece_type in (chess.ROOK, chess.QUEEN) and \
                chess.square_rank(reply.to_square) in (0, 7):
            motifs.append("onderste rij")

    # What the opponent wins after our move.
    if reply is not None:
        after = board_before.copy()
        after.push(played)
        if after.is_capture(reply) and not after.is_en_passant(reply):
            victim = after.piece_at(reply.to_square)
            attacker = after.piece_at(reply.from_square)
            if victim and attacker and PIECE_VALUE[victim.piece_type] >= 3 and (
                    not after.is_attacked_by(mover, reply.to_square)
                    or PIECE_VALUE[victim.piece_type] > PIECE_VALUE[attacker.piece_type]):
                motifs.append("stuk laten hangen")
        else:
            threat = after.copy()
            if reply in threat.legal_moves:
                threat.push(reply)
                hits = _attacked_valuable(threat, reply.to_square)
                if len(hits) >= 2:
                    motifs.append("vork/dubbele aanval toegelaten")
        if after.piece_at(reply.from_square) and reply.promotion:
            motifs.append("promotie toegelaten")

    # What we missed with the best move.
    if best is not None and best != played:
        if board_before.is_capture(best):
            victim = board_before.piece_at(best.to_square)
            if victim and PIECE_VALUE[victim.piece_type] >= 3:
                motifs.append("gemiste materiaalwinst")
        b = board_before.copy()
        b.push(best)
        if len(_attacked_valuable(b, best.to_square)) >= 2:
            motifs.append("gemiste vork/dubbele aanval")
        if any(b.is_pinned(not mover, sq) and not board_before.is_pinned(not mover, sq)
               for sq in chess.SQUARES if b.color_at(sq) == (not mover)
               and b.piece_type_at(sq) not in (chess.PAWN, chess.KING, None)):
            motifs.append("gemiste penning")
        if best.promotion:
            motifs.append("gemiste promotie")

    # Deeper (multi-move) tactics, read from the engine's principal variations.
    if not motifs:
        after = board_before.copy()
        after.push(played)
        lost, checks = pv_material_swing(after, pos_after.get("pv") or [], mover)
        if lost <= -2:
            motifs.append("combinatie toegestaan")
        elif checks >= 2:
            motifs.append("koningsaanval toegestaan")
        gained, _ = pv_material_swing(board_before, pos_before.get("pv") or [], mover)
        if gained >= 2 and not motifs:
            motifs.append("gemiste combinatie")
    if not motifs:
        if phase(board_before, 0) == "endgame":
            motifs.append("eindspeltechniek")
        else:
            motifs.append("positioneel/plan")
    return motifs


def material(board: chess.Board, color: chess.Color) -> int:
    """Material balance in pawns from ``color``'s point of view."""
    total = 0
    for pt, v in PIECE_VALUE.items():
        total += v * (len(board.pieces(pt, color)) - len(board.pieces(pt, not color)))
    return total


def pv_material_swing(board: chess.Board, pv: list[str], me: chess.Color) -> tuple[int, int]:
    """Play out a PV; return (material change for ``me``, checks given against ``me``)."""
    pv = pv[: len(pv) // 2 * 2]  # stop after a full move pair: no half-finished exchanges
    b = board.copy()
    start = material(b, me)
    checks = 0
    for uci in pv:
        mv = chess.Move.from_uci(uci)
        if mv not in b.legal_moves:
            break
        b.push(mv)
        if b.is_check() and b.turn == me:
            checks += 1
    return material(b, me) - start, checks


def evaluate_game(game: dict, analysis: dict) -> list[MoveEval]:
    """Judge every move of the analysed player in one game."""
    positions = analysis["positions"]
    board = chess.Board()
    me = chess.WHITE if game["color"] == "white" else chess.BLACK
    out: list[MoveEval] = []
    clocks = game.get("clocks") or []
    inc = game.get("inc_s", 0)
    for ply, uci in enumerate(game["moves"]):
        move = chess.Move.from_uci(uci)
        if board.turn == me and ply + 1 < len(positions):
            sign = 1 if me == chess.WHITE else -1
            pb, pa = positions[ply], positions[ply + 1]
            cb, ca = pos_cp(pb) * sign, pos_cp(pa) * sign
            wb, wa = win_pct(cb), win_pct(ca)
            drop = max(0.0, wb - wa)
            cls = classify(drop)
            best = chess.Move.from_uci(pb["best"]) if pb.get("best") else None
            reply = chess.Move.from_uci(pa["best"]) if pa.get("best") else None
            motifs = detect_motifs(board, move, best, reply, pb, pa, me) \
                if cls in ("mistake", "blunder") else []
            clock = clocks[ply] if ply < len(clocks) else None
            prev = clocks[ply - 2] if ply >= 2 and ply - 2 < len(clocks) else (
                game.get("base_s") or None)
            spent = None
            if clock is not None and prev is not None and game["time_class"] != "daily":
                spent = max(0.0, prev - clock + inc)
            out.append(MoveEval(
                ply=ply, san=board.san(move),
                best_san=board.san(best) if best and best in board.legal_moves else None,
                phase=phase(board, ply), cp_before=cb, cp_after=ca, wp_before=wb,
                wp_after=wa, drop=drop, accuracy=move_accuracy(wb, wa), cls=cls,
                motifs=motifs, clock=clock, spent=spent))
        board.push(move)
    return out
