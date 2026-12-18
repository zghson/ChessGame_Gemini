import tempfile
import unittest
from pathlib import Path

from server import ChessService


class TestChessService(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "service_test.db"
        self.svc = ChessService(self.db_path, port=8000)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_pvp_tabletop_and_undo(self) -> None:
        pvp = self.svc.create_pvp_game("Alice", "Bob", tabletop_rotated=True)
        self.assertTrue(pvp["game"]["tabletop_rotated"])
        gid = pvp["game"]["id"]

        after_move = self.svc.play_move(gid, "e2e4")
        self.assertEqual(len(after_move["moves"]), 1)
        self.assertEqual(after_move["moves"][0]["san"], "e4")

        after_undo = self.svc.undo_game(gid)
        self.assertEqual(len(after_undo["moves"]), 0)

    def test_ai_game_all_levels_and_bot_white(self) -> None:
        # Human plays Black -> Bot (Level 5, 1200 Elo) immediately plays White's opening move
        ai_game = self.svc.create_ai_game("Alice", ai_level=5, human_color="b")
        self.assertEqual(len(ai_game["moves"]), 1)
        self.assertEqual(ai_game["game"]["ai_elo"], 1200)

        gid = ai_game["game"]["id"]
        reply_uci = next(iter(ai_game["legal_moves"].values()))[0]["uci"]
        after_human = self.svc.play_move(gid, reply_uci)
        self.assertEqual(len(after_human["moves"]), 3)

    def test_lan_host_join_move_draw_and_resign_events(self) -> None:
        hosted = self.svc.host_lan_room("HostUser", color="w")
        code = hosted["room"]["code"]
        q = self.svc.rooms.subscribe(code)
        try:
            joined = self.svc.join_lan_room(code, "GuestUser")
            self.assertEqual(joined["your_color"], "b")
            ev1, payload1 = q.get(timeout=1)
            self.assertEqual(ev1, "game_start")
            self.assertEqual(payload1["state"]["game"]["mode"], "lan")

            self.svc.lan_move(code, "e2e4", "w")
            ev2, payload2 = q.get(timeout=1)
            self.assertEqual(ev2, "game_update")
            self.assertEqual(payload2["state"]["moves"][0]["san"], "e4")

            self.svc.lan_action(code, "resign", "b")
            ev3, payload3 = q.get(timeout=1)
            self.assertEqual(ev3, "game_update")
            self.assertEqual(payload3["state"]["game"]["status"], "white_win")
        finally:
            self.svc.rooms.unsubscribe(code, q)


if __name__ == "__main__":
    unittest.main()
