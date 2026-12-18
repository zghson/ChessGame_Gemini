-- Seed the 5 Elo-calibrated computer opponents (500 to 1200 Elo)
INSERT INTO players (username, is_bot, elo_rating)
VALUES
    ('Bot-500 (Novice)', 1, 500),
    ('Bot-700 (Apprentice)', 1, 700),
    ('Bot-850 (Challenger)', 1, 850),
    ('Bot-1050 (Tactician)', 1, 1050),
    ('Bot-1200 (Club Bot)', 1, 1200)
ON CONFLICT(username) DO UPDATE SET
    is_bot = 1,
    elo_rating = excluded.elo_rating;

-- Seed default human player profiles for instant With Friends play
INSERT OR IGNORE INTO players (username, is_bot, elo_rating)
VALUES
    ('Player 1', 0, 1200),
    ('Player 2', 0, 1200);
