"""A MODE 2 game-screen simulation: terrain, sprites and the scanner.

What the BBC would show, frame by frame, along one great-circle orbit:

* terrain lines as the agreed ARM hidden-line method draws them
  (``hlr`` "horizon-owner", including its small errors), in red at MODE 2's
  160x256 wide pixels;
* sprites for the ship, raiders, motherships and humans: original designs
  (not copies of Acornsoft's), pre-scaled to a few size steps and
  pre-rotated to five angles so they stand normal to the planetoid's gravity,
  drawn whole or not at all, depending on whether their anchor point is
  visible (the whole-sprite occlusion test of docs/runtime/game-budget.md);
* the scanner: a player-centred stereographic projection of the hemisphere
  around the ship, forward up, in the reserved band at the top of the
  screen above a blue line. Contacts on the far hemisphere are not shown.
"""

from __future__ import annotations

import math
from functools import lru_cache
from pathlib import Path

import numpy as np

from .budget import Camera, _look_at, _ray_occluded, write_ppm
from .flight import Pose, camera_poses
from .hlr import evaluate
from .objects import BBC, SIZES, Placed, attack_objects, player_ship, scatter_objects
from .rng import Rng
from .sampling import tangent_frame
from .validate import Brep

H = 256
NDC_ASPECT = 320 / 256  # the camera's projection (as in budget.py)


class ScreenMode:
    """A screen mode and palette. ``colours`` maps each logical colour to one
    physical colour, or to a pair drawn as a checkerboard dither (baked into
    pre-rendered sprites, so free at runtime)."""

    def __init__(self, name, width, native, colours, note=""):
        self.name, self.width, self.native, self.colours, self.note = name, width, native, colours, note
        self.pixel_aspect = (4 / 3) * (H / width)  # pixel width in row heights on a 4:3 display

    def rgb(self, logical: str, i: int, j: int, light_on: bool = True) -> np.ndarray:
        if logical == "light" and not light_on:
            return C["black"]
        c = self.colours[logical]
        if isinstance(c, tuple):
            c = c[(i + j) & 1]
        return C[c]

    def solid(self, logical: str) -> np.ndarray:
        c = self.colours[logical]
        return C[c[0] if isinstance(c, tuple) else c]


_ALL = ("red", "green", "blue", "yellow", "magenta", "cyan", "white")
MODES = {
    "mode2": ScreenMode("MODE 2", 160, _ALL, {**{c: c for c in _ALL}, "terrain": "red", "scanner": "blue",
                                               "light": "red"}),
    "mode1-rgbk": ScreenMode("MODE 1, RGBK", 320, ("red", "green", "blue"), {
        "red": "red", "green": "green", "blue": "blue",
        "yellow": ("red", "green"), "magenta": ("red", "blue"), "cyan": ("green", "blue"),
        "white": ("red", "green"), "terrain": "red", "scanner": "blue", "light": "red"},
        "white is approximated by a red/green dither"),
    "mode1-cmyk": ScreenMode("MODE 1, CMYK", 320, ("cyan", "magenta", "yellow"), {
        "cyan": "cyan", "magenta": "magenta", "yellow": "yellow",
        "red": ("yellow", "magenta"), "green": ("cyan", "yellow"), "blue": ("cyan", "magenta"),
        "white": "yellow", "terrain": "magenta", "scanner": ("cyan", "magenta"), "light": ("yellow", "magenta")},
        "terrain in native magenta (a dithered single-pixel line would shimmer); white shown as yellow"),
}
SCANNER_ROWS = 64  # reserved band at the top
ROTATIONS_DEG = (-30.0, -15.0, 0.0, 15.0, 30.0)
# Raider steps: Acornsoft Planetoid's lander (8 rows) at 1/2, 3/4, 1, 1 1/2, 2 and 2 1/2 times
# its size; 1 1/2 (11 MODE 2 pixels wide) is the ship's width, the larger ones for raiders
# nearer the camera than the ship.
SIZE_STEPS = {"raider": (4, 6, 8, 12, 16, 20), "mothership": (8, 12, 17, 24), "human": (4, 6, 8), "ship": (10,),
              "ship-up": (12,), "ship-down": (12,)}
SIZE_SCALE = {"mothership": 1.6}
SHIP_BANK_LEAN_DEG = 30.0  # on-screen lean of the ship sprite at full bank  # sprites may be drawn larger than the objects' nominal sizes

C = {k: np.array(v, np.uint8) for k, v in BBC.items()}


# ---------------------------------------------------------------------------
# Sprite designs: functions of (x, y) in units of the sprite's height, y up.
# ---------------------------------------------------------------------------


# Pixel-art designs on a square physical grid (one cell = one row height). They
# are sampled through the size step and rotation, so they work at every size.
# Keys: G green, Y yellow, M magenta, B blue, C cyan, W white, R light
# (a logical colour whose palette entry pulses: free on the BBC via VDU 19).

# Acornsoft Planetoid's lander (e00.asm imgLander, MODE 2 pixels, column-major there; its
# logical colours 10 and 11, green and yellow; 7 of its 8 columns drawn, so 7 here, centred):
# the raider, scaled and rotated by rotsprite.
LANDER_ART = [
    "..YYY..",
    ".YYYYY.",
    "GG.G.GG",
    "GG.G.GG",
    ".GGGGG.",
    "..YGY..",
    ".G.G.G.",
    "G..G..G",
]


MOTHERSHIP_ART = [
    "MMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMMM",
    "BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB",
    ".BBBMBBBBBMBBBBBMBBBBBMBBBBBMBBBBBMBBBBBMBBBBBB.",
    "..BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB..",
    "...BBBRRBBBBRRBBBBRRBBBBRRBBBBRRBBBBRRBBBBRRB...",
    "....BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB....",
    ".....MMBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBMM.....",
    "......BBBBBMBBBBBBBBBBBBBBBBBBBBBBBBMBBBBB......",
    "..M.....BBBBBBBBBBBBBBBBBBBBBBBBBBBBBBBB.....M..",
    "..M.......BBBBBBBBBBBBRRRRBBBBBBBBBBBB.......M..",
    "..M.........BBBBBBBBBBBBBBBBBBBBBBBB.........M..",
    "..M..M........BBBBBBBBBBBBBBBBBBBB........M..M..",
    ".....M..........BBBBBBBBBBBBBBBB..........M.....",
    ".....M............MMBBBBBBBBMM............M.....",
    "....................BBBBBBBB....................",
    "......................CCCC......................",
    ".....................CCCCCC.....................",
    "......................CCCC......................",
    ".......................CC.......................",
]

_ART_COLOURS = {"G": "green", "Y": "yellow", "M": "magenta", "B": "blue", "C": "cyan", "W": "white", "R": "light"}


def _art(rows):
    nrows, ncols = len(rows), len(rows[0])

    def fn(x, y):
        c = int(math.floor(x * nrows + ncols / 2))
        r = int(math.floor((0.5 - y) * nrows))
        if 0 <= r < nrows and 0 <= c < ncols:
            return _ART_COLOURS.get(rows[r][c])
        return None

    return fn, ncols / nrows


def _human(x, y):
    # Inverted L: a stalk with a short arm at the top.
    if abs(x) <= 0.14 and -0.5 <= y <= 0.5:
        return "green" if y > 0.2 else "yellow" if y > -0.15 else "magenta"
    if 0.28 <= y <= 0.5 and 0.0 <= x <= 0.42:
        return "green"
    return None


def _ship(x, y):
    # Seen from behind: an arrowhead pointing up the screen, exhaust at its base.
    if -0.5 <= y <= 0.5 and abs(x) <= 1.1 * (0.5 - y):
        if y < -0.32 and abs(x) < 0.3:
            return "magenta"
        return "white"
    return None


def _ship_up(x, y):
    # Nose up: a taller arrowhead, with the magenta belly showing below.
    if -0.5 <= y <= 0.5 and abs(x) <= 0.95 * (0.5 - y):
        if y < -0.05 and abs(x) < 0.95 * (0.5 - y) - 0.12:
            return "magenta"
        return "white"
    return None


def _ship_down(x, y):
    # Nose down: a flatter arrowhead seen more from above, canopy showing.
    if -0.32 <= y <= 0.32 and abs(x) <= 1.6 * (0.32 - y):
        if abs(x) < 0.18 and 0.0 < y < 0.16:
            return "cyan"
        if y < -0.24 and abs(x) < 0.25:
            return "magenta"
        return "white"
    return None


def scale2x(rows: list[str]) -> list[str]:
    """Scale2x (EPX): each pixel 2 x 2, a corner taking the colour of the two neighbours meeting
    there when they agree (and the other two differ): diagonals stay diagonals, no new colours."""
    h, w = len(rows), len(rows[0])

    def at(j, i):
        return rows[min(max(j, 0), h - 1)][min(max(i, 0), w - 1)]

    out = [[""] * (2 * w) for _ in range(2 * h)]
    for j in range(h):
        for i in range(w):
            p, b, d, f, hh = at(j, i), at(j - 1, i), at(j, i - 1), at(j, i + 1), at(j + 1, i)
            e = [p, p, p, p]
            if b != hh and d != f:
                e = [d if d == b else p, f if b == f else p, d if d == hh else p, f if hh == f else p]
            out[2 * j][2 * i], out[2 * j][2 * i + 1], out[2 * j + 1][2 * i], out[2 * j + 1][2 * i + 1] = e
    return ["".join(r) for r in out]


ROTSPRITE_SCALE2X = 3       # Scale2x applied three times: 8 times the size
ROTSPRITE_SAMPLES = 6       # a target pixel sampled 6 x 6
ROTSPRITE_COVER = 0.45      # opaque if this much of it is covered (else none): thin legs kept


@lru_cache(maxsize=None)
def rotsprite(art: tuple, height: int, theta_deg: float, pixel_aspect: float,
              out_aspect: float | None = None) -> list[str]:
    """Pixel art in MODE 2 pixels (rows of colour keys, '.' none) at ``height`` rows, leaning
    theta (positive: the top right), RotSprite's way: each pixel made two square cells (a
    MODE 2 pixel is about two rows wide), Scale2x three times, rotated, then sampled back to
    the screen's pixels, each its most common colour (ties to the middle's) where enough of it is covered. The
    result has even or odd sides as the art scaled has, so it centres; upright at its own
    height it is the art. (out_aspect: the screen's pixels' aspect, if not the art's: MODE 1's
    for MODE 2 art, twice as fine across.)"""
    sh, sw = len(art), len(art[0])
    big = ["".join(c + c for c in row) for row in art]
    for _ in range(ROTSPRITE_SCALE2X):
        big = scale2x(big)
    gh, gw = len(big), len(big[0])
    k, a = height / sh, pixel_aspect
    o = out_aspect or a
    th = math.radians(theta_deg)
    c, s = math.cos(th), math.sin(th)
    pw, ph = sw * a * k, sh * k
    cols = math.ceil((abs(pw * c) + abs(ph * s)) / o)
    rows = math.ceil(abs(pw * s) + abs(ph * c))
    cols += (cols - round(sw * a * k / o)) % 2
    rows += (rows - round(sh * k)) % 2
    n = ROTSPRITE_SAMPLES

    def cell(g, size):          # the cell at g, a point on a boundary taken outwards: mirror-symmetric
        return int(g) if g < size / 2 else size - 1 - int(size - g)

    out = []
    for j in range(rows):
        line = ""
        for i in range(cols):
            count = {}
            for v in range(n):
                for u in range(n):
                    x, y = (i + (u + 0.5) / n - cols / 2) * o, rows / 2 - (j + (v + 0.5) / n)
                    xs, ys = c * x - s * y, s * x + c * y       # back into the upright art
                    gx = round((xs / (a * k) + sw / 2) * gw / sw, 9)     # (rounded: mirror points alike)
                    gy = round((sh / 2 - ys / k) * gh / sh, 9)
                    if 0 < gy < gh and 0 < gx < gw and big[cell(gy, gh)][cell(gx, gw)] != ".":
                        ch = big[cell(gy, gh)][cell(gx, gw)]          # (ties to the samples nearer the middle:
                        r2 = ((u + 0.5) / n - 0.5) ** 2 + ((v + 0.5) / n - 0.5) ** 2   # symmetric)
                        count[ch] = count.get(ch, 0) + 1 + 1e-3 * (0.5 - r2)
            line += max(count, key=count.get) if sum(count.values()) >= ROTSPRITE_COVER * n * n else "."
        out.append(line)
    return out


# Acornsoft Planetoid's bomber (e00.asm imgBomber, MODE 2 pixels in its logical colours: 1-3
# its rotating ones, d magenta), in its three size steps (half, its own, double: the
# prototype's PSTEPS), leaning by rotsprite; the keys kept, for the game to colour as
# Planetoid's. Upright it is the game's own plain scaling (sprites.foe_step_image): none here.
BOMBER_ART = (".ddddd", "11111d", "12221d", "12321d", "12321d", "12221d", "11111.", "11111.")
FOE_STEPS = (0.5, 1, 2)


def foe_set() -> dict:
    """The leaning foes: per kind, per size step, per rotation (ROTATIONS_DEG) its rows of
    logical colour keys, the upright None."""
    a = MODES["mode2"].pixel_aspect
    return {"bomber": [[None if d == 0 else rotsprite(BOMBER_ART, round(len(BOMBER_ART) * k), d, a)
                        for d in ROTATIONS_DEG] for k in FOE_STEPS]}


TITLE_RAIDER_HEIGHT, TITLE_RAIDER_EVERY = 8, 15     # the title's raiders: 8 rows, every 15 degrees


def title_raiders() -> dict:
    """The title's raiders (game/src/phgame/title.py): the lander at TITLE_RAIDER_HEIGHT rows,
    leaning every TITLE_RAIDER_EVERY degrees the whole way round (positive: the top right), by
    rotsprite from its MODE 2 pixels onto MODE 1's (the title's: twice as fine across)."""
    a, o = MODES["mode2"].pixel_aspect, MODES["mode1-rgbk"].pixel_aspect
    return {"height": TITLE_RAIDER_HEIGHT, "every_deg": TITLE_RAIDER_EVERY,
            "rows": [rotsprite(tuple(LANDER_ART), TITLE_RAIDER_HEIGHT, float(d), a, o)
                     for d in range(0, 360, TITLE_RAIDER_EVERY)]}


DESIGNS = {"mothership": _art(MOTHERSHIP_ART), "human": (_human, 1.0), "ship": (_ship, 2.3),
           "ship-up": (_ship_up, 2.0), "ship-down": (_ship_down, 2.4)}


@lru_cache(maxsize=None)
def sprite(kind: str, height: int, rot_index: int, mode_key: str = "mode2",
           light_on: bool = True) -> tuple[np.ndarray, np.ndarray, int, int]:
    """A pre-rendered sprite: RGB, mask, and the anchor pixel (column, row).
    Anchor is the centre, except for humans (their feet)."""
    mode = MODES[mode_key]
    PIXEL_ASPECT = mode.pixel_aspect
    if kind == "raider":
        px = rotsprite(tuple(LANDER_ART), height, ROTATIONS_DEG[rot_index], MODES["mode2"].pixel_aspect)
        rows, cols = len(px), len(px[0])
        img = np.zeros((rows, cols, 3), np.uint8)
        mask = np.zeros((rows, cols), bool)
        for j in range(rows):
            for i in range(cols):
                if px[j][i] != ".":
                    img[j, i], mask[j, i] = mode.rgb(_ART_COLOURS[px[j][i]], i, j, light_on), True
        return img, mask, cols // 2, rows // 2
    fn, width_in_heights = DESIGNS[kind]
    theta = math.radians(ROTATIONS_DEG[rot_index])
    extent = max(height, width_in_heights * height) * 1.2
    cols = int(math.ceil(extent / PIXEL_ASPECT)) | 1
    rows = int(math.ceil(extent)) | 1
    img = np.zeros((rows, cols, 3), np.uint8)
    mask = np.zeros((rows, cols), bool)
    cx, cy = cols // 2, rows // 2
    c, s = math.cos(theta), math.sin(theta)
    for j in range(rows):
        for i in range(cols):
            # pixel centre in physical units (row heights), then sprite units
            px, py = (i - cx) * PIXEL_ASPECT / height, (cy - j) / height
            # rotate back into the upright design (positive theta leans the top right)
            x, y = c * px - s * py, s * px + c * py
            col = fn(x, y)
            if col:
                img[j, i] = mode.rgb(col, i, j, light_on)
                # a light that is "off" is black but still opaque (it hides the terrain)
                mask[j, i] = True
    if kind == "human":
        # anchor at the feet: the lowest masked row of the stalk
        feet_row = int(cy + 0.5 * height * c)
        return img, mask, cx, min(rows - 1, feet_row)
    return img, mask, cx, cy


def blit(frame: np.ndarray, spr, x: float, y: float, top_row: int = 0) -> None:
    img, mask, ax, ay = spr
    W = frame.shape[1]
    x0, y0 = int(round(x)) - ax, int(round(y)) - ay
    rows, cols = mask.shape
    for j in range(rows):
        yy = y0 + j
        if yy < top_row or yy >= H:
            continue
        for i in range(cols):
            xx = x0 + i
            if 0 <= xx < W and mask[j, i]:
                frame[yy, xx] = img[j, i]


def objects_along(brep: Brep, flight: list[Pose], rng: Rng, every_s: float = 7.0, fps: int = 25) -> list[Placed]:
    """Raider clusters, motherships and humans placed ahead of the route, so
    there is something to fly past: one group every ``every_s`` seconds,
    centred where the ship will be about 2 s later."""
    from .objects import human, mothership, octahedron, _surface_point

    R = float(brep.raw["scene"]["reference_radius"])
    model = brep.radial_model()
    out = []
    step = int(every_s * fps)
    for k in range(step // 2, len(flight), step):
        j = min(len(flight) - 1, k + 2 * fps)
        base, h = flight[j].u, flight[j].heading
        side = np.cross(base, h)

        def near(spread):
            d = base + rng.uniform(-spread, spread) * h + rng.uniform(-spread, spread) * side
            return d / np.linalg.norm(d)

        for _ in range(4):
            d = near(0.25)
            f, _ = tangent_frame(d, rng.uniform(0, 2 * math.pi))
            out.append(Placed.place(octahedron(), "raider", rng.uniform(1.12, 1.28) * R * d, f, d, SIZES["raider"] * R))
        for _ in range(3):
            d = near(0.2)
            f, _ = tangent_frame(d, rng.uniform(0, 2 * math.pi))
            out.append(Placed.place(human(), "human", _surface_point(model, d), f, d, SIZES["human"] * R))
        if (k // step) % 2 == 0:
            d = near(0.3)
            f, _ = tangent_frame(d, 0.3)
            out.append(Placed.place(mothership(), "mothership", 1.65 * R * d, f, d, SIZES["mothership"] * R))
    return out


# ---------------------------------------------------------------------------
# Scanner
# ---------------------------------------------------------------------------
#
# Each contact's direction d is mapped to the disc by stereographic projection
# of the hemisphere centred on the ship's radial direction: r = tan(theta/2),
# with theta the angle between d and the ship's direction, so the 90 degree
# boundary is the rim (r = 1); bearing from the ship's left/forward axes.
# The disc is drawn obliquely as an ellipse, and each contact's height above
# the planetoid datum (|p| - R) as a vertical stick, as in Elite's scanner.

SCANNER = {
    "centre_row": 47.0,  # ellipse centre
    "half_width": 56.0,  # rim half-width, in row heights (about twice the old circle)
    "half_height": 13.0,  # rim half-height in rows: the oblique foreshortening
    "rows_per_R": 32.0,  # stick length per unit of height above the datum
}
SCANNER_COLOURS = {"raider": "green", "mothership": "magenta", "human": "yellow"}


def _plot(frame, x, y, colour, top=0, bottom=None):
    bottom = SCANNER_ROWS - 1 if bottom is None else bottom
    xi, yi = int(round(x)), int(round(y))
    if 0 <= xi < frame.shape[1] and top <= yi < bottom:
        frame[yi, xi] = colour


def draw_scanner(frame, mode, objs, centres, up_dir, fwd, R):
    W = frame.shape[1]
    cx, cy = W / 2, SCANNER["centre_row"]
    ax = SCANNER["half_width"] / mode.pixel_aspect  # rim half-width in this mode's pixels
    by = SCANNER["half_height"]
    left = np.cross(up_dir, fwd)
    # rim (r = 1, theta = 90 deg)
    for k in range(1440):
        t = 2 * math.pi * k / 1440
        x, y = cx + ax * math.cos(t), cy - by * math.sin(t)
        _plot(frame, x, y, mode.rgb("scanner", int(round(x)), int(round(y))))
    contacts = []
    for o, c0 in zip(objs, centres):
        d = c0 / np.linalg.norm(c0)
        cos_t = float(d @ up_dir)
        if cos_t < 0:
            continue  # far hemisphere: not shown
        theta = math.acos(min(1.0, cos_t))
        tl, tf = float(d @ left), float(d @ fwd)
        n = math.hypot(tl, tf)
        if n < 1e-12:
            continue
        r = math.tan(theta / 2)
        u, v = -r * tl / n, r * tf / n  # u: right, v: forward
        height = float(np.linalg.norm(c0)) - R
        contacts.append((v, u, height, SCANNER_COLOURS[o.category]))
    for v, u, height, col in sorted(contacts, reverse=True):  # far side first
        x, y = cx + u * ax, cy - v * by
        top = y - height * SCANNER["rows_per_R"]
        step = 1 if top >= y else -1
        for yy in range(int(round(y)), int(round(top)) + step, step):
            _plot(frame, x, yy, mode.solid(col))
        _plot(frame, x + 1, top, mode.solid(col))  # the blip
    # the player's ship at the centre: a small upward chevron
    for dx, dy in ((0, -1), (-1, 0), (1, 0), (0, 0)):
        _plot(frame, cx + dx, cy + dy, mode.solid("white"))


# ---------------------------------------------------------------------------
# Altimeter
# ---------------------------------------------------------------------------
#
# A vertical scale of height above the planetoid's centre, in units of R, to
# the right of the scanner: the datum (R) has a long tick, minor ticks every
# 0.1 R. The red bar is the exact terrain radius under the ship
# (radial_index.RadialIndex); the white chevron is the ship's altitude; the
# red tick on the left is the highest terrain along the current heading over
# the next second. The chevron flashes red when clearance is under 0.02 R.

ALTIMETER = {"x": 0.84, "top_row": 4, "bottom_row": 57, "top": 1.45, "bottom": 0.95, "warn": 0.02, "ahead_s": 1.0}


def draw_altimeter(frame, mode, altitude, terrain, ahead, k):
    W = frame.shape[1]
    a = ALTIMETER
    x0 = int(round(a["x"] * W))
    step = max(1, W // 160)  # one MODE 2 pixel in this mode's pixels

    def row(r):
        t = (r - a["bottom"]) / (a["top"] - a["bottom"])
        return int(round(a["bottom_row"] - t * (a["bottom_row"] - a["top_row"])))

    col = mode.solid("scanner")
    for y in range(a["top_row"], a["bottom_row"] + 1):
        frame[y, x0] = col
    for r in np.arange(1.0, a["top"] + 1e-9, 0.1):
        y = row(r)
        long = abs(r - 1.0) < 1e-9
        for dx in range(-step * (2 if long else 1), 0):
            frame[y, x0 + dx] = col
        if long:
            for dx in range(1, 2 * step + 1):
                frame[y, x0 + dx] = col
    # terrain under the ship: a red bar from the bottom of the scale
    red = mode.solid("red") if "red" in mode.colours else mode.solid("terrain")
    for y in range(row(min(terrain, a["top"])), a["bottom_row"] + 1):
        for dx in range(1, step + 1):
            frame[y, x0 + dx] = red
    # highest terrain ahead: a red tick on the left
    ya = row(min(ahead, a["top"]))
    for dx in range(-3 * step, -step):
        frame[ya, x0 + dx] = red
    # the ship's altitude: a chevron pointing at the scale
    warn = altitude - max(terrain, ahead) < a["warn"]
    ship_col = red if (warn and (k // 4) % 2 == 0) else mode.solid("white")
    ys = row(min(altitude, a["top"]))
    for dy, dx in ((0, 2), (-1, 3), (1, 3), (0, 3), (-2, 4), (2, 4)):
        yy, xx = ys + dy, x0 + dx * step
        if 0 <= yy < SCANNER_ROWS - 1 and 0 <= xx < W:
            frame[yy, xx] = ship_col


# ---------------------------------------------------------------------------
# Simulation
# ---------------------------------------------------------------------------


def _rasterise_runs(frame, runs, colour):
    W = frame.shape[1]
    for a, b in runs:
        x0, y0 = (a[0] + 1) * W / 2, (1 - a[1]) * H / 2
        x1, y1 = (b[0] + 1) * W / 2, (1 - b[1]) * H / 2
        n = int(math.ceil(max(abs(x1 - x0), abs(y1 - y0)))) + 1
        xs = np.clip(np.round(np.linspace(x0, x1, n)).astype(int), 0, W - 1)
        ys = np.clip(np.round(np.linspace(y0, y1, n)).astype(int), 0, H - 1)
        frame[ys, xs] = colour


def _ellipse(frame, cx, cy, r_rows, mode, logical, top=0, bottom=H):
    W = frame.shape[1]
    for k in range(1440):
        t = 2 * math.pi * k / 720
        x = int(round(cx + r_rows * math.cos(t) / mode.pixel_aspect))
        y = int(round(cy + r_rows * math.sin(t)))
        if 0 <= x < W and top <= y < bottom:
            frame[y, x] = mode.rgb(logical, x, y)


def simulate(brep: Brep, cam: Camera, frames: int, frames_dirpath: Path, seed: int = 7, log=print,
             mode_keys=("mode2",), flight: list[Pose] | None = None) -> dict:
    """Render ``frames`` frames for each screen mode into
    ``frames_dirpath/<mode>/frameNNNNN.ppm``."""
    R = float(brep.raw["scene"]["reference_radius"])
    P = brep.vertices
    T = brep.tri_indices
    TA, TB, TC = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    TN = np.cross(TB - TA, TC - TA)
    tan_h = math.tan(math.radians(cam.hfov_deg) / 2)

    if flight is None:
        # one great-circle orbit (the original simulation)
        rng = Rng(seed)
        start = np.array(rng.unit_vector())
        heading, _ = tangent_frame(start, rng.uniform(0, 2 * math.pi))
        flight = []
        for k in range(frames):
            s_ = 2 * math.pi * k / frames
            u = math.cos(s_) * start + math.sin(s_) * heading
            f = -math.sin(s_) * start + math.cos(s_) * heading
            flight.append(Pose(u, f, f, 0.0, cam.altitude))
    frames = len(flight)

    log("  terrain hidden lines (horizon-owner) ...")
    terrain = evaluate(brep, cam, record=True, algorithms=["horizon-owner"], poses=camera_poses(flight, cam, R))

    objs = scatter_objects(brep, Rng(seed + 1), raiders=24, motherships=4, humans=40)
    objs += objects_along(brep, flight, Rng(seed * 1000))
    centres = [o.world.mean(axis=0) if o.category != "human" else o.world[0] for o in objs]
    phases = Rng(seed + 2)
    bob = [phases.uniform(0, 2 * math.pi) for _ in objs]

    from .radial_index import RadialIndex

    index = RadialIndex(brep, 32)
    for mk in mode_keys:
        (frames_dirpath / mk).mkdir(parents=True, exist_ok=True)
    stats = {"sprites_drawn": 0, "sprites_hidden": 0, "frames_inside_terrain": 0}
    for k in range(frames):
        pose = flight[k]
        s = 2 * math.pi * k / 375  # bob/pulse phase (as in the original 375-frame orbit)
        up_dir, fwd = pose.u, pose.heading
        cam_fwd = pose.cam_heading
        ship = pose.altitude * R * up_dir
        ref = (pose.cam_altitude or pose.altitude) * R * up_dir  # camera follows a lagged altitude
        eye = ref - cam.back * R * cam_fwd + cam.up * R * up_dir
        target = ref + cam.ahead * R * cam_fwd - cam.look_drop * R * up_dir
        right, cup, cfwd = _look_at(eye, target, up_dir)

        def project_ndc(p):
            q = p - eye
            z = q @ cfwd
            if z <= cam.near * R:
                return None
            return (q @ right) / (z * tan_h), (q @ cup) / (z * tan_h / NDC_ASPECT), z

        fr = terrain[k]
        tri_front = ((TA - eye) * TN).sum(1) < 0
        occ = (TA[tri_front], (TB - TA)[tri_front], (TC - TA)[tri_front])

        # Sprite candidates and whole-sprite visibility (mode independent).
        cands = []
        for o, c0, ph in zip(objs, centres, bob):
            radial = c0 / np.linalg.norm(c0)
            c = c0 + (0.006 * R * math.sin(8 * s + ph) * radial if o.category == "raider" else 0)
            pn = project_ndc(c)
            if pn is None or abs(pn[0]) > 1.1 or abs(pn[1]) > 1.1:
                continue
            cands.append((pn[2], o.category, c, radial, pn))
        cands.sort(key=lambda t: -t[0])
        anchors = np.array([c for _, _, c, _, _ in cands]) if cands else np.zeros((0, 3))
        vis = ~_ray_occluded(eye, anchors, *occ) if len(anchors) else np.zeros(0, bool)
        stats["sprites_drawn"] += int(vis.sum())
        stats["sprites_hidden"] += int((~vis).sum())

        # altimeter: exact terrain radius under the ship, and the highest
        # terrain along the current heading over the next ALTIMETER["ahead_s"]
        terrain_r = index.radius(up_dir) * R
        reach = 0.35 * ALTIMETER["ahead_s"]  # radians of arc at the cruise speed
        ahead_r = max(index.radius(math.cos(t) * up_dir + math.sin(t) * fwd) * R
                      for t in np.linspace(reach / 5, reach, 5))
        if pose.altitude * R < terrain_r:
            stats["frames_inside_terrain"] += 1

        for mk in mode_keys:
            mode = MODES[mk]
            W = mode.width
            to_px = lambda pn: ((pn[0] + 1) * W / 2, (1 - pn[1]) * H / 2)
            frame = np.zeros((H, W, 3), np.uint8)
            _rasterise_runs(frame, fr.runs["horizon-owner"]["ok"] + fr.runs["horizon-owner"]["false_drawn"],
                            mode.solid("terrain"))
            for (z, cat, c, radial, pn), v in zip(cands, vis):
                if not v:
                    continue
                h_px = 2 * SIZES[cat] * SIZE_SCALE.get(cat, 1.0) * R / z * (H / 2) / (tan_h / NDC_ASPECT)
                steps = SIZE_STEPS[cat]
                if h_px < steps[0] * 0.5:
                    continue  # too far: a dot on the scanner only
                height = min(steps, key=lambda st: abs(st - h_px))
                x, y = to_px(pn)
                tip = project_ndc(c + 0.01 * R * radial)
                ang = 0.0
                if tip:
                    tx, ty = to_px(tip)
                    ang = math.degrees(math.atan2((tx - x) * mode.pixel_aspect, -(ty - y)))
                ri = min(range(len(ROTATIONS_DEG)), key=lambda i: abs(ROTATIONS_DEG[i] - ang))
                light_on = (k // 10) % 3 != 2  # slow pulse: on, on, off
                blit(frame, sprite(cat, height, ri, mk, light_on), x, y, top_row=SCANNER_ROWS)
            sx, sy = to_px(project_ndc(ship))
            tip = project_ndc(ship + 0.01 * R * up_dir)
            lean = 0.0
            if tip:
                tx, ty = to_px(tip)
                lean = math.degrees(math.atan2((tx - sx) * mode.pixel_aspect, -(ty - sy)))
            lean -= SHIP_BANK_LEAN_DEG * pose.bank  # banking left leans the top left
            ri = min(range(len(ROTATIONS_DEG)), key=lambda i: abs(ROTATIONS_DEG[i] - lean))
            kind = {1: "ship-up", -1: "ship-down"}.get(pose.pitch, "ship")
            blit(frame, sprite(kind, SIZE_STEPS[kind][0], ri, mk), sx, sy, top_row=SCANNER_ROWS)

            # Scanner band: the stereographic disc of the ship's hemisphere,
            # viewed obliquely like Elite's scanner, with height sticks.
            frame[:SCANNER_ROWS] = 0
            for x in range(W):
                frame[SCANNER_ROWS - 1, x] = mode.rgb("scanner", x, SCANNER_ROWS - 1)
            draw_scanner(frame, mode, objs, centres, up_dir, fwd, R)
            draw_altimeter(frame, mode, pose.altitude, terrain_r, ahead_r, k)
            write_ppm(frame, frames_dirpath / mk / f"frame{k:05d}.ppm")
    return stats
