"""Sprites: the pre-rendered MODE 2 sprites, as the host draws them.

The sprites come from labs (`phgeom game-sprites` -> data/sprites.json): the
humans and raiders the browser prototype's (the raider Planetoid's lander, scaled
and rotated by sim.rotsprite), the ship rendered from its 3D model
(labs shipmodel: per view, a camera elevation and a pitch, five banks); per
kind, per size step or view, five rotations (-30, -15, 0, 15, 30 degrees),
each a grid of palette indices (0 none, 8 opaque black) with an anchor. Here
they are trimmed to their pixels and turned into the host's form
(host/sprite.asm):

* A MODE 2 byte holds two pixels, the left in bits 7, 5, 3, 1 and the right
  in 6, 4, 2, 0 (colour bits 3 to 0). A sprite at an even or an odd x falls
  differently across bytes, so each has two variants, one a parity.
* A variant is a mask and a data block, a byte each a screen byte, row by
  row: the host draws screen = (screen AND mask) OR data.
* The table (at the start of bank 4's file): eight bytes a variant (mask
  address, data address, width in bytes, height, sideways RAM bank, 0), the
  variant of sprite n at parity p being 2 n + p. The variants fill bank 4
  after the table, then banks 5, 6 and 7: a file each (host_files).

The ARM chooses a sprite and its place: ship_sprite is the reference for the
ship (arm/sprite.s does exactly it).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from .render_ref import m16, project_point

SPRITES_FILEPATH = Path(__file__).resolve().parents[2] / "data" / "sprites.json"
LOAD_ADDRESS = 0x8000           # host: a sideways RAM bank (host/sprite.asm pages it in)
BANKS = (4, 5, 6, 7)            # the Master's sideways RAM
BANK_BYTES = 0x4000
ROTATIONS = 5
PITCHES = 3                     # level, climbing, diving
VIEWS = 3                       # the camera's elevation above the ship: about 27, 18, 10 degrees
SHIP_COUNT = VIEWS * PITCHES * ROTATIONS
PLAYFIELD_TOP, W, H = 32, 160, 256


@dataclass
class Sprite:
    w: int        # pixels
    h: int
    ax: int       # the anchor, in the trimmed grid
    ay: int
    px: list      # rows of palette indices


def load(filepath: Path = SPRITES_FILEPATH) -> dict:
    return json.loads(Path(filepath).read_text())["sprites"]


def load_foes(filepath: Path = SPRITES_FILEPATH) -> dict:
    """The leaning foes labs makes by RotSprite (sim.foe_set): per kind, per size step, per
    rotation its rows of Planetoid's colour keys, the upright None."""
    return json.loads(Path(filepath).read_text())["foes"]


def trimmed(entry: dict) -> Sprite:
    rows = [[c if isinstance(c, int) else int(c) for c in row] for row in entry["px"]]
    ys = [j for j, row in enumerate(rows) if any(row)]
    xs = [i for i in range(entry["w"]) if any(row[i] for row in rows)]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    return Sprite(x1 - x0 + 1, y1 - y0 + 1, entry["ax"] - x0, entry["ay"] - y0,
                  [row[x0:x1 + 1] for row in rows[y0:y1 + 1]])


SHIP_WHITE = 14                 # the ship's hull: white, but its own logical colour, which the
                                # host flashes red and white as it dies (game_ref.palette)
METAL = 15                      # the shrapnel's: white, then red


def ship_sprites(data: dict | None = None) -> list[Sprite]:
    """The ship's 45 sprites: (view * 3 + pitch (level, climbing, diving)) * 5 + rotation; its
    white in SHIP_WHITE."""
    data = data or load()
    out = [trimmed(data["ship3d"][v][r]) for v in range(VIEWS * PITCHES) for r in range(ROTATIONS)]
    for sp in out:
        sp.px = [[SHIP_WHITE if c == 7 else c for c in row] for row in sp.px]
    return out


# Acornsoft Planetoid's floating scores, img250 and img500 (e00.asm &10BE, &10CE: 10 x 8 MODE 2
# pixels; docs/planetoid-score-popups.md), unaltered but for their colours: each digit's
# logical colour 1, 2 or 3 is here 9, 10 or 11 (A, B), which the host rotates through
# red, yellow and blue as Planetoid did 1-3 (the game's 0-7 are fixed: the terrain is 1).
POPUP_IMAGES = {
    "250": ["..........", "..........", ".BBBAAA999", "...BA..9.9", ".BBBAAA9.9", ".B....A9.9",
            ".BBBAAA999", ".........."],
    "500": ["..........", "..........", "AAA999BBB.", "A..9.9B.B.", "AAA9.9B.B.", "..A9.9B.B.",
            "AAA999BBB.", ".........."],
}
POPUP_COLOURS = (9, 10, 11)


def popup_sprites() -> list[Sprite]:
    """The 250 and the 500 (game_ref.P250, P500), anchored at their middle."""
    out = []
    for name in ("250", "500"):
        sp = trimmed({"w": 10, "h": 8, "ax": 0, "ay": 0,
                      "px": [[int(c, 16) for c in row.replace(".", "0")] for row in POPUP_IMAGES[name]]})
        sp.ax, sp.ay = sp.w // 2, sp.h // 2
        out.append(sp)
    return out


def game_sprites(data: dict | None = None) -> list[Sprite]:
    """Every sprite the game draws, by number: the ship's 45 (0-44), the humans' 15 (45-59:
    size step (4, 6, 8 rows) * 5 + rotation), the raiders' 25 (60-84: the first five of
    their six size steps; the sixth's variants overflow the host's 256 bytes), the score
    popups' 2 (85, 86: 250, 500), the shrapnel's block (87: Planetoid's imgShrapnel, 2 x 4,
    in METAL), the aiming reticle (88), the tally's (89-102: tally_sprites), the raiders'
    bullet (103: Planetoid's imgKugel; the mines' too), Planetoid's pod, swarmer and baiter in
    three size steps each (104-112: foe_sprites), the battle in space's words (113-115: DESTROY
    THE, MOTHERSHIPS, TRACTOR FIELD: text_sprites), Planetoid's bomber (116-126: bomber_sprites).
    127 in all: the host numbers their variants (two each) in a byte."""
    data = data or load()
    return (ship_sprites(data) + [trimmed(data["human"][k][r]) for k in range(3) for r in range(ROTATIONS)]
            + [trimmed(data["raider"][k][r]) for k in range(5) for r in range(ROTATIONS)] + popup_sprites()
            + [Sprite(2, 4, 1, 2, [[METAL] * 2] * 4)] + [reticle()] + tally_sprites() + [bullet()]
            + foe_sprites() + text_sprites() + bomber_sprites())


# The prototype's HUD font (game.js FONT: 3 x 5, a pixel's gap between letters), for the words of the
# battle in space, drawn as sprites (no lines: the frame's are few)
TEXT_FONT = {
    'A': '010101111101101', 'C': '111100100100111', 'D': '110101101101110', 'E': '111100110100111',
    'F': '111100110100100', 'H': '101101111101101', 'I': '111010010010111', 'L': '100100100100111',
    'M': '101111111101101', 'O': '111101101101111', 'P': '111101111100100', 'R': '110101110101101',
    'S': '111100111001111', 'T': '111010010010010', 'Y': '101101010010010', ' ': '000000000000000',
}
TEXTS = (("DESTROY THE", 12), ("MOTHERSHIPS", 12), ("TRACTOR FIELD", 5))   # the flashing colour; magenta
TEXT_AT = ((34, 36), (82, 36), (54, 44))       # their top left, just below the HUD (issue #12: not over
                                                # the ship; DESTROY THE MOTHERSHIPS in two, the host's
                                                # sprites being 62 pixels wide at most)


def text_sprites() -> list[Sprite]:
    """The battle's words, each a sprite in its colour, anchored at its top left."""
    out = []
    for text, colour in TEXTS:
        rows = [[0] * (4 * len(text) - 1) for _ in range(5)]
        for k, ch in enumerate(text):
            for j in range(5):
                for i in range(3):
                    if TEXT_FONT[ch][3 * j + i] == "1":
                        rows[j][4 * k + i] = colour
        out.append(trimmed({"w": len(rows[0]), "h": 5, "ax": 0, "ay": 0, "px": rows}))
    return out


# Acornsoft Planetoid's other enemies, at its size (e00.asm imgBomber, imgPod, imgSwarmer, imgBaiter,
# column-major; the prototype's PSPRITES, its swarmer and baiter as decoded again), in its
# logical colours: 1-3 its rotating colours, 4 its flashing one, 8 opaque black, 9-f red, green,
# yellow, blue, magenta, cyan, white
FOE_IMAGES = {
    "bomber": [".ddddd", "11111d", "12221d", "12321d", "12321d", "12221d", "11111.", "11111."],
    "pod": ["..9...", ".494..", ".494..", "99999.", "99999.", ".494..", ".494..", "..9..."],
    "swarmer": ["..9...", ".999..", "9b9b9.", ".999.."],
    "baiter": ["..aaaaaa..", ".a888888a.", "abb8bb8bba", ".aaaaaaaa."],
}
# Planetoid's to ours (the prototype's pSpriteColour): its rotating 1-3 our 9-11 (which the host
# cycles red, yellow, blue, as the popups'), its flashing 4 our 12 (FLASH), 8 opaque black, its
# fixed 9-15 our 1-7
FOE_COLOURS = {1: 9, 2: 10, 3: 11, 4: 12, 8: 8, **{c: c - 8 for c in range(9, 16)}}


FOE_STEPS = 3                   # half, Planetoid's own size, double (the prototype's PSTEPS)


def foe_step_image(rows: list[str], step: int) -> list[str]:
    """An image at a size step (the prototype's pSpriteStep): 1 as it is; 2 each pixel 2 x 2;
    0 (half) each 2 x 2 block its first pixel in the order (j, i), (j, i+1), (j+1, i),
    (j+1, i+1), else none (odd sizes: the partial blocks)."""
    if step == 1:
        return rows
    if step == 2:
        return [r for row in rows for r in ("".join(c + c for c in row),) * 2]
    out = []
    for j in range(0, len(rows), 2):
        row = ""
        for i in range(0, len(rows[j]), 2):
            block = [rows[jj][ii] for jj, ii in ((j, i), (j, i + 1), (j + 1, i), (j + 1, i + 1))
                     if jj < len(rows) and ii < len(rows[jj])]
            row += next((c for c in block if c != "."), ".")
        out.append(row)
    return out


def foe_sprites() -> list[Sprite]:
    """The pod (6 x 8), swarmer (6 x 4) and baiter (10 x 4), each in its three size steps
    ((kind - 2) * 3 + step: half, Planetoid's, double), upright, trimmed, each anchored where
    the prototype centres it (its untrimmed middle: x0 = round(x - w / 2)). The bomber's are
    bomber_sprites."""
    return [foe_sprite(foe_step_image(FOE_IMAGES[name], step))
            for name in ("pod", "swarmer", "baiter") for step in range(FOE_STEPS)]


def foe_sprite(rows: list[str]) -> Sprite:
    """A foe's image (Planetoid's colour keys), trimmed, anchored at its untrimmed middle."""
    w, h = len(rows[0]), len(rows)
    return trimmed({"w": w, "h": h, "ax": w // 2, "ay": h // 2,
                    "px": [[FOE_COLOURS[int(c, 16)] if c != "." else 0 for c in row] for row in rows]})


def bomber_sprites(foes: dict | None = None) -> list[Sprite]:
    """The bomber: half its size upright, then its own size and double, each in the five
    rotations (1 + (step - 1) * 5 + rotation, as the raiders'): upright its plain scaling
    (foe_step_image, as foe_sprites'), leaning RotSprite's (labs sim.foe_set, from
    data/sprites.json). The half size does not lean: 3 x 4 pixels, its leans are one blob."""
    leans = (foes or load_foes())["bomber"]
    return [foe_sprite(foe_step_image(FOE_IMAGES["bomber"], 0))] + [
        foe_sprite(foe_step_image(FOE_IMAGES["bomber"], step) if rows is None else rows)
        for step in range(1, FOE_STEPS) for rows in leans[step]]


def foe_of(n: int) -> tuple[int, int] | None:
    """Sprite n's foe kind (game_ref's 1-4) and size step, or None."""
    if FOE_FIRST <= n < FOE_FIRST + 3 * FOE_STEPS:
        return 2 + (n - FOE_FIRST) // FOE_STEPS, (n - FOE_FIRST) % FOE_STEPS
    if BOMBER_FIRST <= n < BOMBER_FIRST + 1 + 5 * (FOE_STEPS - 1):
        return 1, 0 if n == BOMBER_FIRST else 1 + (n - BOMBER_FIRST - 1) // 5
    return None


BULLET_WHITE = 7


def bullet() -> Sprite:
    """The raiders' bullet: Planetoid's imgKugel, a MODE 2 byte wide and two rows high (2 x 2
    pixels), white; anchored at its top left (where the prototype plots its two pixels)."""
    return Sprite(2, 2, 0, 0, [[BULLET_WHITE] * 2] * 2)


# Acornsoft Planetoid's tally screen (done_level; docs/progression.md): its words in its custom
# characters 224-238 (the loader's DATA: 8 x 8 pixels, two 4-pixel letters to a character), its
# score digits (e00.asm: 4 x 7), its humanoid (imgMan, 2 x 8, its logical colours); as the
# prototype's PCHARS, PDIGITS, PMAN
PCHARS = {224: "EEA4A4E4A4A4A400", 225: "EE4A4A4E4A4A4A00", 226: "EA8A8A8C8A8AEA00",
          227: "0A0A0A0A0E0E0A00", 228: "EAAAAAEAAAA4A400", 229: "E08080E08080E000", 230: "0E08080808080E00",
          231: "EAAEAEAAAAAAEA00", 232: "E8A8A8E888888E00", 233: "EE8484E48484E400", 234: "EC8A8AEA8A8AEC00",
          235: "CEAAAACAAAAACE00", 236: "AAAAEAEAEAAAAE00", 237: "E08080E02020E000", 238: "A0A0A040A0A0A000"}
PDIGITS = ["1110101010101010101011100000", "0100110001000100010001001110", "1110001000101110100010001110",
           "1110001000101110001000101110", "1010101010101110001000100010", "1110100010001110001000101110",
           "1110100010001110101010101110", "1110001000100010001000100010", "1110101010101110101010101110",
           "1110101010101110001000101110"]
PMAN = [[10, 10], [10, 11], [10, 11], [10, 10], [13, 13], [4, 13], [4, 13], [4, 13]]
PMAN_COLOURS = {10: 2, 11: 3, 13: 5, 4: 12}     # Planetoid's to ours: green, yellow, magenta, the flash
TALLY_WORDS = ((224, 230), (230, 235), (235, 239))  # ATTACK WAVE, COMPLETED, BONUS X: their characters
TALLY_COLOUR = 12               # the text's: the flashing colour (game_ref.FLASH)


def tally_sprites() -> list[Sprite]:
    """The tally's: its three words (each its characters side by side), the digits 0-9, the
    humanoid; each trimmed, its anchor where its untrimmed top-left was (so placed at a
    character cell's corner, or a digit's)."""
    out = []
    for a, b in TALLY_WORDS:
        rows = [[TALLY_COLOUR if int(PCHARS[c][2 * j:2 * j + 2], 16) & 0x80 >> i else 0
                 for c in range(a, b) for i in range(8)] for j in range(8)]
        out.append(trimmed({"w": 8 * (b - a), "h": 8, "ax": 0, "ay": 0, "px": rows}))
    for d in PDIGITS:
        rows = [[TALLY_COLOUR if d[4 * j + i] == "1" else 0 for i in range(4)] for j in range(7)]
        out.append(trimmed({"w": 4, "h": 7, "ax": 0, "ay": 0, "px": rows}))
    out.append(Sprite(2, 8, 0, 0, [[PMAN_COLOURS[c] for c in row] for row in PMAN]))
    return out


def reticle() -> Sprite:
    """The aiming reticle (a trial): four dots about an empty middle, 3 x 5 (square on the
    screen), in the laser's flashing colour (game_ref.FLASH), anchored at the middle."""
    from .game_ref import FLASH
    rows = [".X.", "...", "X.X", "...", ".X."]
    return Sprite(3, 5, 1, 2, [[FLASH if c == "X" else 0 for c in row] for row in rows])


POPUP_FIRST = SHIP_COUNT + 15 + 25
SHRAP_SPRITE = POPUP_FIRST + 2
RETICLE_SPRITE = SHRAP_SPRITE + 1
TALLY_FIRST = RETICLE_SPRITE + 1  # the tally's words (ATTACK WAVE, COMPLETED, BONUS X),
TALLY_DIGITS = TALLY_FIRST + 3  # its digits 0-9,
TALLY_MAN = TALLY_DIGITS + 10   # its humanoid
BULLET_SPRITE = TALLY_MAN + 1   # the raiders' bullet (and the mines)
FOE_FIRST = BULLET_SPRITE + 1   # the pod's, swarmer's, baiter's (game_ref's kinds 2-4), 3 steps each
TEXT_FIRST = FOE_FIRST + 9      # DESTROY THE, MOTHERSHIPS, TRACTOR FIELD
BOMBER_FIRST = TEXT_FIRST + 3   # the bomber (kind 1): half size upright, then 1 + (step - 1) * 5 + rotation
MAX_SPRITES = 64                # a frame's sprites, at most (live.s sprites, host/hframe.asm)


def mode2_bits(c: int, left: bool) -> int:
    c = 0 if c == 8 else c  # 8 is opaque black: colour 0, but not transparent; 9-15 logical colours
    b = ((c & 8) << 4) | ((c & 4) << 3) | ((c & 2) << 2) | ((c & 1) << 1)
    return b if left else b >> 1


def variant(sp: Sprite, parity: int) -> tuple[int, list[int], list[int]]:
    """(width in bytes, masks, data) for the sprite's left pixel at an x of this parity."""
    wb = (parity + sp.w + 1) // 2
    masks, data = [], []
    for row in sp.px:
        m, d = [0xFF] * wb, [0] * wb
        for i, c in enumerate(row):
            if not c:
                continue
            k, left = (parity + i) >> 1, (parity + i) % 2 == 0
            m[k] &= ~(0xAA if left else 0x55) & 0xFF
            d[k] |= mode2_bits(c, left)
        masks += m
        data += d
    return wb, masks, data


def host_files(sprites: list[Sprite], address: int = LOAD_ADDRESS) -> list[bytes]:
    """The host's sprite files, one a sideways RAM bank (BANKS, from 4), each loaded at
    address: the table, then the variants' masks and data, a variant's two in one bank."""
    assert 2 * len(sprites) <= 256      # the host's variant number is a byte
    table = bytearray()
    files = [bytearray(8 * 2 * len(sprites))]
    for sp in sprites:
        for parity in (0, 1):
            wb, masks, data = variant(sp, parity)
            assert len(masks) <= 256  # the host indexes a variant's bytes with X,
            assert wb <= 32           # and a row's with Y, 8 a byte
            if len(files[-1]) + 2 * len(masks) > BANK_BYTES:
                files.append(bytearray())
            assert len(files) <= len(BANKS), "the sprites overflow sideways RAM"
            at = address + len(files[-1])
            files[-1] += bytes(masks) + bytes(data)
            table += bytes([at & 255, at >> 8, (at + len(masks)) & 255, (at + len(masks)) >> 8, wb, sp.h,
                            BANKS[len(files) - 1], 0])
    files[0][:len(table)] = table
    return [bytes(f) for f in files]


def place(sp: Sprite, x: int, y: int) -> tuple[int, int] | None:
    """The sprite's top-left pixel with its anchor at (x, y); None unless it is wholly
    on the screen, below the scanner."""
    left, top = x - sp.ax, y - sp.ay
    if left < 0 or left + sp.w > W or top < PLAYFIELD_TOP or top + sp.h > H:
        return None
    return left, top


def ship_sprite(g, s, pose: dict, sprites: list[Sprite]) -> tuple[int, int, int] | None:
    """The ship's sprite: (left, top, sprite number), or None if not wholly on screen.

    As the prototype: the ship's point (its altitude along u) projected; the view by the
    camera's elevation above the ship (flight_ref.view_step); level, climbing or diving
    by its climb rate (a quarter of the maximum either way; level when landed:
    flight_ref.ship_pitch); the rotation the nearest of the five to its bank (30 degrees
    at full bank; its radial is straight up the screen, the camera's yaw being its
    heading).
    """
    from . import flight_ref as F
    u = F.hi(s.u)
    alt = s.alt >> 4
    p = [m16(c, alt) >> 14 for c in u]
    d = [a - b for a, b in zip(p, pose["eye"])]
    cam = [(m16(d[0], row[0]) + m16(d[1], row[1]) + m16(d[2], row[2])) >> 14 for row in pose["basis"]]
    if cam[2] <= 0:
        return None
    x16, y16, _ = project_point(g, cam)
    kind = (0, 1, 2)[F.ship_pitch(s)]                   # level (or landed), climbing, diving
    rot = min(4, max(0, 2 - ((2 * s.bank + (1 << 13)) >> 14)))
    n = (F.view_step(s) * PITCHES + kind) * ROTATIONS + rot
    at = place(sprites[n], (x16 + 8) >> 4, (y16 + 8) >> 4)
    return None if at is None else (at[0], at[1], n)


def reticle_sprite(g, s, pose: dict, sprites: list[Sprite]) -> tuple[int, int, int] | None:
    """The aiming reticle (a trial): where the laser would end, unstopped: LASER_LEN along the
    nose from the ship (game_ref.fire_laser's start and direction), projected; (left, top,
    number), or None unless wholly on the screen below the scanner. Unhidden."""
    from . import flight_ref as F
    from . import game_ref as GR
    u, h, alt = F.hi(s.u), F.hi(s.h), s.alt >> 4
    cos14, sin14 = GR.beam_tilt(s)
    p = [(m16(uc, alt) >> 14) + (m16((m16(hc, cos14) + m16(uc, sin14)) >> 14, GR.LASER_LEN) >> 14)
         for uc, hc in zip(u, h)]
    d = [a - b for a, b in zip(p, pose["eye"])]
    cam = [(m16(d[0], row[0]) + m16(d[1], row[1]) + m16(d[2], row[2])) >> 14 for row in pose["basis"]]
    if cam[2] <= 0:
        return None
    x16, y16, _ = project_point(g, cam)
    at = place(sprites[RETICLE_SPRITE], (x16 + 8) >> 4, (y16 + 8) >> 4)
    return None if at is None else (at[0], at[1], RETICLE_SPRITE)


def draw(pixels: dict, sp: Sprite, left: int, top: int) -> None:
    """The sprite over a pixel map {(x, y): colour}, as the host draws it."""
    for j, row in enumerate(sp.px):
        for i, c in enumerate(row):
            if c:
                pixels[(left + i, top + j)] = 0 if c == 8 else c




def _GR():
    from . import game_ref
    return game_ref


def write_asm_tables(dirpath, sprites: list[Sprite] | None = None) -> None:
    """sprite-tables.s for arm/sprite.s (and arm/humans.s): each sprite's anchor and size,
    and the ship's climb thresholds, so the two agree."""
    from . import flight_ref as F
    sprites = sprites or game_sprites()
    lines = ["@ Generated by phgame.sprites.write_asm_tables: do not edit.",
             f"        .equ    SHIP_CLIMBING, {F.MAX_CLIMB // 4}",
             f"        .equ    SHIP_DIVING, {F.MAX_DESCENT // 4}",
             f"        .equ    SHIP_FL_LANDED, {F.BLOCK['LANDED']}",
             f"        .equ    SHIP_FL_VIEW, {F.BLOCK['VIEW']}",
             f"        .equ    RETICLE_SPRITE, {RETICLE_SPRITE}",
             f"        .equ    SHIP_FL_AIM, {F.BLOCK['AIM']}",
             f"        .equ    LASER_COS, {_GR().LASER_COS}",
             f"        .equ    LASER_SIN, {_GR().LASER_SIN}",
             f"        .equ    LASER_LEN, {_GR().LASER_LEN}",
             f"        .equ    LASER_BIAS, {_GR().LASER_BIAS}",
             "        .global sprite_sizes",
             "sprite_sizes:                           @ ax, ay, w, h a sprite (game_sprites)",
             "ship_sprite_sizes:"]
    lines += [f"        .word   {sp.ax}, {sp.ay}, {sp.w}, {sp.h}" for sp in sprites]
    Path(dirpath).mkdir(parents=True, exist_ok=True)
    (Path(dirpath) / "sprite-tables.s").write_text("\n".join(lines) + "\n")
