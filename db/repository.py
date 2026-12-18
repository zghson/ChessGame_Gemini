from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SQL_DIR = Path(__file__).with_name("sql")
INIT_SQL_FILES = ("01_schema.sql", "02_seed.sql", "03_views.sql")


def _elo_delta(rating_a: int, rating_b: int, score_a: float, k: int = 32) -> int:
    expected_a = 1.0 / (1.0 + 10.0 ** ((rating_b - rating_a) / 400.0))
    return round(k * (score_a - expected_a))


class DatabaseManager:
    """Thread-safe SQLite repository for players, Elo ratings, games, and moves."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self._lock = threading.Lock()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path, timeout=10.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA foreign_keys = ON;")
            with conn:
                yield conn
        finally:
            conn.close()

    def initialize(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._lock, self._connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL;")
            for filename in INIT_SQL_FILES:
                sql_text = (SQL_DIR / filename).read_text(encoding="utf-8")
                conn.executescript(sql_text)

    def get_or_create_player(
        self,
        username: str,
        is_bot: bool = False,
        default_elo: int = 1200,
    ) -> dict:
        clean = username.strip()
        if not clean:
            raise ValueError("Username cannot be empty")
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO players (username, is_bot, elo_rating)
                VALUES (?, ?, ?)
                """,
                (clean, int(is_bot), default_elo),
            )
            row = conn.execute(
                "SELECT * FROM players WHERE username = ?",
                (clean,),
            ).fetchone()
            return dict(row)

    def get_player(self, player_id: int) -> dict | None:
        with self._lock, self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM players WHERE id = ?",
                (player_id,),
            ).fetchone()
            return dict(row) if row else None

    def list_players(self, include_bots: bool = True) -> list[dict]:
        with self._lock, self._connect() as conn:
            if include_bots:
                rows = conn.execute(
                    "SELECT * FROM players ORDER BY is_bot ASC, elo_rating DESC, username ASC"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM players WHERE is_bot = 0 ORDER BY elo_rating DESC, username ASC"
                ).fetchall()
            return [dict(r) for r in rows]

    def get_leaderboard(self, include_bots: bool = True) -> list[dict]:
        with self._lock, self._connect() as conn:
            where = "" if include_bots else "WHERE is_bot = 0"
            rows = conn.execute(
                f"""
                SELECT
                    id, username, is_bot, elo_rating, wins, losses, draws,
                    (wins + losses + draws) AS games_played
                FROM players
                {where}
                ORDER BY elo_rating DESC, wins DESC, username ASC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def create_game(
        self,
        white_player_id: int,
        black_player_id: int,
        mode: str,
        initial_fen: str,
        ai_level: int | None = None,
        ai_elo: int | None = None,
        room_code: str | None = None,
        tabletop_rotated: bool = False,
    ) -> int:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO games (
                    white_player_id, black_player_id, mode, ai_level, ai_elo,
                    room_code, tabletop_rotated, status, initial_fen, current_fen
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'in_progress', ?, ?)
                """,
                (
                    white_player_id,
                    black_player_id,
                    mode,
                    ai_level,
                    ai_elo,
                    room_code,
                    int(tabletop_rotated),
                    initial_fen,
                    initial_fen,
                ),
            )
            return int(cur.lastrowid)

    def record_move(
        self,
        game_id: int,
        ply: int,
        move_uci: str,
        san: str,
        piece: str,
        captured_piece: str | None,
        is_check: bool,
        is_checkmate: bool,
        fen_after: str,
    ) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO moves (
                    game_id, ply, move_uci, san, piece,
                    captured_piece, is_check, is_checkmate, fen_after
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    game_id,
                    ply,
                    move_uci,
                    san,
                    piece,
                    captured_piece,
                    int(is_check),
                    int(is_checkmate),
                    fen_after,
                ),
            )
            conn.execute(
                "UPDATE games SET current_fen = ? WHERE id = ?",
                (fen_after, game_id),
            )

    def undo_last_move(self, game_id: int) -> dict | None:
        with self._lock, self._connect() as conn:
            game = conn.execute(
                "SELECT id, status, initial_fen FROM games WHERE id = ?",
                (game_id,),
            ).fetchone()
            if not game or game["status"] != "in_progress":
                return None

            last_move = conn.execute(
                "SELECT * FROM moves WHERE game_id = ? ORDER BY ply DESC LIMIT 1",
                (game_id,),
            ).fetchone()
            if not last_move:
                return None

            conn.execute("DELETE FROM moves WHERE id = ?", (last_move["id"],))
            prev_move = conn.execute(
                "SELECT fen_after FROM moves WHERE game_id = ? ORDER BY ply DESC LIMIT 1",
                (game_id,),
            ).fetchone()
            new_fen = prev_move["fen_after"] if prev_move else game["initial_fen"]
            conn.execute(
                "UPDATE games SET current_fen = ? WHERE id = ?",
                (new_fen, game_id),
            )
            return dict(last_move)

    def finish_game(
        self,
        game_id: int,
        status: str,
        result_reason: str,
    ) -> bool:
        if status not in ("white_win", "black_win", "draw"):
            raise ValueError(f"Invalid finished status: {status}")

        with self._lock, self._connect() as conn:
            game = conn.execute(
                """
                SELECT id, white_player_id, black_player_id, status
                FROM games WHERE id = ?
                """,
                (game_id,),
            ).fetchone()
            if not game or game["status"] != "in_progress":
                return False

            conn.execute(
                """
                UPDATE games
                SET status = ?, result_reason = ?, ended_at = datetime('now')
                WHERE id = ?
                """,
                (status, result_reason, game_id),
            )

            w_id = game["white_player_id"]
            b_id = game["black_player_id"]
            if w_id == b_id:
                return True

            white = conn.execute("SELECT * FROM players WHERE id = ?", (w_id,)).fetchone()
            black = conn.execute("SELECT * FROM players WHERE id = ?", (b_id,)).fetchone()
            if not white or not black:
                return True

            if status == "white_win":
                w_score, b_score = 1.0, 0.0
                w_col, b_col = "wins", "losses"
            elif status == "black_win":
                w_score, b_score = 0.0, 1.0
                w_col, b_col = "losses", "wins"
            else:
                w_score, b_score = 0.5, 0.5
                w_col, b_col = "draws", "draws"

            w_delta = _elo_delta(white["elo_rating"], black["elo_rating"], w_score)
            b_delta = _elo_delta(black["elo_rating"], white["elo_rating"], b_score)

            # Bot Elo ratings remain anchored to their calibrated target Elo
            if not white["is_bot"]:
                conn.execute(
                    f"""
                    UPDATE players
                    SET elo_rating = MAX(100, elo_rating + ?), {w_col} = {w_col} + 1
                    WHERE id = ?
                    """,
                    (w_delta, w_id),
                )
            else:
                conn.execute(
                    f"UPDATE players SET {w_col} = {w_col} + 1 WHERE id = ?",
                    (w_id,),
                )

            if not black["is_bot"]:
                conn.execute(
                    f"""
                    UPDATE players
                    SET elo_rating = MAX(100, elo_rating + ?), {b_col} = {b_col} + 1
                    WHERE id = ?
                    """,
                    (b_delta, b_id),
                )
            else:
                conn.execute(
                    f"UPDATE players SET {b_col} = {b_col} + 1 WHERE id = ?",
                    (b_id,),
                )
            return True

    def list_games(self, limit: int = 50) -> list[dict]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                """
                SELECT
                    g.*,
                    pw.username AS white_name,
                    pw.elo_rating AS white_elo,
                    pb.username AS black_name,
                    pb.elo_rating AS black_elo,
                    (SELECT COUNT(*) FROM moves m WHERE m.game_id = g.id) AS move_count
                FROM games g
                JOIN players pw ON pw.id = g.white_player_id
                JOIN players pb ON pb.id = g.black_player_id
                ORDER BY g.id DESC
                LIMIT ?
                """,
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def load_game(self, game_id: int) -> dict | None:
        with self._lock, self._connect() as conn:
            game_row = conn.execute(
                """
                SELECT
                    g.*,
                    pw.username AS white_name,
                    pw.elo_rating AS white_elo,
                    pw.is_bot AS white_is_bot,
                    pb.username AS black_name,
                    pb.elo_rating AS black_elo,
                    pb.is_bot AS black_is_bot
                FROM games g
                JOIN players pw ON pw.id = g.white_player_id
                JOIN players pb ON pb.id = g.black_player_id
                WHERE g.id = ?
                """,
                (game_id,),
            ).fetchone()
            if not game_row:
                return None
            moves_rows = conn.execute(
                "SELECT * FROM moves WHERE game_id = ? ORDER BY ply ASC",
                (game_id,),
            ).fetchall()
            data = dict(game_row)
            data["moves"] = [dict(m) for m in moves_rows]
            return data
