from __future__ import annotations

import argparse
import threading
import webbrowser
from pathlib import Path

from net.rooms import get_local_ip
from server import create_server


def main() -> None:
    parser = argparse.ArgumentParser(description="PyChess SQL — 2D Mobile & Desktop Chess Server")
    parser.add_argument("--host", default="0.0.0.0", help="Bind address (default: 0.0.0.0)")
    parser.add_argument("--port", type=int, default=8000, help="Port to listen on (default: 8000)")
    parser.add_argument(
        "--db",
        default=str(Path(__file__).with_name("chess.db")),
        help="Path to SQLite database file",
    )
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser")
    args = parser.parse_args()

    server = create_server(args.host, args.port, args.db)
    lan_ip = get_local_ip()
    local_url = f"http://localhost:{server.server_address[1]}"
    lan_url = f"http://{lan_ip}:{server.server_address[1]}"

    print("=" * 56)
    print("  PyChess SQL — 2D Mobile & Desktop Chess")
    print("=" * 56)
    print(f"  Database : {args.db}")
    print(f"  Desktop  : {local_url}")
    print(f"  Mobile   : {lan_url}  (same Wi-Fi / LAN)")
    print("  Press Ctrl+C to stop.")
    print("=" * 56)

    if not args.no_browser:
        threading.Timer(0.6, lambda: webbrowser.open(local_url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down PyChess SQL...")
    finally:
        server.shutdown()
        server.server_close()


if __name__ == "__main__":
    main()
