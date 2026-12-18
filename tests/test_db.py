import tempfile
import unittest
from pathlib import Path

from db.repository import DatabaseManager
from engine.board import STARTING_FEN


class TestDatabaseManager(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test_chess.db"
        self.db = DatabaseManager(self.db_path)
        self.db.initialize()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_seeded_five_ai_bots_and_players(self) -> None:
        players = self.db.list_players(include_bots=True)
        bots = [p for p in players if p["is_bot"]]
        self.assertEqual(len(bots), 5)
        self.assertEqual(sorted(b["elo_rating"] for b in bots), [500, 700, 850, 1050, 1200])

    def test_game_move_undo_and_elo_update(self) -> None:
        alice = self.db.get_or_create_player("Alice")
        bob = self.db.get_or_create_player("Bob")
        gid = self.db.create_game(
            white_player_id=alice["id"],
            black_player_id=bob["id"],
            mode="pvp",
            initial_fen=STARTING_FEN,
            tabletop_rotated=True,
        )
        self.db.record_move(
            game_id=gid,
            ply=1,
            move_uci="e2e4",
            san="e4",
            piece="P",
            captured_piece=None,
            is_check=False,
            is_checkmate=False,
            fen_after="rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1",
        )
        undone = self.db.undo_last_move(gid)
        self.assertIsNotNone(undone)
        loaded = self.db.load_game(gid)
        self.assertEqual(loaded["current_fen"], STARTING_FEN)
        self.assertEqual(len(loaded["moves"]), 0)

        self.db.finish_game(gid, "white_win", "resignation")
        alice_after = self.db.get_player(alice["id"])
        bob_after = self.db.get_player(bob["id"])
        self.assertGreater(alice_after["elo_rating"], 1200)
        self.assertLess(bob_after["elo_rating"], 1200)
        self.assertEqual(alice_after["wins"], 1)
        self.assertEqual(bob_after["losses"], 1)

        with self.db._connect() as conn:
            lb_count = conn.execute("SELECT COUNT(*) FROM v_leaderboard").fetchone()[0]
            rg_row = conn.execute("SELECT status, white_name FROM v_recent_games WHERE id = ?", (gid,)).fetchone()
            self.assertGreaterEqual(lb_count, 7)
            self.assertEqual(rg_row["status"], "white_win")
            self.assertEqual(rg_row["white_name"], "Alice")


if __name__ == "__main__":
    unittest.main()
