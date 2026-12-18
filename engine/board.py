from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

STARTING_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

PIECE_VALUES = {
    "p": 100,
    "n": 320,
    "b": 330,
    "r": 500,
    "q": 900,
    "k": 0,
}

STARTING_COUNTS = {
    "P": 8, "N": 2, "B": 2, "R": 2, "Q": 1,
    "p": 8, "n": 2, "b": 2, "r": 2, "q": 1,
}

KNIGHT_OFFSETS = (
    (-2, -1), (-2, 1), (-1, -2), (-1, 2),
    (1, -2), (1, 2), (2, -1), (2, 1),
)
KING_OFFSETS = (
    (-1, -1), (-1, 0), (-1, 1),
    (0, -1),           (0, 1),
    (1, -1),  (1, 0),  (1, 1),
)
DIAG_DIRS = ((-1, -1), (-1, 1), (1, -1), (1, 1))
ORTHO_DIRS = ((-1, 0), (1, 0), (0, -1), (0, 1))


def sq_to_rc(sq: int) -> tuple[int, int]:
    return divmod(sq, 8)


def rc_to_sq(row: int, col: int) -> int:
    return row * 8 + col


def sq_to_algebraic(sq: int) -> str:
    row, col = divmod(sq, 8)
    return f"{chr(ord('a') + col)}{8 - row}"


def algebraic_to_sq(name: str) -> int:
    if len(name) != 2 or name[0] not in "abcdefgh" or name[1] not in "12345678":
        raise ValueError(f"Invalid square name: {name!r}")
    col = ord(name[0]) - ord("a")
    row = 8 - int(name[1])
    return row * 8 + col


def piece_color(piece: str) -> str:
    return "w" if piece.isupper() else "b"


@dataclass(frozen=True)
class Move:
    from_sq: int
    to_sq: int
    promotion: str | None = None
    is_en_passant: bool = False
    is_castling: bool = False

    @property
    def uci(self) -> str:
        promo = self.promotion.lower() if self.promotion else ""
        return f"{sq_to_algebraic(self.from_sq)}{sq_to_algebraic(self.to_sq)}{promo}"


@dataclass
class _UndoRecord:
    move: Move
    moved_piece: str
    captured_piece: str | None
    captured_sq: int | None
    castling_rights: str
    ep_square: int | None
    halfmove_clock: int
    fullmove_number: int
    rep_key: tuple


class BoardState:
    """Full FIDE chess rules, FEN/SAN serialization, and fast make/undo."""

    def __init__(
        self,
        squares: list[str | None],
        turn: str = "w",
        castling_rights: str = "KQkq",
        ep_square: int | None = None,
        halfmove_clock: int = 0,
        fullmove_number: int = 1,
    ) -> None:
        self.squares = squares
        self.turn = turn
        self.castling_rights = castling_rights
        self.ep_square = ep_square
        self.halfmove_clock = halfmove_clock
        self.fullmove_number = fullmove_number
        self._history: list[_UndoRecord] = []
        self._rep_counts: dict[tuple, int] = {}
        key = self._repetition_key()
        self._rep_counts[key] = 1

    @classmethod
    def from_fen(cls, fen: str = STARTING_FEN) -> BoardState:
        parts = fen.strip().split()
        if len(parts) < 4:
            raise ValueError(f"Invalid FEN: {fen!r}")
        board_str, turn, castling, ep_str = parts[:4]
        halfmove = int(parts[4]) if len(parts) > 4 else 0
        fullmove = int(parts[5]) if len(parts) > 5 else 1

        ranks = board_str.split("/")
        if len(ranks) != 8:
            raise ValueError(f"Invalid FEN rank count: {fen!r}")

        squares: list[str | None] = [None] * 64
        for row, rank_str in enumerate(ranks):
            col = 0
            for ch in rank_str:
                if ch.isdigit():
                    col += int(ch)
                elif ch in "PNBRQKpnbrqk":
                    if col >= 8:
                        raise ValueError(f"FEN rank overflow: {rank_str!r}")
                    squares[row * 8 + col] = ch
                    col += 1
                else:
                    raise ValueError(f"Invalid FEN piece char: {ch!r}")
            if col != 8:
                raise ValueError(f"Invalid FEN rank width: {rank_str!r}")

        if turn not in ("w", "b"):
            raise ValueError(f"Invalid turn in FEN: {turn!r}")

        castling_clean = "" if castling == "-" else "".join(c for c in "KQkq" if c in castling)
        ep_square = None if ep_str == "-" else algebraic_to_sq(ep_str)
        return cls(squares, turn, castling_clean, ep_square, halfmove, fullmove)

    def to_fen(self) -> str:
        rank_strs: list[str] = []
        for row in range(8):
            empty = 0
            buf: list[str] = []
            for col in range(8):
                piece = self.squares[row * 8 + col]
                if piece is None:
                    empty += 1
                else:
                    if empty:
                        buf.append(str(empty))
                        empty = 0
                    buf.append(piece)
            if empty:
                buf.append(str(empty))
            rank_strs.append("".join(buf))
        castling = self.castling_rights if self.castling_rights else "-"
        ep = sq_to_algebraic(self.ep_square) if self.ep_square is not None else "-"
        return (
            f"{'/'.join(rank_strs)} {self.turn} {castling} {ep} "
            f"{self.halfmove_clock} {self.fullmove_number}"
        )

    def clone(self) -> BoardState:
        cloned = BoardState(
            list(self.squares),
            self.turn,
            self.castling_rights,
            self.ep_square,
            self.halfmove_clock,
            self.fullmove_number,
        )
        cloned._rep_counts = dict(self._rep_counts)
        return cloned

    def _repetition_key(self) -> tuple:
        return (tuple(self.squares), self.turn, self.castling_rights, self.ep_square)

    def find_king(self, color: str) -> int:
        target = "K" if color == "w" else "k"
        for sq, piece in enumerate(self.squares):
            if piece == target:
                return sq
        raise ValueError(f"King missing for color {color}")

    def is_square_attacked(self, sq: int, by_color: str) -> bool:
        row, col = divmod(sq, 8)
        # Pawn attacks: look from target square toward attacker's origin
        pawn = "P" if by_color == "w" else "p"
        pawn_src_row = row + 1 if by_color == "w" else row - 1
        if 0 <= pawn_src_row < 8:
            for dc in (-1, 1):
                c = col + dc
                if 0 <= c < 8 and self.squares[pawn_src_row * 8 + c] == pawn:
                    return True

        # Knight attacks
        knight = "N" if by_color == "w" else "n"
        for dr, dc in KNIGHT_OFFSETS:
            r, c = row + dr, col + dc
            if 0 <= r < 8 and 0 <= c < 8 and self.squares[r * 8 + c] == knight:
                return True

        # King adjacency
        king = "K" if by_color == "w" else "k"
        for dr, dc in KING_OFFSETS:
            r, c = row + dr, col + dc
            if 0 <= r < 8 and 0 <= c < 8 and self.squares[r * 8 + c] == king:
                return True

        # Orthogonal sliders (Rook / Queen)
        rook, queen = ("R", "Q") if by_color == "w" else ("r", "q")
        for dr, dc in ORTHO_DIRS:
            r, c = row + dr, col + dc
            while 0 <= r < 8 and 0 <= c < 8:
                p = self.squares[r * 8 + c]
                if p is not None:
                    if p == rook or p == queen:
                        return True
                    break
                r += dr
                c += dc

        # Diagonal sliders (Bishop / Queen)
        bishop = "B" if by_color == "w" else "b"
        for dr, dc in DIAG_DIRS:
            r, c = row + dr, col + dc
            while 0 <= r < 8 and 0 <= c < 8:
                p = self.squares[r * 8 + c]
                if p is not None:
                    if p == bishop or p == queen:
                        return True
                    break
                r += dr
                c += dc

        return False

    def is_in_check(self, color: str | None = None) -> bool:
        side = color or self.turn
        enemy = "b" if side == "w" else "w"
        return self.is_square_attacked(self.find_king(side), enemy)

    def _generate_pseudo_legal_moves(self) -> list[Move]:
        moves: list[Move] = []
        turn = self.turn
        enemy = "b" if turn == "w" else "w"

        for sq, piece in enumerate(self.squares):
            if piece is None or piece_color(piece) != turn:
                continue
            row, col = divmod(sq, 8)
            kind = piece.lower()

            if kind == "p":
                direction = -1 if turn == "w" else 1
                start_row = 6 if turn == "w" else 1
                promo_row = 0 if turn == "w" else 7

                # Single push
                one_row = row + direction
                if 0 <= one_row < 8:
                    one_sq = one_row * 8 + col
                    if self.squares[one_sq] is None:
                        if one_row == promo_row:
                            for promo in ("q", "r", "b", "n"):
                                moves.append(Move(sq, one_sq, promotion=promo))
                        else:
                            moves.append(Move(sq, one_sq))
                            # Double push
                            if row == start_row:
                                two_sq = (row + 2 * direction) * 8 + col
                                if self.squares[two_sq] is None:
                                    moves.append(Move(sq, two_sq))

                # Captures & en passant
                for dc in (-1, 1):
                    c = col + dc
                    if 0 <= c < 8 and 0 <= one_row < 8:
                        cap_sq = one_row * 8 + c
                        target = self.squares[cap_sq]
                        if target is not None and piece_color(target) == enemy:
                            if one_row == promo_row:
                                for promo in ("q", "r", "b", "n"):
                                    moves.append(Move(sq, cap_sq, promotion=promo))
                            else:
                                moves.append(Move(sq, cap_sq))
                        elif self.ep_square == cap_sq:
                            moves.append(Move(sq, cap_sq, is_en_passant=True))

            elif kind == "n":
                for dr, dc in KNIGHT_OFFSETS:
                    r, c = row + dr, col + dc
                    if 0 <= r < 8 and 0 <= c < 8:
                        to_sq = r * 8 + c
                        target = self.squares[to_sq]
                        if target is None or piece_color(target) == enemy:
                            moves.append(Move(sq, to_sq))

            elif kind in ("b", "r", "q"):
                dirs = DIAG_DIRS if kind == "b" else (ORTHO_DIRS if kind == "r" else DIAG_DIRS + ORTHO_DIRS)
                for dr, dc in dirs:
                    r, c = row + dr, col + dc
                    while 0 <= r < 8 and 0 <= c < 8:
                        to_sq = r * 8 + c
                        target = self.squares[to_sq]
                        if target is None:
                            moves.append(Move(sq, to_sq))
                        else:
                            if piece_color(target) == enemy:
                                moves.append(Move(sq, to_sq))
                            break
                        r += dr
                        c += dc

            elif kind == "k":
                for dr, dc in KING_OFFSETS:
                    r, c = row + dr, col + dc
                    if 0 <= r < 8 and 0 <= c < 8:
                        to_sq = r * 8 + c
                        target = self.squares[to_sq]
                        if target is None or piece_color(target) == enemy:
                            moves.append(Move(sq, to_sq))

                # Castling
                if turn == "w" and sq == 60:
                    if (
                        "K" in self.castling_rights
                        and self.squares[61] is None
                        and self.squares[62] is None
                        and self.squares[63] == "R"
                        and not self.is_square_attacked(60, "b")
                        and not self.is_square_attacked(61, "b")
                        and not self.is_square_attacked(62, "b")
                    ):
                        moves.append(Move(60, 62, is_castling=True))
                    if (
                        "Q" in self.castling_rights
                        and self.squares[59] is None
                        and self.squares[58] is None
                        and self.squares[57] is None
                        and self.squares[56] == "R"
                        and not self.is_square_attacked(60, "b")
                        and not self.is_square_attacked(59, "b")
                        and not self.is_square_attacked(58, "b")
                    ):
                        moves.append(Move(60, 58, is_castling=True))
                elif turn == "b" and sq == 4:
                    if (
                        "k" in self.castling_rights
                        and self.squares[5] is None
                        and self.squares[6] is None
                        and self.squares[7] == "r"
                        and not self.is_square_attacked(4, "w")
                        and not self.is_square_attacked(5, "w")
                        and not self.is_square_attacked(6, "w")
                    ):
                        moves.append(Move(4, 6, is_castling=True))
                    if (
                        "q" in self.castling_rights
                        and self.squares[3] is None
                        and self.squares[2] is None
                        and self.squares[1] is None
                        and self.squares[0] == "r"
                        and not self.is_square_attacked(4, "w")
                        and not self.is_square_attacked(3, "w")
                        and not self.is_square_attacked(2, "w")
                    ):
                        moves.append(Move(4, 2, is_castling=True))

        return moves

    def generate_legal_moves(self) -> list[Move]:
        side = self.turn
        legal: list[Move] = []
        for move in self._generate_pseudo_legal_moves():
            self.make_move(move)
            if not self.is_in_check(side):
                legal.append(move)
            self.undo_move()
        return legal

    def parse_uci(self, uci: str) -> Move:
        uci = uci.strip().lower()
        for move in self.generate_legal_moves():
            if move.uci == uci:
                return move
        raise ValueError(f"Illegal or invalid UCI move {uci!r} for position {self.to_fen()}")

    def make_move(self, move: Move) -> str | None:
        moved_piece = self.squares[move.from_sq]
        if moved_piece is None:
            raise ValueError(f"No piece at source square {move.from_sq}")

        captured_sq: int | None = None
        captured_piece: str | None = None

        if move.is_en_passant:
            cap_row = move.from_sq // 8
            cap_col = move.to_sq % 8
            captured_sq = cap_row * 8 + cap_col
            captured_piece = self.squares[captured_sq]
            self.squares[captured_sq] = None
        elif self.squares[move.to_sq] is not None:
            captured_sq = move.to_sq
            captured_piece = self.squares[move.to_sq]

        record = _UndoRecord(
            move=move,
            moved_piece=moved_piece,
            captured_piece=captured_piece,
            captured_sq=captured_sq,
            castling_rights=self.castling_rights,
            ep_square=self.ep_square,
            halfmove_clock=self.halfmove_clock,
            fullmove_number=self.fullmove_number,
            rep_key=(),
        )

        # Move piece (or promote)
        self.squares[move.from_sq] = None
        if move.promotion:
            self.squares[move.to_sq] = move.promotion.upper() if moved_piece.isupper() else move.promotion.lower()
        else:
            self.squares[move.to_sq] = moved_piece

        # Move rook on castling
        if move.is_castling:
            if move.to_sq == 62:
                self.squares[61], self.squares[63] = self.squares[63], None
            elif move.to_sq == 58:
                self.squares[59], self.squares[56] = self.squares[56], None
            elif move.to_sq == 6:
                self.squares[5], self.squares[7] = self.squares[7], None
            elif move.to_sq == 2:
                self.squares[3], self.squares[0] = self.squares[0], None

        # Update castling rights
        rights = set(self.castling_rights)
        if moved_piece == "K":
            rights.discard("K")
            rights.discard("Q")
        elif moved_piece == "k":
            rights.discard("k")
            rights.discard("q")
        for sq_touched in (move.from_sq, move.to_sq):
            if sq_touched == 63:
                rights.discard("K")
            elif sq_touched == 56:
                rights.discard("Q")
            elif sq_touched == 7:
                rights.discard("k")
            elif sq_touched == 0:
                rights.discard("q")
        self.castling_rights = "".join(c for c in "KQkq" if c in rights)

        # Update en passant square
        if moved_piece.lower() == "p" and abs(move.to_sq - move.from_sq) == 16:
            self.ep_square = (move.from_sq + move.to_sq) // 2
        else:
            self.ep_square = None

        # Clocks & turn
        if moved_piece.lower() == "p" or captured_piece is not None:
            self.halfmove_clock = 0
        else:
            self.halfmove_clock += 1

        if self.turn == "b":
            self.fullmove_number += 1
        self.turn = "b" if self.turn == "w" else "w"

        rep_key = self._repetition_key()
        record.rep_key = rep_key
        self._rep_counts[rep_key] = self._rep_counts.get(rep_key, 0) + 1
        self._history.append(record)
        return captured_piece

    def undo_move(self) -> None:
        if not self._history:
            raise ValueError("No moves to undo")
        record = self._history.pop()
        count = self._rep_counts.get(record.rep_key, 1) - 1
        if count <= 0:
            self._rep_counts.pop(record.rep_key, None)
        else:
            self._rep_counts[record.rep_key] = count

        move = record.move
        self.turn = "b" if self.turn == "w" else "w"
        self.castling_rights = record.castling_rights
        self.ep_square = record.ep_square
        self.halfmove_clock = record.halfmove_clock
        self.fullmove_number = record.fullmove_number

        # Undo castling rook
        if move.is_castling:
            if move.to_sq == 62:
                self.squares[63], self.squares[61] = self.squares[61], None
            elif move.to_sq == 58:
                self.squares[56], self.squares[59] = self.squares[59], None
            elif move.to_sq == 6:
                self.squares[7], self.squares[5] = self.squares[5], None
            elif move.to_sq == 2:
                self.squares[0], self.squares[3] = self.squares[3], None

        self.squares[move.from_sq] = record.moved_piece
        self.squares[move.to_sq] = None
        if record.captured_sq is not None:
            self.squares[record.captured_sq] = record.captured_piece

    def move_to_san(self, move: Move, legal_moves: Iterable[Move] | None = None) -> str:
        piece = self.squares[move.from_sq]
        if piece is None:
            raise ValueError("No piece at move origin")

        if move.is_castling:
            base = "O-O" if (move.to_sq % 8) == 6 else "O-O-O"
        else:
            kind = piece.lower()
            is_capture = move.is_en_passant or self.squares[move.to_sq] is not None
            dest = sq_to_algebraic(move.to_sq)

            if kind == "p":
                if is_capture:
                    from_file = sq_to_algebraic(move.from_sq)[0]
                    base = f"{from_file}x{dest}"
                else:
                    base = dest
                if move.promotion:
                    base += f"={move.promotion.upper()}"
            else:
                candidates = list(legal_moves) if legal_moves is not None else self.generate_legal_moves()
                same_dest = [
                    m for m in candidates
                    if m.to_sq == move.to_sq
                    and m.from_sq != move.from_sq
                    and self.squares[m.from_sq] == piece
                ]
                disambig = ""
                if same_dest:
                    from_alg = sq_to_algebraic(move.from_sq)
                    files_conflict = any(sq_to_algebraic(m.from_sq)[0] == from_alg[0] for m in same_dest)
                    ranks_conflict = any(sq_to_algebraic(m.from_sq)[1] == from_alg[1] for m in same_dest)
                    if not files_conflict:
                        disambig = from_alg[0]
                    elif not ranks_conflict:
                        disambig = from_alg[1]
                    else:
                        disambig = from_alg
                cap_sym = "x" if is_capture else ""
                base = f"{kind.upper()}{disambig}{cap_sym}{dest}"

        self.make_move(move)
        in_check = self.is_in_check()
        has_reply = bool(self.generate_legal_moves()) if in_check else True
        self.undo_move()

        if in_check:
            return base + ("#" if not has_reply else "+")
        return base

    def is_insufficient_material(self) -> bool:
        bishops: list[tuple[str, int]] = []
        knights = 0
        for sq, piece in enumerate(self.squares):
            if piece is None:
                continue
            kind = piece.lower()
            if kind in ("p", "r", "q"):
                return False
            if kind == "n":
                knights += 1
            elif kind == "b":
                row, col = divmod(sq, 8)
                bishops.append((piece_color(piece), (row + col) % 2))
        total_minors = knights + len(bishops)
        if total_minors <= 1:
            return True
        if knights == 0 and len(bishops) >= 2:
            colors = {sq_color for _, sq_color in bishops}
            if len(colors) == 1:
                return True
        return False

    def game_status(self) -> tuple[str, str | None]:
        legal = self.generate_legal_moves()
        if not legal:
            if self.is_in_check():
                winner = "black_win" if self.turn == "w" else "white_win"
                return winner, "checkmate"
            return "draw", "stalemate"
        if self.halfmove_clock >= 100:
            return "draw", "fifty_move"
        if self._rep_counts.get(self._repetition_key(), 0) >= 3:
            return "draw", "threefold"
        if self.is_insufficient_material():
            return "draw", "insufficient_material"
        return "in_progress", None

    def captured_summary(self) -> dict:
        current_counts: dict[str, int] = {}
        for piece in self.squares:
            if piece is not None and piece.lower() != "k":
                current_counts[piece] = current_counts.get(piece, 0) + 1

        captured_by_white: list[str] = []
        captured_by_black: list[str] = []
        white_mat = 0
        black_mat = 0

        for p, start_n in STARTING_COUNTS.items():
            cur_n = current_counts.get(p, 0)
            missing = max(0, start_n - cur_n)
            val = PIECE_VALUES[p.lower()]
            if p.islower():
                black_mat += cur_n * val
                captured_by_white.extend([p] * missing)
            else:
                white_mat += cur_n * val
                captured_by_black.extend([p] * missing)

        # Sort high value to low
        captured_by_white.sort(key=lambda ch: -PIECE_VALUES[ch.lower()])
        captured_by_black.sort(key=lambda ch: -PIECE_VALUES[ch.lower()])
        return {
            "captured_by_white": captured_by_white,
            "captured_by_black": captured_by_black,
            "advantage_white": (white_mat - black_mat) // 100,
        }
