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

    def test_castling_kingside_and_queenside_white_and_black(self) -> None:
        base_fen = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1"

        # White kingside O-O then Black queenside O-O-O
        board = BoardState.from_fen(base_fen)
        w_oo = board.parse_uci("e1g1")
        self.assertTrue(w_oo.is_castling)
        self.assertEqual(board.move_to_san(w_oo), "O-O")
        board.make_move(w_oo)
        self.assertEqual(board.squares[62], "K")
        self.assertEqual(board.squares[61], "R")
        self.assertIsNone(board.squares[60])
        self.assertIsNone(board.squares[63])
        self.assertEqual(board.castling_rights, "kq")

        b_ooo = board.parse_uci("e8c8")
        self.assertTrue(b_ooo.is_castling)
        self.assertEqual(board.move_to_san(b_ooo), "O-O-O")
        board.make_move(b_ooo)
        self.assertEqual(board.squares[2], "k")
        self.assertEqual(board.squares[3], "r")
        self.assertEqual(board.castling_rights, "")

        board.undo_move()
        board.undo_move()
        self.assertEqual(board.to_fen(), base_fen)

        # White queenside O-O-O then Black kingside O-O
        board2 = BoardState.from_fen(base_fen)
        w_ooo = board2.parse_uci("e1c1")
        self.assertEqual(board2.move_to_san(w_ooo), "O-O-O")
        board2.make_move(w_ooo)
        self.assertEqual(board2.squares[58], "K")
        self.assertEqual(board2.squares[59], "R")

        b_oo = board2.parse_uci("e8g8")
        self.assertEqual(board2.move_to_san(b_oo), "O-O")
        board2.make_move(b_oo)
        self.assertEqual(board2.squares[6], "k")
        self.assertEqual(board2.squares[5], "r")

    def test_castling_rules_checks_and_rights(self) -> None:
        # Occupied b1 blocks queenside only
        b_occ = BoardState.from_fen("r3k2r/8/8/8/8/8/8/RN2K2R w KQkq - 0 1")
        ucis = {m.uci for m in b_occ.generate_legal_moves()}
        self.assertIn("e1g1", ucis)
        self.assertNotIn("e1c1", ucis)

        # King in check blocks both sides
        b_check = BoardState.from_fen("4r2k/8/8/8/8/8/8/R3K2R w KQ - 0 1")
        ucis = {m.uci for m in b_check.generate_legal_moves()}
        self.assertNotIn("e1g1", ucis)
        self.assertNotIn("e1c1", ucis)

        # Passing through attacked f1 blocks O-O, leaves O-O-O legal
        b_thru = BoardState.from_fen("5r1k/8/8/8/8/8/8/R3K2R w KQ - 0 1")
        ucis = {m.uci for m in b_thru.generate_legal_moves()}
        self.assertNotIn("e1g1", ucis)
        self.assertIn("e1c1", ucis)

        # Landing on attacked g1 blocks O-O, leaves O-O-O legal
        b_land = BoardState.from_fen("6rk/8/8/8/8/8/8/R3K2R w KQ - 0 1")
        ucis = {m.uci for m in b_land.generate_legal_moves()}
        self.assertNotIn("e1g1", ucis)
        self.assertIn("e1c1", ucis)

        # Attacked b1 (rook path, not king path) STILL allows queenside castling
        b_b1 = BoardState.from_fen("1r5k/8/8/8/8/8/8/R3K2R w KQ - 0 1")
        ucis = {m.uci for m in b_b1.generate_legal_moves()}
        self.assertIn("e1c1", ucis)

        # Moving h1 rook and returning loses K right while keeping Q right
        b_moved = BoardState.from_fen("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
        for uci in ("h1h2", "a8a7", "h2h1", "a7a8"):
            b_moved.make_move(b_moved.parse_uci(uci))
        self.assertEqual(b_moved.castling_rights, "Qk")
        ucis = {m.uci for m in b_moved.generate_legal_moves()}
        self.assertNotIn("e1g1", ucis)
        self.assertIn("e1c1", ucis)

        # Capturing corner rook strips its castling right
        b_cap = BoardState.from_fen("4k3/8/8/4b3/8/8/8/R3K2R b KQ - 0 1")
        b_cap.make_move(b_cap.parse_uci("e5a1"))
        self.assertEqual(b_cap.castling_rights, "K")


if __name__ == "__main__":
    unittest.main()
