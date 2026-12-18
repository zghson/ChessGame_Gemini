-- Sample SQL queries for inspecting chess.db

-- 1. Current Elo leaderboard (humans & bots)
SELECT * FROM v_leaderboard;

-- 2. Recent games summary
SELECT * FROM v_recent_games LIMIT 20;

-- 3. Win/loss/draw breakdown vs Computer by Elo level
SELECT
    ai_elo,
    COUNT(*) AS total_games,
    SUM(CASE WHEN status = 'white_win' THEN 1 ELSE 0 END) AS white_wins,
    SUM(CASE WHEN status = 'black_win' THEN 1 ELSE 0 END) AS black_wins,
    SUM(CASE WHEN status = 'draw' THEN 1 ELSE 0 END) AS draws
FROM games
WHERE mode = 'ai'
GROUP BY ai_elo
ORDER BY ai_elo ASC;

-- 4. Full move log for the latest game
SELECT move_number, side, san, move_uci, is_check, is_checkmate
FROM v_game_moves
WHERE game_id = (SELECT MAX(id) FROM games);
