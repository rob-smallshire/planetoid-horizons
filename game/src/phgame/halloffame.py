"""The play discs' MODE 7 screens (host/session.asm), as the tests expect them in screen memory.

Acornsoft Planetoid's, between games: a keys screen laid out as Planetoid's own; and its Hall
of Fame (hiscore, print_highs, input_name: planet2.asm in the disassembly), eight entries, a
new score going in above the first entry it beats strictly, the rest down one, the last lost.
Each screen has Planetoid's banner: red background, yellow, double height (&81 &9D &83 &8D).
"""

from __future__ import annotations

COLS, ROWS = 40, 25
MODE7_SCREEN = 0x7C00
ENTRIES = 8
DEFAULT = [(50000, "Defender"), (40000, "Guardian"), (30000, "Protector"), (20000, "Warden"),
           (15000, "Sentinel"), (10000, "Ranger"), (5000, "Patrol"), (2000, "Rookie")]   # ranks, at first
NAME_MAX = 20
HOF_TOP = 6                                     # the table's first row; two rows an entry
NAME_COL = 18

BANNER = bytes([0x81, 0x9D, 0x83, 0x8D])
RED, GREEN, YELLOW, CYAN, WHITE = 0x81, 0x82, 0x83, 0x86, 0x87
DOUBLE, FLASH = 0x8D, 0x88

KEYS = [(5, "K", "UP"), (6, "M", "DOWN"), (8, "Z", "BANK LEFT"), (9, "X", "BANK RIGHT"),
        (11, "SPACE", "FORWARD THRUST"), (12, "C", "REVERSE THRUST"), (14, "L", "FIRE"), (15, "SHIFT", "SMART BOMB"),
        (17, "H", "SCANNER ON/OFF"), (18, "P", "PAUSE ON/OFF"), (19, "ESCAPE", "ABANDON GAME"),
        (21, "1", "SOUND ON/OFF"), (22, "2", "MUSIC ON/OFF")]
KEYS_ROW = 3


class Screen:
    def __init__(self):
        self.cells = [bytearray(b" " * COLS) for _ in range(ROWS)]

    def put(self, col: int, row: int, *parts) -> "Screen":
        at = col
        for p in parts:
            b = bytes([p]) if isinstance(p, int) else (p.encode("ascii") if isinstance(p, str) else p)
            assert not set(b) & set(b"#_`"), b         # (the MOS swaps these in MODE 7)
            self.cells[row][at:at + len(b)] = b
            at += len(b)
        assert at <= COLS, (row, at)
        return self

    def bytes(self) -> bytes:
        return b"".join(self.cells)

    def text(self) -> list[str]:
        return ["".join(chr(c) if 32 <= c < 127 else "." for c in row) for row in self.cells]


def banner(s: Screen, title: str, col: int) -> Screen:
    for row in (0, 1):
        s.put(0, row, BANNER)
        s.put(col, row, title)
    return s


def keys_screen() -> bytes:
    s = banner(Screen(), "Planetoid Horizons", 11)
    s.put(4, KEYS_ROW, CYAN, "KEYS:")
    for row, key, action in KEYS:       # (yellow just before the key: right aligned to column 16)
        s.put(16 - len(key), row, YELLOW, key, WHITE, "- " + action)
    s.put(4, 23, CYAN, FLASH, "Press SPACE BAR to continue")
    return s.bytes()


def insert(table: list, score: int) -> int | None:
    """The score into the table (in place), as Planetoid's hiscore: its rank (0 first), or None."""
    for k, (points, _) in enumerate(table):
        if points < score:
            table.insert(k, (score, ""))
            del table[ENTRIES:]
            return k
    return None


def hof_screen(table: list, heading: str = "greatest", played: bool = True) -> bytes:
    """The Hall of Fame: "Today's Greatest" and the prompt to play (again), or (heading
    "congratulations") "Congratulations" and "Please enter your name"."""
    s = banner(Screen(), "Planetoid Horizons Hall of Fame", 5)
    for row in (3, 4):
        if heading == "greatest":
            s.put(10, row, DOUBLE, CYAN, "Today's Greatest")
        else:
            s.put(11, row, CYAN, DOUBLE, "Congratulations")
    for k, (points, name) in enumerate(table):
        row = HOF_TOP + 2 * k
        s.put(3, row, f"{k + 1:2d}.")
        s.put(7, row, f"{points:6d} ... {name}")
    if heading == "greatest":
        if played:
            s.put(2, 23, CYAN, FLASH, "Press the SPACE BAR to play again")
        else:
            s.put(5, 23, CYAN, FLASH, "Press the SPACE BAR to play")
    else:
        s.put(8, 23, CYAN, FLASH, "Please enter your name")
    return s.bytes()


def show(screen: bytes) -> str:
    return "\n".join("".join(chr(c) if 32 <= c < 127 else "." for c in screen[r * COLS:(r + 1) * COLS])
                     for r in range(ROWS))


def visible(screen: bytes) -> list[str]:
    """The screen's rows as they show: control codes (128 up) as spaces."""
    return ["".join(chr(c) if 32 <= c < 127 else " " for c in screen[r * COLS:(r + 1) * COLS]) for r in range(ROWS)]
