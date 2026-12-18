from __future__ import annotations

import argparse
from pathlib import Path

from db.repository import DatabaseManager


def main() -> None:
    default_db = Path(__file__).resolve().parent.parent / "chess.db"
    parser = argparse.ArgumentParser(description="Initialize PyChess SQLite database from db/sql/*.sql")
    parser.add_argument("--db", default=str(default_db), help="Target SQLite .db path")
    args = parser.parse_args()

    db = DatabaseManager(args.db)
    db.initialize()
    players = db.list_players(include_bots=True)
    print(f"Initialized database at {args.db} with {len(players)} seeded players/bots.")


if __name__ == "__main__":
    main()
