from __future__ import annotations

import json
import mimetypes
import queue
import random
import re
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from db.repository import DatabaseManager
from engine.ai import AI_LEVELS, choose_best_move
from engine.board import BoardState, STARTING_FEN, sq_to_algebraic
from net.rooms import RoomManager, get_local_ip

STATIC_DIR = Path(__file__).with_name("static")


class ChessService:
    """Coordinates chess engine, 5-level AI, SQLite persistence, and LAN rooms."""

    def __init__(self, db_path: str | Path, port: int = 8000) -> None:
        self.db = DatabaseManager(db_path)
        self.db.initialize()
        self.rooms = RoomManager()
        self.port = port
        self._game_locks: dict[int, threading.Lock] = {}
        self._locks_guard = threading.Lock()
        self.stop_event = threading.Event()

    def _lock_for_game(self, game_id: int) -> threading.Lock:
        with self._locks_guard:
            if game_id not in self._game_locks:
                self._game_locks[game_id] = threading.Lock()
            return self._game_locks[game_id]

    def _reconstruct_board(self, game_data: dict) -> BoardState:
        board = BoardState.from_fen(game_data["initial_fen"])
        for mv in game_data["moves"]:
            move_obj = board.parse_uci(mv["move_uci"])
            board.make_move(move_obj)
        return board

    def build_game_payload(self, game_id: int) -> dict | None:
        game_data = self.db.load_game(game_id)
        if not game_data:
            return None

        board = self._reconstruct_board(game_data)
        legal_map: dict[str, list[dict]] = {}
        if game_data["status"] == "in_progress":
            for mv in board.generate_legal_moves():
                from_alg = sq_to_algebraic(mv.from_sq)
                legal_map.setdefault(from_alg, []).append({
                    "uci": mv.uci,
                    "to": sq_to_algebraic(mv.to_sq),
                    "promotion": mv.promotion,
                    "is_capture": bool(mv.is_en_passant or board.squares[mv.to_sq] is not None),
                    "is_castling": mv.is_castling,
                })

        in_check = board.is_in_check()
        check_square = sq_to_algebraic(board.find_king(board.turn)) if in_check else None
        last_move = None
        if game_data["moves"]:
            last_uci = game_data["moves"][-1]["move_uci"]
            last_move = {"from": last_uci[:2], "to": last_uci[2:4], "uci": last_uci}

        return {
            "game": {
                "id": game_data["id"],
                "mode": game_data["mode"],
                "ai_level": game_data["ai_level"],
                "ai_elo": game_data["ai_elo"],
                "room_code": game_data["room_code"],
                "tabletop_rotated": bool(game_data["tabletop_rotated"]),
                "status": game_data["status"],
                "result_reason": game_data["result_reason"],
                "white_name": game_data["white_name"],
                "white_elo": game_data["white_elo"],
                "white_is_bot": bool(game_data["white_is_bot"]),
                "black_name": game_data["black_name"],
                "black_elo": game_data["black_elo"],
                "black_is_bot": bool(game_data["black_is_bot"]),
                "initial_fen": game_data["initial_fen"],
                "current_fen": game_data["current_fen"],
                "started_at": game_data["started_at"],
                "ended_at": game_data["ended_at"],
            },
            "turn": board.turn,
            "in_check": in_check,
            "check_square": check_square,
            "last_move": last_move,
            "legal_moves": legal_map,
            "captured": board.captured_summary(),
            "moves": game_data["moves"],
        }

    def bootstrap(self, host_header: str | None = None) -> dict:
        lan_ip = get_local_ip()
        return {
            "players": self.db.list_players(include_bots=False),
            "ai_levels": list(AI_LEVELS.values()),
            "recent_games": self.db.list_games(limit=25),
            "lan_ip": lan_ip,
            "port": self.port,
            "host_hint": host_header or f"{lan_ip}:{self.port}",
        }

    def create_pvp_game(
        self,
        white_name: str,
        black_name: str,
        tabletop_rotated: bool = True,
    ) -> dict:
        w = self.db.get_or_create_player(white_name or "Player 1")
        b = self.db.get_or_create_player(black_name or "Player 2")
        game_id = self.db.create_game(
            white_player_id=w["id"],
            black_player_id=b["id"],
            mode="pvp",
            initial_fen=STARTING_FEN,
            tabletop_rotated=tabletop_rotated,
        )
        return self.build_game_payload(game_id)  # type: ignore[return-value]

    def create_ai_game(
        self,
        human_name: str,
        ai_level: int = 1,
        human_color: str = "w",
    ) -> dict:
        if ai_level not in AI_LEVELS:
            raise ValueError(f"Unsupported AI level: {ai_level}")
        cfg = AI_LEVELS[ai_level]
        color = random.choice(["w", "b"]) if human_color == "random" else human_color
        if color not in ("w", "b"):
            raise ValueError(f"Invalid human_color: {human_color!r}")

        human = self.db.get_or_create_player(human_name or "Player 1")
        bot = self.db.get_or_create_player(cfg["bot_username"], is_bot=True, default_elo=cfg["elo"])
        white_id, black_id = (human["id"], bot["id"]) if color == "w" else (bot["id"], human["id"])

        game_id = self.db.create_game(
            white_player_id=white_id,
            black_player_id=black_id,
            mode="ai",
            initial_fen=STARTING_FEN,
            ai_level=ai_level,
            ai_elo=cfg["elo"],
        )

        # If bot plays White, immediately make its opening move
        if color == "b":
            self._apply_ai_turn(game_id, ai_level)

        return self.build_game_payload(game_id)  # type: ignore[return-value]

    def _apply_move_internal(self, game_id: int, uci: str) -> dict:
        game_data = self.db.load_game(game_id)
        if not game_data:
            raise KeyError(f"Game {game_id} not found")
        if game_data["status"] != "in_progress":
            raise ValueError("Game is already finished")

        board = self._reconstruct_board(game_data)
        legal = board.generate_legal_moves()
        move_obj = next((m for m in legal if m.uci == uci.strip().lower()), None)
        if move_obj is None:
            raise ValueError(f"Illegal move: {uci}")

        moved_piece = board.squares[move_obj.from_sq] or ""
        san = board.move_to_san(move_obj, legal)
        captured = board.make_move(move_obj)
        ply = len(game_data["moves"]) + 1
        fen_after = board.to_fen()
        in_check = board.is_in_check()
        status, reason = board.game_status()
        is_mate = status in ("white_win", "black_win") and reason == "checkmate"

        self.db.record_move(
            game_id=game_id,
            ply=ply,
            move_uci=move_obj.uci,
            san=san,
            piece=moved_piece,
            captured_piece=captured,
            is_check=in_check,
            is_checkmate=is_mate,
            fen_after=fen_after,
        )
        if status != "in_progress" and reason:
            self.db.finish_game(game_id, status, reason)
        return {"status": status, "reason": reason}

    def _apply_ai_turn(self, game_id: int, ai_level: int) -> None:
        game_data = self.db.load_game(game_id)
        if not game_data or game_data["status"] != "in_progress":
            return
        board = self._reconstruct_board(game_data)
        ai_move = choose_best_move(board, level=ai_level)
        self._apply_move_internal(game_id, ai_move.uci)

    def play_move(self, game_id: int, uci: str) -> dict:
        with self._lock_for_game(game_id):
            res = self._apply_move_internal(game_id, uci)
            game_data = self.db.load_game(game_id)
            if (
                game_data
                and game_data["mode"] == "ai"
                and res["status"] == "in_progress"
                and game_data["ai_level"] is not None
            ):
                self._apply_ai_turn(game_id, int(game_data["ai_level"]))
            return self.build_game_payload(game_id)  # type: ignore[return-value]

    def undo_game(self, game_id: int) -> dict:
        with self._lock_for_game(game_id):
            game_data = self.db.load_game(game_id)
            if not game_data:
                raise KeyError(f"Game {game_id} not found")
            if game_data["status"] != "in_progress":
                raise ValueError("Cannot undo a finished game")
            if game_data["mode"] == "lan":
                raise ValueError("Undo is disabled in LAN 2-player matches")

            if game_data["mode"] == "ai":
                # Undo bot reply + human move (or 1 ply if only bot moved)
                self.db.undo_last_move(game_id)
                updated = self.db.load_game(game_id)
                if updated and updated["moves"]:
                    human_is_white = not updated["white_is_bot"]
                    current_turn_is_white = (len(updated["moves"]) % 2 == 0)
                    if current_turn_is_white != human_is_white:
                        self.db.undo_last_move(game_id)
            else:
                self.db.undo_last_move(game_id)
            return self.build_game_payload(game_id)  # type: ignore[return-value]

    def resign_game(self, game_id: int, side: str) -> dict:
        if side not in ("w", "b"):
            raise ValueError("Invalid side")
        with self._lock_for_game(game_id):
            status = "black_win" if side == "w" else "white_win"
            self.db.finish_game(game_id, status, "resignation")
            return self.build_game_payload(game_id)  # type: ignore[return-value]

    def draw_game(self, game_id: int, reason: str = "agreement") -> dict:
        with self._lock_for_game(game_id):
            self.db.finish_game(game_id, "draw", reason)
            return self.build_game_payload(game_id)  # type: ignore[return-value]

    def host_lan_room(self, username: str, color: str = "w") -> dict:
        host = self.db.get_or_create_player(username or "Host")
        room = self.rooms.create_room(host["username"], color)
        return {
            "room": self.rooms.serialize_room(room),
            "your_color": room.host_color,
            "lan_ip": get_local_ip(),
            "port": self.port,
        }

    def join_lan_room(self, code: str, username: str) -> dict:
        guest = self.db.get_or_create_player(username or "Guest")

        def create_lan_game(white_name: str, black_name: str, room_code: str) -> int:
            w = self.db.get_or_create_player(white_name)
            b = self.db.get_or_create_player(black_name)
            return self.db.create_game(
                white_player_id=w["id"],
                black_player_id=b["id"],
                mode="lan",
                initial_fen=STARTING_FEN,
                room_code=room_code,
            )

        room = self.rooms.join_room(code, guest["username"], create_lan_game)
        payload = self.build_game_payload(room.game_id)  # type: ignore[arg-type]
        event_body = {
            "room": self.rooms.serialize_room(room),
            "state": payload,
        }
        self.rooms.broadcast(room.code, "game_start", event_body)
        return {
            **event_body,
            "your_color": room.guest_color,
        }

    def lan_move(self, code: str, uci: str, side: str) -> dict:
        room = self.rooms.get_room(code)
        if not room or room.game_id is None:
            raise KeyError("Active LAN room not found")
        with self._lock_for_game(room.game_id):
            game_data = self.db.load_game(room.game_id)
            if not game_data or game_data["status"] != "in_progress":
                raise ValueError("LAN game is not in progress")
            board = self._reconstruct_board(game_data)
            if board.turn != side:
                raise ValueError("Wait for your opponent's move")
            self._apply_move_internal(room.game_id, uci)
            self.rooms.set_draw_offer(room.code, None)
            payload = self.build_game_payload(room.game_id)
            if payload and payload["game"]["status"] != "in_progress":
                self.rooms.mark_finished(room.code)
            event_body = {
                "room": self.rooms.serialize_room(room),
                "state": payload,
            }
            self.rooms.broadcast(room.code, "game_update", event_body)
            return event_body

    def lan_action(self, code: str, action: str, side: str) -> dict:
        room = self.rooms.get_room(code)
        if not room or room.game_id is None:
            raise KeyError("Active LAN room not found")

        if action == "resign":
            payload = self.resign_game(room.game_id, side)
            self.rooms.mark_finished(room.code)
            event_body = {"room": self.rooms.serialize_room(room), "state": payload}
            self.rooms.broadcast(room.code, "game_update", event_body)
            return event_body

        if action == "draw_offer":
            self.rooms.set_draw_offer(room.code, side)
            event_body = {"room": self.rooms.serialize_room(room), "from_side": side}
            self.rooms.broadcast(room.code, "draw_offer", event_body)
            return event_body

        if action == "draw_accept":
            payload = self.draw_game(room.game_id, "agreement")
            self.rooms.mark_finished(room.code)
            event_body = {"room": self.rooms.serialize_room(room), "state": payload}
            self.rooms.broadcast(room.code, "game_update", event_body)
            return event_body

        if action == "draw_decline":
            self.rooms.set_draw_offer(room.code, None)
            event_body = {"room": self.rooms.serialize_room(room), "from_side": side}
            self.rooms.broadcast(room.code, "draw_decline", event_body)
            return event_body

        raise ValueError(f"Unsupported LAN action: {action!r}")


class ChessHTTPHandler(BaseHTTPRequestHandler):
    service: ChessService

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def _send_json(self, data: dict | list, status: int = HTTPStatus.OK) -> None:
        raw = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _send_error_json(self, message: str, status: int = HTTPStatus.BAD_REQUEST) -> None:
        self._send_json({"error": message}, status=status)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        return json.loads(raw.decode("utf-8"))

    def _serve_file(self, rel_path: str) -> None:
        safe_path = (STATIC_DIR / rel_path).resolve()
        if not str(safe_path).startswith(str(STATIC_DIR.resolve())) or not safe_path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND)
            return
        mime, _ = mimetypes.guess_type(str(safe_path))
        content = safe_path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", f"{mime or 'application/octet-stream'}; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    def _handle_sse(self, code: str) -> None:
        try:
            q = self.service.rooms.subscribe(code)
        except KeyError:
            self._send_error_json("Room not found", HTTPStatus.NOT_FOUND)
            return

        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "keep-alive")
        self.end_headers()

        try:
            room = self.service.rooms.get_room(code)
            if room:
                init_payload: dict = {"room": self.service.rooms.serialize_room(room)}
                if room.game_id is not None:
                    init_payload["state"] = self.service.build_game_payload(room.game_id)
                self._write_sse("room_state", init_payload)

            ticks = 0
            while not self.service.stop_event.is_set():
                try:
                    event_name, payload = q.get(timeout=1.0)
                    self._write_sse(event_name, payload)
                    ticks = 0
                except queue.Empty:
                    ticks += 1
                    if ticks >= 15:
                        self.wfile.write(b": keepalive\n\n")
                        self.wfile.flush()
                        ticks = 0
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            self.service.rooms.unsubscribe(code, q)

    def _write_sse(self, event_name: str, payload: dict) -> None:
        msg = f"event: {event_name}\ndata: {json.dumps(payload)}\n\n".encode("utf-8")
        self.wfile.write(msg)
        self.wfile.flush()

    def do_GET(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/":
            self._serve_file("index.html")
            return
        if path.startswith("/static/"):
            self._serve_file(path[len("/static/"):])
            return

        if path == "/api/bootstrap":
            self._send_json(self.service.bootstrap(self.headers.get("Host")))
            return

        if path == "/api/leaderboard":
            self._send_json({"players": self.service.db.get_leaderboard(include_bots=True)})
            return

        if path == "/api/games":
            self._send_json({"games": self.service.db.list_games(limit=50)})
            return

        m_game = re.fullmatch(r"/api/games/(\d+)", path)
        if m_game:
            payload = self.service.build_game_payload(int(m_game.group(1)))
            if not payload:
                self._send_error_json("Game not found", HTTPStatus.NOT_FOUND)
            else:
                self._send_json(payload)
            return

        if path == "/api/lan/room":
            qs = parse_qs(parsed.query)
            code = (qs.get("code") or [""])[0]
            room = self.service.rooms.get_room(code)
            if not room:
                self._send_error_json("Room not found", HTTPStatus.NOT_FOUND)
                return
            resp: dict = {"room": self.service.rooms.serialize_room(room)}
            if room.game_id is not None:
                resp["state"] = self.service.build_game_payload(room.game_id)
            self._send_json(resp)
            return

        if path == "/api/lan/stream":
            qs = parse_qs(parsed.query)
            code = (qs.get("code") or [""])[0]
            self._handle_sse(code)
            return

        self._send_error_json("Not found", HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:  # noqa: N802
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            body = self._read_json()
        except json.JSONDecodeError:
            self._send_error_json("Invalid JSON body")
            return

        try:
            if path == "/api/games":
                mode = body.get("mode", "pvp")
                if mode == "pvp":
                    payload = self.service.create_pvp_game(
                        white_name=body.get("white_name", "Player 1"),
                        black_name=body.get("black_name", "Player 2"),
                        tabletop_rotated=bool(body.get("tabletop_rotated", True)),
                    )
                elif mode == "ai":
                    payload = self.service.create_ai_game(
                        human_name=body.get("human_name", "Player 1"),
                        ai_level=int(body.get("ai_level", 1)),
                        human_color=body.get("human_color", "w"),
                    )
                else:
                    self._send_error_json(f"Unsupported game mode: {mode}")
                    return
                self._send_json(payload, HTTPStatus.CREATED)
                return

            m_action = re.fullmatch(r"/api/games/(\d+)/(move|undo|resign|draw)", path)
            if m_action:
                game_id = int(m_action.group(1))
                action = m_action.group(2)
                if action == "move":
                    payload = self.service.play_move(game_id, body.get("uci", ""))
                elif action == "undo":
                    payload = self.service.undo_game(game_id)
                elif action == "resign":
                    payload = self.service.resign_game(game_id, body.get("side", "w"))
                else:
                    payload = self.service.draw_game(game_id)
                self._send_json(payload)
                return

            if path == "/api/lan/host":
                resp = self.service.host_lan_room(
                    username=body.get("username", "Host"),
                    color=body.get("color", "w"),
                )
                self._send_json(resp, HTTPStatus.CREATED)
                return

            if path == "/api/lan/join":
                resp = self.service.join_lan_room(
                    code=body.get("code", ""),
                    username=body.get("username", "Guest"),
                )
                self._send_json(resp)
                return

            if path == "/api/lan/move":
                resp = self.service.lan_move(
                    code=body.get("code", ""),
                    uci=body.get("uci", ""),
                    side=body.get("side", "w"),
                )
                self._send_json(resp)
                return

            if path == "/api/lan/action":
                resp = self.service.lan_action(
                    code=body.get("code", ""),
                    action=body.get("action", ""),
                    side=body.get("side", "w"),
                )
                self._send_json(resp)
                return

            self._send_error_json("Not found", HTTPStatus.NOT_FOUND)
        except KeyError as exc:
            self._send_error_json(str(exc), HTTPStatus.NOT_FOUND)
        except ValueError as exc:
            self._send_error_json(str(exc), HTTPStatus.BAD_REQUEST)


class ChessHTTPServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, server_address: tuple[str, int], service: ChessService) -> None:
        self.service = service

        class BoundHandler(ChessHTTPHandler):
            pass

        BoundHandler.service = service
        super().__init__(server_address, BoundHandler)

    def server_close(self) -> None:
        self.service.stop_event.set()
        super().server_close()


def create_server(host: str, port: int, db_path: str | Path) -> ChessHTTPServer:
    service = ChessService(db_path=db_path, port=port)
    server = ChessHTTPServer((host, port), service)
    service.port = server.server_address[1]
    return server
