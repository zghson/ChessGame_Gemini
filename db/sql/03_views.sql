-- Convenient read-only SQL views for leaderboard, games, and move logs

CREATE VIEW IF NOT EXISTS v_leaderboard AS
SELECT
    id,
    username,
    is_bot,
    elo_rating,
    wins,
    losses,
    draws,
    (wins + losses + draws) AS games_played
FROM players
ORDER BY elo_rating DESC, wins DESC, username ASC;

CREATE VIEW IF NOT EXISTS v_recent_games AS
SELECT
    g.id,
    g.mode,
    g.ai_level,
    g.ai_elo,
    g.room_code,
    g.tabletop_rotated,
    g.status,
    g.result_reason,
    pw.username AS white_name,
    pw.elo_rating AS white_elo,
    pb.username AS black_name,
    pb.elo_rating AS black_elo,
    (SELECT COUNT(*) FROM moves m WHERE m.game_id = g.id) AS move_count,
    g.started_at,
    g.ended_at
FROM games g
JOIN players pw ON pw.id = g.white_player_id
JOIN players pb ON pb.id = g.black_player_id
ORDER BY g.id DESC;

CREATE VIEW IF NOT EXISTS v_game_moves AS
SELECT
    m.game_id,
    m.ply,
    ((m.ply + 1) / 2) AS move_number,
    CASE WHEN m.ply % 2 = 1 THEN 'White' ELSE 'Black' END AS side,
    m.san,
    m.move_uci,
    m.piece,
    m.captured_piece,
    m.is_check,
    m.is_checkmate,
    m.fen_after,
    m.played_at
FROM moves m
ORDER BY m.game_id ASC, m.ply ASC;
