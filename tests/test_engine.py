import unittest

from engine.board import BoardState, STARTING_FEN


def perft(board: BoardState, depth: int) -> int:
    if depth == 0:
        return 1
    moves = board.generate_legal_moves()
    if depth == 1:
        return len(moves)
    total = 0
    for mv in moves:
        board.make_move(mv)
        total += perft(board, depth - 1)
        board.undo_move()
    return total


class TestChessEngine(unittest.TestCase):
    def test_starting_perft_depths_1_to_3(self) -> None:
        board = BoardState.from_fen(STARTING_FEN)
        self.assertEqual(perft(board, 1), 20)
        self.assertEqual(perft(board, 2), 400)
        self.assertEqual(perft(board, 3), 8902)
        self.assertEqual(board.to_fen(), STARTING_FEN)

    def test_kiwipete_perft_depths_1_to_2(self) -> None:
        kiwipete = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"
        board = BoardState.from_fen(kiwipete)
        self.assertEqual(perft(board, 1), 48)
        self.assertEqual(perft(board, 2), 2039)
        self.assertEqual(board.to_fen(), kiwipete)

    def test_fools_mate_checkmate(self) -> None:
        board = BoardState.from_fen(STARTING_FEN)
        for uci in ("f2f3", "e7e5", "g2g4", "d8h4"):
            mv = board.parse_uci(uci)
            san = board.move_to_san(mv)
            board.make_move(mv)
        self.assertEqual(san, "Qh4#")
        self.assertEqual(board.game_status(), ("black_win", "checkmate"))

    def test_stalemate(self) -> None:
        board = BoardState.from_fen("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
        self.assertEqual(board.game_status(), ("draw", "stalemate"))

    def test_en_passant_and_promotion(self) -> None:
        ep_board = BoardState.from_fen("rnbqkbnr/ppp1pppp/8/3pP3/8/8/PPPP1PPP/RNBQKBNR w KQkq d6 0 2")
        ep_move = ep_board.parse_uci("e5d6")
        self.assertTrue(ep_move.is_en_passant)
        cap = ep_board.make_move(ep_move)
        self.assertEqual(cap, "p")
        self.assertIsNone(ep_board.squares[27])  # d5 pawn removed

        promo_board = BoardState.from_fen("7k/4P3/8/8/8/8/8/4K3 w - - 0 1")
        promo_move = promo_board.parse_uci("e7e8q")
        promo_board.make_move(promo_move)
        self.assertEqual(promo_board.squares[4], "Q")

    def test_threefold_repetition(self) -> None:
        board = BoardState.from_fen(STARTING_FEN)
        seq = ["g1f3", "g8f6", "f3g1", "f6g8", "g1f3", "g8f6", "f3g1", "f6g8"]
        for uci in seq:
            board.make_move(board.parse_uci(uci))
        self.assertEqual(board.game_status(), ("draw", "threefold"))


if __name__ == "__main__":
    unittest.main()
