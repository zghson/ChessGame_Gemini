import random
import unittest

from engine.ai import AI_LEVELS, choose_best_move
from engine.board import BoardState, STARTING_FEN


class TestChessAI(unittest.TestCase):
    def test_all_five_elo_levels_return_legal_moves(self) -> None:
        self.assertEqual([AI_LEVELS[i]["elo"] for i in range(1, 6)], [500, 700, 850, 1050, 1200])
        board = BoardState.from_fen(STARTING_FEN)
        legal_ucis = {m.uci for m in board.generate_legal_moves()}
        for level in range(1, 6):
            mv = choose_best_move(board, level=level, rng=random.Random(42))
            self.assertIn(mv.uci, legal_ucis)

    def test_level_5_finds_mate_in_one(self) -> None:
        # White Queen on f3, Bishop on c4 -> Qxf7# is Mate in 1
        fen = "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5Q2/PPPP1PPP/RNB1K1NR w KQkq - 2 4"
        board = BoardState.from_fen(fen)
        mv = choose_best_move(board, level=5, rng=random.Random(1))
        self.assertEqual(mv.uci, "f3f7")


if __name__ == "__main__":
    unittest.main()
