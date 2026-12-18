from __future__ import annotations

import random

from engine.board import BoardState, Move, PIECE_VALUES, piece_color

MATE_SCORE = 100_000

AI_LEVELS: dict[int, dict] = {
    1: {
        "level": 1,
        "elo": 500,
        "name": "Novice",
        "bot_username": "Bot-500 (Novice)",
        "depth": 1,
        "quiescence": False,
        "noise": 160,
        "blunder_prob": 0.35,
    },
    2: {
        "level": 2,
        "elo": 700,
        "name": "Apprentice",
        "bot_username": "Bot-700 (Apprentice)",
        "depth": 1,
        "quiescence": False,
        "noise": 75,
        "blunder_prob": 0.15,
    },
    3: {
        "level": 3,
        "elo": 850,
        "name": "Challenger",
        "bot_username": "Bot-850 (Challenger)",
        "depth": 2,
        "quiescence": False,
        "noise": 40,
        "blunder_prob": 0.05,
    },
    4: {
        "level": 4,
        "elo": 1050,
        "name": "Tactician",
        "bot_username": "Bot-1050 (Tactician)",
        "depth": 2,
        "quiescence": True,
        "noise": 15,
        "blunder_prob": 0.00,
    },
    5: {
        "level": 5,
        "elo": 1200,
        "name": "Club Bot",
        "bot_username": "Bot-1200 (Club Bot)",
        "depth": 3,
        "quiescence": True,
        "noise": 0,
        "blunder_prob": 0.00,
    },
}

# Piece-square tables from White's perspective (row 0 = rank 8, row 7 = rank 1)
PAWN_PST = (
     0,  0,  0,  0,  0,  0,  0,  0,
    50, 50, 50, 50, 50, 50, 50, 50,
    10, 10, 20, 30, 30, 20, 10, 10,
     5,  5, 10, 25, 25, 10,  5,  5,
     0,  0,  0, 20, 20,  0,  0,  0,
     5, -5,-10,  0,  0,-10, -5,  5,
     5, 10, 10,-20,-20, 10, 10,  5,
     0,  0,  0,  0,  0,  0,  0,  0,
)

KNIGHT_PST = (
    -50,-40,-30,-30,-30,-30,-40,-50,
    -40,-20,  0,  0,  0,  0,-20,-40,
    -30,  0, 10, 15, 15, 10,  0,-30,
    -30,  5, 15, 20, 20, 15,  5,-30,
    -30,  0, 15, 20, 20, 15,  0,-30,
    -30,  5, 10, 15, 15, 10,  5,-30,
    -40,-20,  0,  5,  5,  0,-20,-40,
    -50,-40,-30,-30,-30,-30,-40,-50,
)

BISHOP_PST = (
    -20,-10,-10,-10,-10,-10,-10,-20,
    -10,  0,  0,  0,  0,  0,  0,-10,
    -10,  0,  5, 10, 10,  5,  0,-10,
    -10,  5,  5, 10, 10,  5,  5,-10,
    -10,  0, 10, 10, 10, 10,  0,-10,
    -10, 10, 10, 10, 10, 10, 10,-10,
    -10,  5,  0,  0,  0,  0,  5,-10,
    -20,-10,-10,-10,-10,-10,-10,-20,
)

ROOK_PST = (
     0,  0,  0,  0,  0,  0,  0,  0,
     5, 10, 10, 10, 10, 10, 10,  5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
    -5,  0,  0,  0,  0,  0,  0, -5,
     0,  0,  0,  5,  5,  0,  0,  0,
)

QUEEN_PST = (
    -20,-10,-10, -5, -5,-10,-10,-20,
    -10,  0,  0,  0,  0,  0,  0,-10,
    -10,  0,  5,  5,  5,  5,  0,-10,
     -5,  0,  5,  5,  5,  5,  0, -5,
      0,  0,  5,  5,  5,  5,  0, -5,
    -10,  5,  5,  5,  5,  5,  0,-10,
    -10,  0,  5,  0,  0,  0,  0,-10,
    -20,-10,-10, -5, -5,-10,-10,-20,
)

KING_MID_PST = (
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -30,-40,-40,-50,-50,-40,-40,-30,
    -20,-30,-30,-40,-40,-30,-30,-20,
    -10,-20,-20,-20,-20,-20,-20,-10,
     20, 20,  0,  0,  0,  0, 20, 20,
     20, 30, 10,  0,  0, 10, 30, 20,
)

KING_END_PST = (
    -50,-40,-30,-20,-20,-30,-40,-50,
    -30,-20,-10,  0,  0,-10,-20,-30,
    -30,-10, 20, 30, 30, 20,-10,-30,
    -30,-10, 30, 40, 40, 30,-10,-30,
    -30,-10, 30, 40, 40, 30,-10,-30,
    -30,-10, 20, 30, 30, 20,-10,-30,
    -30,-30,  0,  0,  0,  0,-30,-30,
    -50,-30,-30,-30,-30,-30,-30,-50,
)

PST_MAP = {
    "p": PAWN_PST,
    "n": KNIGHT_PST,
    "b": BISHOP_PST,
    "r": ROOK_PST,
    "q": QUEEN_PST,
}


def evaluate_board(board: BoardState) -> int:
    """Static evaluation from the perspective of board.turn (centipawns)."""
    white_non_king_material = 0
    black_non_king_material = 0
    queens_present = False
    for piece in board.squares:
        if piece is None:
            continue
        kind = piece.lower()
        if kind == "q":
            queens_present = True
        if kind != "k":
            val = PIECE_VALUES[kind]
            if piece.isupper():
                white_non_king_material += val
            else:
                black_non_king_material += val

    is_endgame = (not queens_present) or (white_non_king_material <= 1300 and black_non_king_material <= 1300)
    king_pst = KING_END_PST if is_endgame else KING_MID_PST

    score = 0
    for sq, piece in enumerate(board.squares):
        if piece is None:
            continue
        kind = piece.lower()
        is_white = piece.isupper()
        pst_sq = sq if is_white else (7 - sq // 8) * 8 + (sq % 8)
        table = king_pst if kind == "k" else PST_MAP[kind]
        val = PIECE_VALUES[kind] + table[pst_sq]
        score += val if is_white else -val

    return score if board.turn == "w" else -score


def _move_order_score(board: BoardState, move: Move) -> int:
    score = 0
    if move.promotion:
        score += 900 + PIECE_VALUES.get(move.promotion.lower(), 0)
    target = board.squares[move.to_sq]
    if target is not None:
        attacker = board.squares[move.from_sq]
        attacker_val = PIECE_VALUES.get(attacker.lower(), 0) if attacker else 0
        score += 10_000 + 10 * PIECE_VALUES[target.lower()] - attacker_val
    elif move.is_en_passant:
        score += 10_900
    if move.is_castling:
        score += 60
    return score


def _ordered_moves(board: BoardState, moves: list[Move]) -> list[Move]:
    return sorted(moves, key=lambda m: _move_order_score(board, m), reverse=True)


def _quiescence(board: BoardState, alpha: int, beta: int, q_depth: int) -> int:
    stand_pat = evaluate_board(board)
    if stand_pat >= beta:
        return beta
    if stand_pat > alpha:
        alpha = stand_pat
    if q_depth <= 0:
        return alpha

    captures = [
        m for m in board.generate_legal_moves()
        if board.squares[m.to_sq] is not None or m.is_en_passant or m.promotion
    ]
    for move in _ordered_moves(board, captures):
        board.make_move(move)
        score = -_quiescence(board, -beta, -alpha, q_depth - 1)
        board.undo_move()
        if score >= beta:
            return beta
        if score > alpha:
            alpha = score
    return alpha


def _negamax(
    board: BoardState,
    depth: int,
    alpha: int,
    beta: int,
    ply: int,
    use_quiescence: bool,
) -> int:
    status, _ = board.game_status()
    if status != "in_progress":
        if board.is_in_check():
            return -MATE_SCORE + ply
        return 0

    if depth <= 0:
        if use_quiescence:
            return _quiescence(board, alpha, beta, 4)
        return evaluate_board(board)

    best = -MATE_SCORE - 1
    for move in _ordered_moves(board, board.generate_legal_moves()):
        board.make_move(move)
        score = -_negamax(board, depth - 1, -beta, -alpha, ply + 1, use_quiescence)
        board.undo_move()
        if score > best:
            best = score
        if best > alpha:
            alpha = best
        if alpha >= beta:
            break
    return best


def choose_best_move(
    board: BoardState,
    level: int = 5,
    rng: random.Random | None = None,
) -> Move:
    """Choose a legal move calibrated to AI_LEVELS (1=500 Elo .. 5=1200 Elo)."""
    cfg = AI_LEVELS.get(level, AI_LEVELS[5])
    rand = rng or random.Random()
    legal = _ordered_moves(board, board.generate_legal_moves())
    if not legal:
        raise ValueError("No legal moves available for AI")
    if len(legal) == 1:
        return legal[0]

    depth = cfg["depth"]
    use_q = cfg["quiescence"]
    noise = cfg["noise"]
    blunder_prob = cfg["blunder_prob"]

    # Beginner blunder simulation for lower Elo levels (500 / 700 / 850)
    if blunder_prob > 0 and rand.random() < blunder_prob:
        pool = legal[: max(2, len(legal) // 2)]
        return rand.choice(pool)

    scored: list[tuple[int, Move]] = []
    for move in legal:
        board.make_move(move)
        score = -_negamax(board, depth - 1, -MATE_SCORE, MATE_SCORE, 1, use_q)
        board.undo_move()
        if noise > 0 and abs(score) < MATE_SCORE - 500:
            score += rand.randint(-noise, noise)
        scored.append((score, move))

    best_score = max(s for s, _ in scored)
    best_moves = [m for s, m in scored if s == best_score]
    return rand.choice(best_moves)
