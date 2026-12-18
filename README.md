# PyChess SQL — 2D Mobile & Desktop Chess

A responsive 2D chess game built with a **Python + SQLite** backend and a mobile/desktop browser frontend.

## Features
- **3 Game Modes**
  1. **With Friends (2P Tabletop)**: Fixed board with top/opponent SVG pieces rotated **180°** so two players sitting across from each other see their pieces upright.
  2. **With Computer (5 Levels: 500–1200 Elo)**: Negamax + Alpha-Beta AI calibrated across 5 seeded SQLite bots (`500`, `700`, `850`, `1050`, `1200` Elo).
  3. **LAN 2-Player**: Host a room and share a 6-character code or local Wi-Fi URL (`http://<lan-ip>:8000/?room=CODE`) with real-time Server-Sent Events sync.
- **SQLite Persistence (`db/sql/`)**:
  - `01_schema.sql`: `players`, `games`, and `moves` tables.
  - `02_seed.sql`: Seeds the 5 AI bots and default player profiles.
  - `03_views.sql`: Read-only SQL views (`v_leaderboard`, `v_recent_games`, `v_game_moves`).
  - `04_sample_queries.sql`: Ready-to-run analytical SQL queries.
- **Responsive 2D UI**: Works on mobile phones (portrait touch tap/drag, bottom dock, slide-up moves drawer) and desktop screens (two-column layout, Saved Games/Replay scrubber, SQL Leaderboard).

## Quick Start
Requires Python 3.11+ (no third-party packages required).

```bash
# Optional: pre-create chess.db from db/sql/*.sql
python -m db.init_db

# Start server (opens http://localhost:8000)
python main.py
```

## Run Tests
```bash
python -m unittest discover -s tests -v
```
