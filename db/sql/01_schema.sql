PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS players (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    is_bot INTEGER NOT NULL DEFAULT 0,
    elo_rating INTEGER NOT NULL DEFAULT 1200,
    wins INTEGER NOT NULL DEFAULT 0,
    losses INTEGER NOT NULL DEFAULT 0,
    draws INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS games (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    white_player_id INTEGER NOT NULL REFERENCES players(id),
    black_player_id INTEGER NOT NULL REFERENCES players(id),
    mode TEXT NOT NULL CHECK (mode IN ('pvp', 'ai', 'lan')),
    ai_level INTEGER,
    ai_elo INTEGER,
    room_code TEXT,
    tabletop_rotated INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'in_progress'
        CHECK (status IN ('in_progress', 'white_win', 'black_win', 'draw')),
    result_reason TEXT,
    initial_fen TEXT NOT NULL,
    current_fen TEXT NOT NULL,
    started_at TEXT NOT NULL DEFAULT (datetime('now')),
    ended_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_games_started_at ON games(started_at DESC);

CREATE TABLE IF NOT EXISTS moves (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    game_id INTEGER NOT NULL REFERENCES games(id) ON DELETE CASCADE,
    ply INTEGER NOT NULL,
    move_uci TEXT NOT NULL,
    san TEXT NOT NULL,
    piece TEXT NOT NULL,
    captured_piece TEXT,
    is_check INTEGER NOT NULL DEFAULT 0,
    is_checkmate INTEGER NOT NULL DEFAULT 0,
    fen_after TEXT NOT NULL,
    played_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE (game_id, ply)
);

CREATE INDEX IF NOT EXISTS idx_moves_game_ply ON moves(game_id, ply);
