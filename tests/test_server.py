import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

from server import create_server


class TestChessServer(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "server_test.db"
        self.server = create_server("127.0.0.1", 0, self.db_path)
        self.port = self.server.server_address[1]
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def _req(self, path: str, method: str = "GET", body: dict | None = None) -> dict:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Content-Type": "application/json"} if body is not None else {}
        req = urllib.request.Request(f"{self.base_url}{path}", data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=5) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def test_pvp_tabletop_and_ai_modes(self) -> None:
        boot = self._req("/api/bootstrap")
        self.assertEqual(len(boot["ai_levels"]), 5)

        pvp = self._req("/api/games", "POST", {
            "mode": "pvp",
            "white_name": "Alice",
            "black_name": "Bob",
            "tabletop_rotated": True,
        })
        self.assertTrue(pvp["game"]["tabletop_rotated"])
        moved = self._req(f"/api/games/{pvp['game']['id']}/move", "POST", {"uci": "e2e4"})
        self.assertEqual(len(moved["moves"]), 1)
        self.assertEqual(moved["moves"][0]["san"], "e4")

        ai_game = self._req("/api/games", "POST", {
            "mode": "ai",
            "human_name": "Alice",
            "ai_level": 3,
            "human_color": "w",
        })
        ai_after = self._req(f"/api/games/{ai_game['game']['id']}/move", "POST", {"uci": "d2d4"})
        self.assertEqual(len(ai_after["moves"]), 2)  # Human move + Bot reply

    def test_lan_host_join_sse_and_move(self) -> None:
        hosted = self._req("/api/lan/host", "POST", {"username": "HostUser", "color": "w"})
        code = hosted["room"]["code"]
        self.assertEqual(hosted["your_color"], "w")

        # Open SSE stream before guest joins
        sse_resp = urllib.request.urlopen(f"{self.base_url}/api/lan/stream?code={code}", timeout=5)
        try:
            def read_sse_event() -> tuple[str, dict]:
                ev_name = ""
                ev_data = ""
                while True:
                    line = sse_resp.readline().decode("utf-8").rstrip("\r\n")
                    if line == "":
                        if ev_data:
                            return ev_name, json.loads(ev_data)
                        continue
                    if line.startswith("event: "):
                        ev_name = line[len("event: "):]
                    elif line.startswith("data: "):
                        ev_data = line[len("data: "):]

            ev1, _ = read_sse_event()
            self.assertEqual(ev1, "room_state")

            joined = self._req("/api/lan/join", "POST", {"code": code, "username": "GuestUser"})
            self.assertEqual(joined["your_color"], "b")

            ev2, data2 = read_sse_event()
            self.assertEqual(ev2, "game_start")
            self.assertEqual(data2["state"]["game"]["mode"], "lan")

            self._req("/api/lan/move", "POST", {"code": code, "uci": "e2e4", "side": "w"})
            ev3, data3 = read_sse_event()
            self.assertEqual(ev3, "game_update")
            self.assertEqual(data3["state"]["moves"][0]["san"], "e4")

            self._req("/api/lan/action", "POST", {"code": code, "action": "resign", "side": "b"})
            ev4, data4 = read_sse_event()
            self.assertEqual(ev4, "game_update")
            self.assertEqual(data4["state"]["game"]["status"], "white_win")
        finally:
            sse_resp.close()


if __name__ == "__main__":
    unittest.main()
