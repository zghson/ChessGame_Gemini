from __future__ import annotations

import queue
import random
import socket
import string
import threading
from dataclasses import dataclass, field

ROOM_ALPHABET = "".join(c for c in string.ascii_uppercase + string.digits if c not in "0O1I")


def get_local_ip() -> str:
    """Best-effort detection of the machine's active LAN IPv4 address."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            sock.settimeout(0.2)
            sock.connect(("10.255.255.255", 1))
            ip = sock.getsockname()[0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    try:
        ip = socket.gethostbyname(socket.gethostname())
        if ip:
            return ip
    except OSError:
        pass
    return "127.0.0.1"


@dataclass
class LanRoom:
    code: str
    host_name: str
    host_color: str  # 'w' or 'b'
    guest_name: str | None = None
    guest_color: str | None = None
    status: str = "waiting"  # 'waiting' | 'playing' | 'finished'
    game_id: int | None = None
    pending_draw_from: str | None = None
    subscribers: list[queue.Queue] = field(default_factory=list)


class RoomManager:
    """Thread-safe LAN 2-player room registry and SSE event fan-out."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._rooms: dict[str, LanRoom] = {}

    def _generate_code(self) -> str:
        for _ in range(50):
            code = "".join(random.choice(ROOM_ALPHABET) for _ in range(6))
            if code not in self._rooms:
                return code
        raise RuntimeError("Could not allocate unique LAN room code")

    def create_room(self, host_name: str, host_color: str = "w") -> LanRoom:
        if host_color == "random":
            resolved = random.choice(["w", "b"])
        elif host_color in ("w", "b"):
            resolved = host_color
        else:
            raise ValueError(f"Invalid host_color: {host_color!r}")

        with self._lock:
            code = self._generate_code()
            room = LanRoom(
                code=code,
                host_name=host_name.strip() or "Host",
                host_color=resolved,
            )
            self._rooms[code] = room
            return room

    def get_room(self, code: str) -> LanRoom | None:
        with self._lock:
            return self._rooms.get(code.strip().upper())

    def join_room(self, code: str, guest_name: str, game_id_factory) -> LanRoom:
        clean_code = code.strip().upper()
        clean_guest = guest_name.strip() or "Guest"
        with self._lock:
            room = self._rooms.get(clean_code)
            if room is None:
                raise KeyError(f"Room {clean_code} not found")
            if room.status != "waiting" or room.guest_name is not None:
                raise ValueError(f"Room {clean_code} is already full")

            room.guest_name = clean_guest
            room.guest_color = "b" if room.host_color == "w" else "w"
            white_name = room.host_name if room.host_color == "w" else room.guest_name
            black_name = room.host_name if room.host_color == "b" else room.guest_name
            room.game_id = game_id_factory(white_name, black_name, clean_code)
            room.status = "playing"
            return room

    def mark_finished(self, code: str) -> None:
        with self._lock:
            room = self._rooms.get(code.strip().upper())
            if room:
                room.status = "finished"
                room.pending_draw_from = None

    def set_draw_offer(self, code: str, side: str | None) -> None:
        with self._lock:
            room = self._rooms.get(code.strip().upper())
            if room:
                room.pending_draw_from = side

    def subscribe(self, code: str) -> queue.Queue:
        clean_code = code.strip().upper()
        q: queue.Queue = queue.Queue()
        with self._lock:
            room = self._rooms.get(clean_code)
            if room is None:
                raise KeyError(f"Room {clean_code} not found")
            room.subscribers.append(q)
        return q

    def unsubscribe(self, code: str, q: queue.Queue) -> None:
        clean_code = code.strip().upper()
        with self._lock:
            room = self._rooms.get(clean_code)
            if room and q in room.subscribers:
                room.subscribers.remove(q)

    def broadcast(self, code: str, event_name: str, payload: dict) -> None:
        clean_code = code.strip().upper()
        with self._lock:
            room = self._rooms.get(clean_code)
            if not room:
                return
            targets = list(room.subscribers)
        for q in targets:
            q.put((event_name, payload))

    @staticmethod
    def serialize_room(room: LanRoom) -> dict:
        return {
            "code": room.code,
            "host_name": room.host_name,
            "host_color": room.host_color,
            "guest_name": room.guest_name,
            "guest_color": room.guest_color,
            "status": room.status,
            "game_id": room.game_id,
            "pending_draw_from": room.pending_draw_from,
        }
