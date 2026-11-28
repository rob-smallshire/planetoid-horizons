"""The enemies' screen (issue #13): a third attract screen, in MODE 2 and the game's font, between
the keys and the Hall of Fame (host/session.asm), giving the player the enemies' names and what
each is worth (Defender's attract mode has such a table; the layout and art here are the game's
own: its sprites, its 3 x 5 font, its scores).

Rendered offline as a MODE 2 screen (160 x 256, the default palette's colours 0-7), packed
(pack: zero runs) into sideways RAM beside the sprites (phgame.hwdiscs), and unpacked onto the
screen by host/session.asm's show_enemies.

    uv run python -m phgame.enemies          # writes build/enemies/enemies.png
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

GAME_DIRPATH = Path(__file__).resolve().parents[2]
OUT_DIRPATH = GAME_DIRPATH / "build" / "enemies"

W, H = 160, 256
BLACK, RED, GREEN, YELLOW, BLUE, MAGENTA, CYAN, WHITE = range(8)
RGB = {BLACK: (0, 0, 0), RED: (255, 0, 0), GREEN: (0, 255, 0), YELLOW: (255, 255, 0), BLUE: (0, 0, 255),
       MAGENTA: (255, 0, 255), CYAN: (0, 255, 255), WHITE: (255, 255, 255)}
PIXEL_ASPECT = 2.0 * (4 / 3) / (320 / 256) / 2   # a MODE 2 pixel's width over its height, on a 4:3 screen
SPRITE_COLOURS = {8: BLACK, 9: RED, 10: GREEN, 11: YELLOW, 12: MAGENTA}   # the game's logical colours past 7:
                                                 # opaque black; the bomber's turning three; the flashing one
ROW_TOP, ROW_STEP = 50, 29                       # the table's rows: their middles
SPRITE_X, NAME_X, SCORE_RIGHT = 22, 46, 152      # a row's sprite's middle, name's left, score's right


def text(img, s: str, left: int, top: int, colour: int, sx: int = 1, sy: int = 2) -> None:
    """s in the game's 3 x 5 font (phgame.title.FONT), each pixel sx wide and sy tall, 4 sx apart."""
    from .title import FONT
    for k, ch in enumerate(s):
        g = FONT[ch]
        for j in range(5):
            for i in range(3):
                if g[3 * j + i] == "1":
                    x, y = left + (4 * k + i) * sx, top + j * sy
                    img[y:y + sy, x:x + sx] = colour


def width(s: str, sx: int = 1) -> int:
    return (4 * len(s) - 1) * sx


def sprite(img, n: int, cx: int, cy: int) -> None:
    """Game sprite n centred at (cx, cy), its colours as SPRITE_COLOURS has them (0 clear)."""
    from .sprites import game_sprites
    sp = game_sprites()[n]
    left, top = cx - sp.w // 2, cy - sp.h // 2
    for j, row in enumerate(sp.px):
        for i, c in enumerate(row):
            if c:
                img[top + j, left + i] = SPRITE_COLOURS.get(c, c)


def line(img, x0: int, y0: int, x1: int, y1: int, colour: int) -> None:
    n = max(abs(x1 - x0), abs(y1 - y0), 1)
    for k in range(n + 1):
        img[round(y0 + (y1 - y0) * k / n), round(x0 + (x1 - x0) * k / n)] = colour


def mothership(img, cx: int, cy: int) -> None:
    """A mothership, as the game draws them: an octahedron, its apexes' edges yellow and its
    middle's green, seen a little from above and turned."""
    top, bottom = (cx, cy - 13), (cx, cy + 13)
    mid = [(cx - 7, cy), (cx - 2, cy + 3), (cx + 7, cy), (cx + 2, cy - 3)]
    for k in range(4):
        line(img, *mid[k], *mid[(k + 1) % 4], GREEN)
    for p in mid:
        line(img, *top, *p, YELLOW)
        line(img, *bottom, *p, YELLOW)


def entries() -> list[tuple]:
    """The table's rows: (name, its score, how it is drawn: a sprite number or "mothership")."""
    from . import game_ref as GR
    from . import objects_ref as OR
    from . import sprites as SP
    return [("RAIDER", GR.SCORE_RAIDER, OR.RAIDER_FIRST + 5 * 3 + 2),        # (upright, its third size)
            ("BOMBER", GR.FOE_SCORES[GR.BOMBER], SP.BOMBER_FIRST + 1 + 5 + 2),
            ("POD", GR.FOE_SCORES[GR.POD], SP.FOE_FIRST + 2),
            ("SWARMER", GR.FOE_SCORES[GR.SWARMER], SP.FOE_FIRST + SP.FOE_STEPS + 2),
            ("BAITER", GR.FOE_SCORES[GR.BAITER], SP.FOE_FIRST + 2 * SP.FOE_STEPS + 2),
            ("MOTHERSHIP", GR.SCORE_MOTHERSHIP, "mothership")]


def render() -> np.ndarray:
    img = np.zeros((H, W), np.uint8)
    head = "THE ENEMY"
    text(img, head, (W - width(head, 2)) // 2, 10, YELLOW, 2, 4)
    for k, (name, score, art) in enumerate(entries()):
        cy = ROW_TOP + k * ROW_STEP
        if art == "mothership":
            mothership(img, SPRITE_X, cy)
        else:
            sprite(img, art, SPRITE_X, cy)
        text(img, name, NAME_X, cy - 5, CYAN)
        s = str(score)
        text(img, s, SCORE_RIGHT - width(s), cy - 5, WHITE)
    rescue = "HUMANS SAVED 500"
    text(img, rescue, (W - width(rescue)) // 2, ROW_TOP + 6 * ROW_STEP - 2, GREEN)
    play = "PRESS SPACE TO PLAY"
    text(img, play, (W - width(play)) // 2, 238, MAGENTA)
    return img


def mode2_bytes(img: np.ndarray) -> bytes:
    """The screen as MODE 2 lays it out at &3000: 32 character rows of 80 cells, each cell 8
    bytes (its pixel rows), each byte 2 pixels (the left's colour bits at 7, 5, 3, 1, the right's
    at 6, 4, 2, 0)."""
    out = bytearray(W * H // 2)
    for y in range(H):
        for xb in range(W // 2):
            b = 0
            for p in range(2):
                c = int(img[y, 2 * xb + p])
                for bit in range(4):
                    b |= ((c >> bit) & 1) << (2 * bit + 1 - p)
            out[(y // 8) * 640 + xb * 8 + (y % 8)] = b
    return bytes(out)


def pack(data: bytes) -> bytes:
    """data packed (show_enemies unpacks it): 0, n (1-255) for n zeros; 1, n, v for n (1-255)
    copies of v (not 0); any other byte as itself (a lone 1 as 1, 1, 1); 0, 0 the end."""
    out = bytearray()
    k = 0
    while k < len(data):
        v, n = data[k], 1
        while k + n < len(data) and data[k + n] == v and n < 255:
            n += 1
        if v == 0:
            out += bytes([0, n])
        elif n >= 3 or v == 1:
            out += bytes([1, n, v])
        else:
            out.append(v)
            n = 1
        k += n
    return bytes(out + b"\0\0")


def unpack(packed: bytes) -> bytes:
    """pack's inverse (as show_enemies does it)."""
    out = bytearray()
    k = 0
    while True:
        b = packed[k]
        k += 1
        if b > 1:
            out.append(b)
        elif b == 1:
            out += bytes([packed[k + 1]]) * packed[k]
            k += 2
        elif packed[k] == 0:
            return bytes(out)
        else:
            out += bytes(packed[k])
            k += 1


ENEMIES_BANK, ENEMIES_AT = 5, 0xB400   # where the packed screen and its unpacker go (host/session.asm's):
                                       # bank 5, after the sprites (phgame.hwdiscs asserts the room)
UNPACK_ZP = 0xA8                       # its zero page (4 bytes: the OS's transient command space)


def bank_part(out_dirpath: Path) -> bytes:
    """The unpacker (at ENEMIES_AT: show_enemies calls it, the bank paged in) and the packed
    screen after it, assembled: it unpacks pack's codes onto the MODE 2 screen at &3000 (written
    to main memory: the caller has ACCCON so)."""
    from . import hostbuild
    packed = pack(mode2_bytes(render()))
    src, dst = UNPACK_ZP, UNPACK_ZP + 2
    lines = [
        "\\ Generated by phgame.enemies: do not edit.",
        f"src = &{src:02X}",
        f"dst = &{dst:02X}",
        f"ORG &{ENEMIES_AT:04X}",
        ".origin",
        "        LDA #LO(packed) : STA src : LDA #HI(packed) : STA src+1",
        "        LDA #0 : STA dst : LDA #&30 : STA dst+1",
        "        LDY #0",
        ".next   JSR get : CMP #2 : BCS lit            \\ (a byte not 0 or 1: itself)",
        "        CMP #1 : BEQ run",
        "        JSR get : BEQ done                     \\ 0, n: n zeros; 0, 0: the end",
        "        TAX : LDA #0 : JMP fill",
        ".run    JSR get : TAX : JSR get                \\ 1, n, v: n copies of v",
        ".fill   STA (dst),Y : INC dst : BNE f1 : INC dst+1",
        ".f1     DEX : BNE fill",
        "        JMP next",
        ".lit    STA (dst),Y : INC dst : BNE next : INC dst+1",
        "        JMP next",
        ".done   RTS",
        ".get    LDA (src),Y : INC src : BNE g1 : INC src+1",
        ".g1     CMP #0 : RTS",
        ".packed",
    ]
    lines += ["        EQUB " + ", ".join(str(b) for b in packed[k:k + 32]) for k in range(0, len(packed), 32)]
    lines.append(".end")
    lines.append("SAVE origin, end")
    out_dirpath.mkdir(parents=True, exist_ok=True)
    asm_filepath = out_dirpath / "enemies.asm"
    asm_filepath.write_text("\n".join(lines) + "\n")
    b = hostbuild.build(asm_filepath, out_dirpath, "enemies.bin")
    data = b.data
    assert ENEMIES_AT + len(data) <= 0xC000
    return data


def preview_png(img: np.ndarray, filepath: Path, scale: int = 3) -> None:
    from PIL import Image
    rgb = np.zeros((H, W, 3), np.uint8)
    for c, v in RGB.items():
        rgb[img == c] = v
    Image.fromarray(rgb).resize((round(W * scale * 2.5), H * scale * 1), Image.NEAREST).save(filepath)


def main() -> None:
    OUT_DIRPATH.mkdir(parents=True, exist_ok=True)
    img = render()
    preview_png(img, OUT_DIRPATH / "enemies.png")
    packed = pack(mode2_bytes(img))
    print(OUT_DIRPATH / "enemies.png", len(packed), "bytes packed")


if __name__ == "__main__":
    main()
