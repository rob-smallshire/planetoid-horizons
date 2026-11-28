"""The scanner and HUD (rows 0-31), as lines, in integers, exactly as the ARM makes them
(arm/hud.s).

As the prototype (docs/gameplay.md, game.js drawHud), but drawn as lines in the frame's line
list (the host draws them with the terrain's, colour by colour after markers):

* a blue rule across row 31; the scanner's ellipse (16 segments) about (80, 15), half-axes
  26.25 and 13: a stereographic disc of the ship's hemisphere, forward up;
* contacts as height sticks (16 pixels a radius above 1 R, cut at row 0; the prototype:
  32 pixels, and a pixel at the top, under a HUD twice as tall), by colour and each colour far to near (the prototype: all far to near): the
  motherships present (magenta), raiders (green; blinking yellow while carrying), the foes
  (bombers magenta, pods and swarmers red, baiters green: the prototype's), humans not taken
  (yellow), and the ship (white, at the centre), with its foot;
  a contact at p is at (-p . left, p . h) / (|p| + p . u) (tan(theta / 2) along its bearing);
* the altimeter at column 152 (the right: the ship's state) (0.95-1.70 R over rows 28-4), its ticks, the terrain beneath
  the ship (red), the ship's marker (white; blinking red under 0.02 R of clearance); with the
  planetoid gone, its space scale (the shell the ship flies in, 0.02 R beyond it each way: a
  tick every 0.1 R, the shell's floor and top long, the motherships' height magenta:
  space_row), and no terrain or warning;
* at the left, the game's state: the score (six yellow digits), lives (white marks), humans
  left (H and two digits, green), the level (L and two digits, cyan: issue #10); at the right, the ship's: the altimeter, the speed bar (cyan;
  magenta in reverse; row 28 from SHIP_X) and the smart bombs (magenta marks, rows 21-23); GAME OVER, PLANET LOST (but in the battle in
  space, whose words are sprites: objects_ref.text_sprites).

While the HUD shows, the terrain and the motherships are clipped at row 32 (render_ref's
Geometry.top); H shows and hides it (game_ref.KEY_HUD).
"""

from __future__ import annotations

import math

from . import game_ref as GR
from .render_ref import idiv, m16

S = 8192
A16 = GR.A16
TOP_Y16 = 32 * 16               # the playfield's top, while the HUD shows
BLUE, RED, GREEN, YELLOW, MAGENTA, CYAN, WHITE = 4, 1, 2, 3, 5, 6, 7

CX, CY = 80, 15
RULE = 31                       # the HUD's bottom row
ALT_BOT = 28                    # the altimeter's row at 0.95 R (and 4 at 1.45 R)
STICK = 9                       # a stick's height: (r - S) >> STICK: 16 pixels a radius
AX16 = round(56 / ((4 / 3) * (256 / 160)) * 16)    # 26.25 pixels, in 16ths
BY16 = 13 * 16
ELLIPSE = []
_pts = [(round(CX + 56 / ((4 / 3) * (256 / 160)) * math.cos(2 * math.pi * k / 16)),
         round(CY - 13 * math.sin(2 * math.pi * k / 16))) for k in range(16)]
for _k in range(16):
    ELLIPSE.append((*_pts[_k], *_pts[(_k + 1) % 16]))

ALT_X = 152                     # the altimeter, at the right (the ship's state, that side)
SHIP_X = 124                    # the speed bar's and the smart bombs' left, between the scanner and it
Q95 = round(0.95 * A16)
ALT_TOP = 1.70                  # the scale's top, R (the ceiling, 1.65, and a little)
ALT_MAX = round(ALT_TOP * A16)
ALT_K = round((ALT_BOT - 4) * 4 * 32768 / (ALT_MAX - Q95))  # rows = m16((x16 - Q95) >> 2, ALT_K) >> 15, rounded
ALT_TICKS = 7                   # every 0.1 R from 1.0 (wider) to 1.6
WARN = round(0.02 * A16)

FONT = {
    '0': '111101101101111', '1': '010110010010111', '2': '111001111100111', '3': '111001111001111',
    '4': '101101111001001', '5': '111100111001111', '6': '111100111101111', '7': '111001010010010',
    '8': '111101111101111', '9': '111101111001111', 'A': '010101111101101', 'E': '111100110100111',
    'G': '111100101101111', 'H': '101101111101101', 'L': '100100100100111', 'M': '101111111101101',
    'N': '110101101101101', 'O': '111101101101111', 'P': '111101111100100', 'R': '110101110101101',
    'S': '111100111001111', 'T': '111010010010010', 'V': '101101101101010', ' ': '000000000000000',
    # (the levels' names', issue #17: after the rest, so their glyph numbers are kept)
    'B': '110101111101110', 'C': '111100100100111', 'D': '110101101101110', 'F': '111100110100100',
    'I': '111010010010111', 'U': '101101101101111', 'W': '101101101111101', 'X': '101101010101101',
    'Y': '101101010010010', "'": '010010000000000',
}

# The levels' names (issue #17), then again with Roman numerals (LEARNING TO FLY II, ...), to
# level NAMED (the HUD's two digits)
NAMES = ("LEARNING TO FLY", "THE VISITORS", "DISTANT EARLY WARNING", "STRATOSFEAR", "PROTECT AND SURVIVE",
         "FLYING NIGHTMARE", "GAMES WITHOUT FRONTIERS", "TWO TRIBES", "CATCH ME NOW I'M FALLING",
         "LAND OF CONFUSION", "ALL FALL DOWN", "DON'T GIVE UP", "INTO THE VOID", "ASHES TO ASHES",
         "NO MORE HEROES", "THE FINAL COUNTDOWN")
NAMED = 99
NAME_ROW = 52                   # a blank line beneath the ATTACK WAVE banner (objects_ref.BANNER_ROW,
                                # its 7 rows on the HUD's 8-row lines)
NAME_BYTES = 32                 # arm's h_names: x, its lines (a marker's too), glyph numbers, 255


def roman(n: int) -> str:
    out = ""
    for v, r in ((10, "X"), (9, "IX"), (5, "V"), (4, "IV"), (1, "I")):
        while n >= v:
            out, n = out + r, n - v
    return out


def level_name(level: int) -> str:
    """Level n's name (levels past NAMED are its): the 16 names in turn, from the second time
    round with the round's number in Roman numerals."""
    k = min(max(level, 1), NAMED) - 1
    turn = k // len(NAMES) + 1
    return NAMES[k % len(NAMES)] + (" " + roman(turn) if turn > 1 else "")


def name_x(name: str, level: int) -> int:
    """Its left, centred on the banner above it (the glyphs 4 apart, 3 wide): ATTACK WAVE from
    objects_ref.BANNER_X to its digits' last pixel, BANNER_NUM_X + 4 * digits - 2; the two
    centres agree (a name and a banner each an odd number of pixels wide)."""
    from . import objects_ref as OR
    right = OR.BANNER_NUM_X + 4 * len(str(level)) - 2
    return (OR.BANNER_X + right - (4 * len(name) - 2)) // 2


def name_items(game) -> list:
    """The level's name (issue #17), in the flashing colour (game_ref.FLASH), centred beneath
    the banner while it shows (objects_ref.text_sprites: a level's first BANNER_FRAMES on the
    planetoid), not once the game is over (no lives left); objects_ref.frame_lines adds them
    only if the frame has room for them all."""
    from . import objects_ref as OR
    if game.lives <= 0 or game.gone or game.phase not in (GR.ARRIVE, GR.ATTACK) or game.level_t >= OR.BANNER_FRAMES:
        return []
    name = level_name(game.level)
    return [(GR.FLASH, l) for l in text(name, name_x(name, game.level), NAME_ROW)]


def glyph_runs(ch: str) -> list[tuple[int, int, int, int]]:
    """A glyph as few segments as a greedy cover finds: (x0, y0, x1, y1) within its 3 x 5,
    each a row's or a column's run; the longest that covers most of what is left first."""
    g = FONT[ch]
    on = {(i, j) for j in range(5) for i in range(3) if g[j * 3 + i] == '1'}
    runs = []
    for j in range(5):
        for a in range(3):
            for b in range(a, 3):
                if all((i, j) in on for i in range(a, b + 1)):
                    runs.append((a, j, b, j))
    for i in range(3):
        for a in range(5):
            for b in range(a + 1, 5):
                if all((i, j) in on for j in range(a, b + 1)):
                    runs.append((i, a, i, b))

    def pixels(r):
        return {(i, j) for i in range(r[0], r[2] + 1) for j in range(r[1], r[3] + 1)}
    out, left = [], set(on)
    while left:
        best = max(runs, key=lambda r: (len(pixels(r) & left), -runs.index(r)))
        out.append(best)
        left -= pixels(best)
    return out


GLYPHS = {ch: glyph_runs(ch) for ch in FONT}


def text(s: str, x: int, y: int) -> list:
    out = []
    for ch in s:
        out += [(x + x0, y + y0, x + x1, y + y1) for x0, y0, x1, y1 in GLYPHS[ch]]
        x += 4
    return out


def row_of(x16: int) -> int:
    """The altimeter's row for a height (A16): ALT_BOT at 0.95 R, 4 at ALT_TOP."""
    x16 = min(max(x16, Q95), ALT_MAX)
    return ALT_BOT - ((m16((x16 - Q95) >> 2, ALT_K) + (1 << 14)) >> 15)


def _space_scale():
    from . import flight_ref as F
    from .motherships_ref import MS_RADIUS
    lo, hi = F.SPACE_FLOOR - round(0.02 * A16), F.SPACE_TOP + round(0.02 * A16)
    first = math.ceil(F.SPACE_FLOOR * 10 / A16 - 1e-9)
    ticks = [round(k / 10 * A16) for k in range(first, 100) if k / 10 * A16 <= F.SPACE_TOP + 0.001 * A16]
    return lo, hi, ticks, [F.SPACE_FLOOR, F.SPACE_TOP], MS_RADIUS * 16


# In space the scale is the shell's (the prototype's: SPACE.floor - 0.02 to SPACE.top + 0.02 R), a
# tick every 0.1 R, its floor and top long, the motherships' height (MS_TICK) magenta
SPACE_LO, SPACE_HI, SPACE_TICKS, SPACE_LONG, MS_TICK = _space_scale()
SPACE_K = round((ALT_BOT - 4) * 16 * (1 << 17) / (SPACE_HI - SPACE_LO))  # rows = m16(x >> 4, SPACE_K) >> 17


def space_row(x16: int) -> int:
    """The altimeter's row in space: ALT_BOT at SPACE_LO, 4 at SPACE_HI."""
    x16 = min(max(x16, SPACE_LO), SPACE_HI)
    return ALT_BOT - ((m16((x16 - SPACE_LO) >> 4, SPACE_K) + (1 << 16)) >> 17)


def digits(n: int, k: int) -> str:
    return str(n % 10 ** k).rjust(k, '0')


def contact(ship, p, colour: int):
    """A contact at p (world units) -> (its y16, its stick and flag lines, colour), or None
    if beyond the ship's hemisphere."""
    from . import flight_ref as F
    u = F.hi(ship.u)
    h = F.hi(ship.h)
    left = ((u[1] * h[2] - u[2] * h[1]) >> 14, (u[2] * h[0] - u[0] * h[2]) >> 14, (u[0] * h[1] - u[1] * h[0]) >> 14)
    pu = GR.dot28(p, u) >> 14
    if pu < 0:
        return None
    r = GR.isqrt(GR.dot28(p, p))
    den = r + pu
    sh = 14
    if den > 32767:                                 # (in space, far out: all halved, for the divide)
        den, sh = den >> 1, 15
    x16 = CX * 16 + idiv(m16(-(GR.dot28(p, left) >> sh), AX16), den, 15)
    y16 = CY * 16 - idiv(m16(GR.dot28(p, h) >> sh, BY16), den, 15)
    return y16, x16, (r - S) >> STICK, colour


SMART_SHOWN = 8                                     # the smart bombs marked, at most (clear of the scale)
RANKS = (MAGENTA, RED, GREEN, YELLOW, WHITE)      # the contacts' colours in drawing order
FOE_COLOURS = {GR.BOMBER: MAGENTA, GR.POD: RED, GR.SWARMER: RED, GR.BAITER: GREEN}


def stick(y16: int, x16: int, hgt: int) -> tuple:
    """A contact's stick, from where it is up its height, cut at row 0."""
    x, y = (x16 + 8) >> 4, (y16 + 8) >> 4
    return x, y, x, max(y - hgt, 0)


def hud_items(game, ship, ground: int, ms_centres: list | None = None) -> list:
    """The HUD's lines in order, (colour, line). (ms_centres: unused, the game's own now.) In
    space (the planetoid gone) the altimeter's space scale (space_lines), with no terrain beneath
    the ship and no warning."""
    from . import flight_ref as F
    if game.gone:
        items = [(BLUE, l) for l in static_lines(True)]
        items.append((MAGENTA, (ALT_X - 2, space_row(MS_TICK), ALT_X - 1, space_row(MS_TICK))))
        yc, warn = space_row(ship.alt), False
    else:
        items = [(BLUE, l) for l in static_lines()]
        items.append((RED, (ALT_X + 1, row_of(ground * 16), ALT_X + 1, ALT_BOT)))
        yc = row_of(ship.alt)
        warn = ship.alt - ground * 16 < WARN and GR.flying(game) and (game.frame >> 1) & 1
    c = RED if warn else WHITE
    items += [(c, l) for l in ((ALT_X + 2, yc, ALT_X + 3, yc), (ALT_X + 3, yc - 1, ALT_X + 3, yc + 1),
                               (ALT_X + 4, yc - 2, ALT_X + 4, yc - 2), (ALT_X + 4, yc + 2, ALT_X + 4, yc + 2))]
    contacts = []                                   # far to near: by y16, stably
    for m, p in enumerate(game.ms_centre):
        if game.present[m]:
            contacts.append(contact(ship, p, MAGENTA))
    for r in game.raiders:
        if r.state != GR.FREE:
            blink = r.carrying >= 0 and (game.frame >> 1) & 1
            contacts.append(contact(ship, GR.position(r), YELLOW if blink else GREEN))
    for f in game.foes:
        if f[0] != GR.FREE_FOE:
            contacts.append(contact(ship, GR.foe_position(f), FOE_COLOURS[f[0]]))
    for i, st in enumerate(game.humans):
        if st in (GR.GROUND, GR.MOVED, GR.FALLING, GR.TRACTOR):
            contacts.append(contact(ship, GR.human_point(game, i), YELLOW))
    if GR.flying(game):
        contacts.append((CY * 16, CX * 16, (ship.alt - A16) >> (STICK + 4), WHITE))
    contacts = [c for c in contacts if c is not None]
    for colour in RANKS:                            # by colour, each far to near (stably)
        for y16, x16, hgt, _ in sorted((c for c in contacts if c[3] == colour), key=lambda c: c[0]):
            items.append((colour, stick(y16, x16, hgt)))
    items.append((WHITE, (CX - 1, CY, CX + 1, CY)))
    items += [(YELLOW, l) for l in text(digits(game.score, 6), 4, 4)]
    for i in range(max(0, game.lives)):
        x = 6 + 6 * i
        items += [(WHITE, (x, 13, x, 13)), (WHITE, (x - 1, 14, x + 1, 14))]
    left = sum(1 for st in game.humans if st != GR.LOST)
    items += [(GREEN, l) for l in text('H' + digits(left, 2), 4, 20)]
    items += [(CYAN, l) for l in text('L' + digits(game.level, 2), 20, 20)]     # the level (issue #10)
    for i in range(min(game.bombs, SMART_SHOWN)):  # the smart bombs: a magenta mark each, right
        x = SHIP_X + 3 * i
        items.append((MAGENTA, (x, 21, x, 23)))
    sb = (m16(abs(ship.speed), SPEED_K) + (1 << 14)) >> 15
    if sb > 0:
        items.append((MAGENTA if ship.speed < 0 else CYAN, (SHIP_X, 28, SHIP_X - 1 + sb, 28)))
    if game.lives == 0 and game.dead == 0:
        items += [(WHITE, l) for l in text('GAME OVER', 62, 140)]
    elif left == 0 and game.phase not in (GR.SPACE, GR.WON):
        items += [(RED, l) for l in text('PLANET LOST', 58, 140)]
    return items


def _speed_k() -> int:
    from . import flight_ref as F
    return round(20 * 32768 / F.MAX_SPEED)


SPEED_K = _speed_k()                                # bar pixels = |speed| SPEED_K >> 15, rounded


def marked_items(items: list) -> list:
    """(colour, line) items as lines with a colour marker wherever the colour changes (the
    first always)."""
    out, colour = [], None
    for c, l in items:
        if c != colour:
            out.append((255, c, 0, 0))
            colour = c
        out.append(l)
    return out


def static_lines(space: bool = False) -> list:
    """The HUD's blue lines that never change: the rule, the ellipse, the altimeter's scale
    and ticks (the first of hud_items, in order); in space, its space scale's."""
    out = [(0, RULE, 159, RULE)] + ELLIPSE + [(ALT_X, 4, ALT_X, ALT_BOT)]
    if space:
        out += [(ALT_X - 1, y, ALT_X - 1, y) for y in map(space_row, SPACE_TICKS)]
        for y in map(space_row, SPACE_LONG):
            out += [(ALT_X - 2, y, ALT_X - 1, y), (ALT_X + 1, y, ALT_X + 2, y)]
        return out
    for k in range(ALT_TICKS):
        y = row_of(round((1.0 + 0.1 * k) * A16))
        out.append((ALT_X - 2 if k == 0 else ALT_X - 1, y, ALT_X - 1, y))
        if k == 0:
            out.append((ALT_X + 1, y, ALT_X + 2, y))
    return out


CHARS = list(FONT)                                  # glyph numbers: '0'-'9' first


def write_asm_tables(dirpath, ms_centres: list) -> None:
    """hud-tables.s for arm/hud.s."""
    from pathlib import Path
    pack = lambda l: l[0] | l[1] << 8 | l[2] << 16 | l[3] << 24
    lines = ["@ Generated by phgame.hud_ref.write_asm_tables: do not edit.",
             f"        .equ    AX16, {AX16}",
             f"        .equ    BY16, {BY16}",
             f"        .equ    Q95, {Q95}",
             f"        .equ    ALT_MAX, {ALT_MAX}",
             f"        .equ    WARN, {WARN}",
             f"        .equ    SPEED_K, {SPEED_K}",
             f"        .equ    NSTATIC, {len(static_lines())}",
             f"        .equ    NSTATIC_SPACE, {len(static_lines(True))}",
             f"        .equ    MS_TICK_ROW, {space_row(MS_TICK)}",
             f"        .equ    SPACE_LO, {SPACE_LO}",
             f"        .equ    SPACE_HI, {SPACE_HI}",
             f"        .equ    SPACE_K, {SPACE_K}",
             f"        .equ    ALT_X, {ALT_X}",
             f"        .equ    SHIP_X, {SHIP_X}",
             f"        .equ    CX, {CX}",
             f"        .equ    CY, {CY}",
             f"        .equ    ALT_BOT, {ALT_BOT}",
             f"        .equ    ALT_K, {ALT_K}",
             f"        .equ    STICK, {STICK}",
             f"        .equ    TOP_Y16, {TOP_Y16}",
             f"        .equ    GLYPH_H, {CHARS.index('H')}",
             f"        .equ    GLYPH_L, {CHARS.index('L')}",
             "h_static:"]
    lines += [f"        .word   {pack(l)}" for l in static_lines()]
    lines.append("h_static_space:")
    lines += [f"        .word   {pack(l)}" for l in static_lines(True)]
    lines.append("h_glyphs:                               @ each 24 bytes: count, then (x0 y0 x1 y1) each")
    for ch in CHARS:
        segs = GLYPHS[ch]
        b = [len(segs)] + [v for s in segs for v in s]
        b += [0] * (24 - len(b))
        lines.append("        .byte   " + ", ".join(str(v) for v in b))
    lines += [f"        .equ    {k}, {v}" for k, v in dict(NAMED=NAMED, NAME_ROW=NAME_ROW, NAME_COLOUR=GR.FLASH, NAME_BYTES=NAME_BYTES).items()]
    lines.append(f"h_names:                                @ each {NAME_BYTES} bytes: x, lines (a marker too), glyphs, 255")
    for level in range(1, NAMED + 1):
        name = level_name(level)
        b = [name_x(name, level), 1 + sum(len(GLYPHS[c]) for c in name)] + [CHARS.index(c) for c in name] + [255]
        assert len(b) <= NAME_BYTES and b[1] < 256
        lines.append("        .byte   " + ", ".join(str(v) for v in b + [0] * (NAME_BYTES - len(b))))
    for name, msg in (("h_over", "GAME OVER"), ("h_lost", "PLANET LOST")):
        lines.append(f"{name}:")
        lines.append("        .byte   " + ", ".join(str(CHARS.index(c)) for c in msg) + ", 255")
    lines.append("        .align  2")
    lines.append("h_ships:                                @ the motherships' centres (world units)")
    lines += [f"        .word   {p[0]}, {p[1]}, {p[2]}" for p in ms_centres]
    from . import objects_ref as OR
    from . import sprites as SP
    lines += [f"        .equ    {k}, {v}" for k, v in dict(
        TALLY_ROW=OR.TALLY_ROW, BONUS_ROW=OR.BONUS_ROW, LEVEL_X=OR.LEVEL_X, BONUS_X=OR.BONUS_X, MAN_X=OR.MAN_X,
        MAN_Y=OR.MAN_Y, MAN_DX=OR.MAN_DX, MAN_DY=OR.MAN_DY, MAN_ROW=OR.MAN_ROW, TALLY_DIGITS=SP.TALLY_DIGITS,
        SMART_SHOWN=SMART_SHOWN, TALLY_MAN=SP.TALLY_MAN, TEXT_FIRST=SP.TEXT_FIRST, TEXT0_X=SP.TEXT_AT[0][0], TEXT0_Y=SP.TEXT_AT[0][1],
        TEXT1_X=SP.TEXT_AT[1][0], TEXT1_Y=SP.TEXT_AT[1][1], TEXT2_X=SP.TEXT_AT[2][0], TEXT2_Y=SP.TEXT_AT[2][1],
        DESTROY_FRAMES=GR.DESTROY_FRAMES, TRACTOR_HI=_flight().SPACE_TOP - GR.TRACTOR_EDGE,
        TRACTOR_LO=_flight().SPACE_FLOOR + GR.TRACTOR_EDGE, MAX_SPRITES=SP.MAX_SPRITES,
        BANNER_FRAMES=OR.BANNER_FRAMES, BANNER_X=OR.BANNER_X, BANNER_NUM_X=OR.BANNER_NUM_X,
        BANNER_ROW=OR.BANNER_ROW, TALLY_FIRST=SP.TALLY_FIRST).items()]
    lines.append("t_words:                                @ the tally's words: sprite, x, y (objects_ref.tally_sprites)")
    lines += [f"        .word   {SP.TALLY_FIRST + k}, {x}, {y}"
              for k, (x, y) in enumerate(zip(OR.TALLY_X, (OR.TALLY_ROW, OR.TALLY_ROW, OR.BONUS_ROW)))]
    Path(dirpath).mkdir(parents=True, exist_ok=True)
    (Path(dirpath) / "hud-tables.s").write_text("\n".join(lines) + "\n")


def _flight():
    from . import flight_ref
    return flight_ref


def ms_centres(ships: list) -> list:
    """The motherships' centres (world units), from motherships_ref's octahedra."""
    return [tuple((a + b) // 2 for a, b in zip(ms.verts[0], ms.verts[1])) for ms in ships]
