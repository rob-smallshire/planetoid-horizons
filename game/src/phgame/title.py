"""The title and loading screen: a MODE 1 screen dump, rendered offline.

The whole planetoid from afar (its stored geometry, the game's drawable edges, every
face opaque), motherships orbiting at their height (the game's octahedra), humans on
the surface and raiders about, with exact hidden-line removal (a supersampled depth
buffer). Above it the title, solid letters in perspective after the arcade marquees', and over
that the byline in yellow script (Lobster); down the right-hand side, room for the loader's
progress bar, the version under it.

MODE 1: 320 x 256, four colours. Logical 0 black (space), 1 red (the planetoid),
2 yellow, 3 green (the humans, raiders and motherships); the loader sets logical 3
to green (VDU 19,3,2;0;). A pixel is about 1.067 times as wide as it is high.

    uv run python -m phgame.title          # writes build/title/TITLE, title.png and title-bar.png
    uv run python -m phgame.title --readme # writes the README's picture, docs/images/loading.png
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

import numpy as np

from ._version import __version__

GAME_DIRPATH = Path(__file__).resolve().parents[2]
DATA_DIRPATH = GAME_DIRPATH / "data"
OUT_DIRPATH = GAME_DIRPATH / "build" / "title"
README_PICTURE_FILEPATH = GAME_DIRPATH.parent / "docs" / "images" / "loading.png"

W, H = 320, 256
PIXEL_ASPECT = (4 / 3) / (W / H)            # a pixel's width over its height on a 4:3 screen
SS = 4                                       # the depth buffer's supersampling, each way
BLACK, RED, YELLOW, GREEN = 0, 1, 2, 3
RGB = {BLACK: (0, 0, 0), RED: (255, 0, 0), YELLOW: (255, 255, 0), GREEN: (0, 255, 0)}

MOTHERSHIP_ALT = 1.9                         # R, as the game's
MS_HALF = 0.12 * 1.8                         # R, a mothership's centre to its apexes (the game's 0.12, enlarged)

# The layout (MODE 1 pixels)
BYLINE = "Smallshire\u2019s"                   # above the title, as the marquee's maker's name above its
BYLINE_FONT_FILEPATH = DATA_DIRPATH / "fonts" / "Lobster-Regular.ttf"   # (SIL Open Font License: OFL.txt)
BYLINE_TOP, BYLINE_ROWS = 1, 24                # its box: its ascenders' top to its descenders' foot
BYLINE_COVER = 0.4                             # a pixel yellow if this much of it is covered (joins kept)
VERSION = __version__                         # YYYY.N (_version.py, kept by bump-my-version)
VERSION_TOP = 246
VERSION_SCALE = (2, 2)
BAR = (302, 84, 313, 238)                     # the progress bar's box: x0, y0, x1, y1 (inclusive), kept clear:
                                              # a red outline, a black pixel inside it, and the fill
BAR_FILL_BYTES = (BAR[0] + 2) // 4, (BAR[2] - 2) // 4   # the fill's bytes across, first and last: whole (4 pixels)
assert (BAR[0] + 2) % 4 == 0 and (BAR[2] - 1) % 4 == 0
BAR_FILL_ROWS = BAR[3] - BAR[1] - 3           # the fill's rows, up from y1 - 2 to y0 + 2
assert BAR_FILL_ROWS < 255                    # (a byte in the loader's table; &FF ends it)
SCENE = (0, 84, 300, 255)                     # the picture's box: x0, y0, x1, y1
ROOM_X = (BAR[0] - 2) / 2                     # the middle of the room the bar leaves (x 0-299): the title,
                                              # the byline and the planetoid's disc centred on it (issue #14)

# The game's 3 x 5 glyphs (the prototype's FONT), and a Z for HORIZONS
FONT = {
    '0': '111101101101111', '1': '010110010010111', '2': '111001111100111', '3': '111001111001111',
    '4': '101101111001001', '5': '111100111001111', '6': '111100111101111', '7': '111001010010010',
    '8': '111101111101111', '9': '111101111001111', 'A': '010101111101101', 'B': '110101110101110',
    'C': '111100100100111', 'D': '110101101101110', 'E': '111100110100111', 'G': '111100101101111',
    'H': '101101111101101', 'I': '111010010010111', 'L': '100100100100111', 'M': '101111111101101',
    'N': '110101101101101', 'O': '111101101101111', 'P': '111101111100100', 'R': '110101110101101',
    'S': '111100111001111', 'T': '111010010010010', 'U': '101101101101111', 'V': '101101101101010',
    'W': '101101111111101', 'X': '101101010101101', 'Y': '101101010010010', ' ': '000000000000000',
    'F': '111100110100100', 'K': '101101110101101', 'Z': '111001010100111', '.': '000000000000010',
    '-': '000000111000000', ',': '000000000010100', '(': '010100100100010', ')': '010001001001010',
}

# The sprites, in MODE 1 pixels (MODE 2's doubled across): '.' clear, 'r' red, 'y' yellow, 'g' green
HUMAN = ["yy", "yy", "gg", "gg", "gg", "yy", "yy"]          # 2 x 7: head, body, legs
RAIDER = "raider"                                           # the game's raider, turned (raider_image)


def _unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)


class Camera:
    """A perspective camera: the eye, its axes, and the projection onto the screen."""

    def __init__(self, eye, target, up, f_px: float, centre: tuple[float, float]):
        self.eye = np.asarray(eye, float)
        self.f = _unit(np.asarray(target, float) - self.eye)
        self.r = _unit(np.cross(self.f, up))
        self.u = np.cross(self.r, self.f)
        self.fy = f_px
        self.fx = f_px / PIXEL_ASPECT
        self.cx, self.cy = centre

    def project(self, p):
        """World points (..., 3) -> screen x, y (MODE 1 pixels) and depth."""
        d = np.asarray(p, float) - self.eye
        z = d @ self.f
        return self.cx + self.fx * (d @ self.r) / z, self.cy - self.fy * (d @ self.u) / z, z


def octahedron(centre, axis, toward, turn: float = 0.35):
    """A mothership: its 6 vertices (top, bottom, the middle square), its 8 faces, its 12 edges
    with their colours (the middle square and upper ridges yellow, the lower green), as the game's.
    Its axis radial; turned about it so a corner of its middle square points nearly at ``toward``
    (the eye: ``turn`` radians off), showing the diamond's profile."""
    u = _unit(axis)
    t = np.asarray(toward, float) - np.asarray(centre, float)
    a = _unit(t - u * (t @ u))
    b = np.cross(u, a)
    e1 = a * math.cos(turn) + b * math.sin(turn)
    e2 = np.cross(u, e1)
    c = np.asarray(centre, float)
    v = [c + u * MS_HALF, c - u * MS_HALF, c + e1 * MS_HALF, c + e2 * MS_HALF, c - e1 * MS_HALF, c - e2 * MS_HALF]
    faces = [(0, 2 + i, 2 + (i + 1) % 4) for i in range(4)] + [(1, 2 + i, 2 + (i + 1) % 4) for i in range(4)]
    edges = ([(2 + i, 2 + (i + 1) % 4, YELLOW) for i in range(4)] + [(0, 2 + i, YELLOW) for i in range(4)]
             + [(1, 2 + i, GREEN) for i in range(4)])
    return v, faces, edges


class Scene:
    """Triangles (for the depth buffer), coloured edges (to draw where seen), sprites (at points)."""

    def __init__(self):
        self.tris: list = []
        self.edges: list = []
        self.sprites: list = []                 # (world point, image, anchor row from the bottom)


def planetoid_scene() -> tuple[Scene, Camera]:
    geo = json.loads((DATA_DIRPATH / "planetoid-1.geometry.json").read_text())
    s = geo["scale"]
    verts = np.array(geo["vertices"], float) / s
    sc = Scene()
    for f in geo["faces"]:
        vs = f["vertices"]                       # convex polygons: fanned into triangles
        for k in range(1, len(vs) - 1):
            sc.tris.append((verts[vs[0]], verts[vs[k]], verts[vs[k + 1]]))
    for e in geo["edges"]:
        if e["drawable"]:
            a, b = e["v"]
            sc.edges.append((verts[a], verts[b], RED))

    humans = [_unit(h) for h in geo["humans"]]
    # look at the hemisphere with the most humans, the planetoid's z up the screen
    best = max(humans, key=lambda d: sum(float(d @ h) > 0.55 for h in humans))
    view = _unit(best * 0.8 + np.array([0, 0, 0.35]))
    eye = view * 6.0
    up = np.array([0.0, 0.0, 1.0])
    cam = Camera(eye, [0, 0, 0], up, f_px=0, centre=(0, 0))
    # frame: the planetoid's disc about 116 rows high, centred across the room the bar leaves, and
    # down midway between the title's foot and the screen's
    x0, y0, x1, y1 = SCENE
    r_rows = 64
    cam.fy = r_rows * math.sqrt(36 - 1.05 ** 2) / 1.05
    cam.fx = cam.fy / PIXEL_ASPECT
    cam.cx, cam.cy = ROOM_X, (TITLE_BOX[3] + 1 + H) / 2
    px, _, _ = cam.project(verts)                # (its drawn disc, not its centre, on the room's middle)
    cam.cx += ROOM_X - (px.min() + px.max()) / 2

    # motherships: at their height, about the planetoid, some before it, one behind its limb
    r, u, f = cam.r, cam.u, -cam.f              # f: towards the eye
    placements = [(-0.92, 0.2, 0.3),          # left, before the limb
                  (0.88, 0.5, -0.05),         # upper right
                  (0.62, -0.18, 0.8),         # right, before the planetoid
                  (-0.9, -0.42, -0.45)]       # lower left, half behind the limb
    for a, b, cz in placements:
        d = _unit(r * a + u * b + f * cz)
        v, faces, edges = octahedron(d * MOTHERSHIP_ALT, d, cam.eye)
        for i, j, k in faces:
            sc.tris.append((v[i], v[j], v[k]))
        for i, j, col in edges:
            sc.edges.append((v[i], v[j], col))

    # standing radially, they read best near the limb, where up lies across the screen: the
    # humans there on the surface; raiders hovering over it at chosen places about the limb
    surf = lambda d: surface_r(sc, d)                    # noqa: E731
    for h in humans:
        if abs(float(h @ f)) < 0.6:
            sc.sprites.append((h * surf(h), HUMAN))
    for ang, lean, lift in RAIDERS_AT:
        a = math.radians(ang)
        d = _unit(r * math.cos(a) + u * math.sin(a) + f * lean)
        sc.sprites.append((d * (surf(d) + lift), RAIDER))
    return sc, cam


RAIDERS_AT = ((150, 0.15, 0.18), (22, 0.15, 0.14), (-110, 0.2, 0.16))   # (angle on screen, towards the eye, height)


def raider_image(turn: float) -> tuple[np.ndarray, tuple[float, float]]:
    """The raider turned ``turn`` degrees anticlockwise: the nearest of sprites.json's
    title_raiders (the lander every 15 degrees, by RotSprite onto MODE 1's pixels; theirs lean
    clockwise): the colours (0 clear) and its anchor, the middle (x, y)."""
    tr = json.loads((DATA_DIRPATH / "sprites.json").read_text())["title_raiders"]
    rows = tr["rows"][round(-turn / tr["every_deg"]) % len(tr["rows"])]
    cols = {".": 0, "8": 0, "1": RED, "5": RED, "2": GREEN, "4": GREEN, "6": GREEN}   # (MODE 1's
                                                                                  # nearest; else yellow)
    a = np.array([[cols.get(c, YELLOW) for c in row] for row in rows], np.uint8)
    return a, (a.shape[1] / 2, a.shape[0] / 2)


def surface_r(sc: "Scene", d) -> float:
    """The planetoid's radius along the unit direction d (its outermost face there)."""
    d = np.asarray(d, float)
    best = 0.0
    for a, b, c in sc.tris:
        e1, e2 = b - a, c - a
        pv = np.cross(d, e2)
        det = e1 @ pv
        if abs(det) < 1e-12:
            continue
        tv = -a
        uu = (tv @ pv) / det
        qv = np.cross(tv, e1)
        vv = (d @ qv) / det
        if uu < 0 or vv < 0 or uu + vv > 1:
            continue
        t = (e2 @ qv) / det
        if t > best and t < 1.5:
            best = t
    return best or 1.0


def depth_buffer(sc: Scene, cam: Camera) -> np.ndarray:
    """The nearest depth at each supersample (inf where nothing)."""
    zb = np.full((H * SS, W * SS), np.inf)
    for tri in sc.tris:
        xs, ys, zs = cam.project(np.array(tri))
        if (zs <= 0.01).any():
            continue
        X, Y = xs * SS, ys * SS
        bx0, bx1 = max(0, int(math.floor(X.min()))), min(W * SS - 1, int(math.ceil(X.max())))
        by0, by1 = max(0, int(math.floor(Y.min()))), min(H * SS - 1, int(math.ceil(Y.max())))
        if bx0 > bx1 or by0 > by1:
            continue
        px, py = np.meshgrid(np.arange(bx0, bx1 + 1) + 0.5, np.arange(by0, by1 + 1) + 0.5)
        (ax, bx_, cx), (ay, by_, cy) = X, Y
        den = (by_ - cy) * (ax - cx) + (cx - bx_) * (ay - cy)
        if abs(den) < 1e-12:
            continue
        l0 = ((by_ - cy) * (px - cx) + (cx - bx_) * (py - cy)) / den
        l1 = ((cy - ay) * (px - cx) + (ax - cx) * (py - cy)) / den
        l2 = 1 - l0 - l1
        inside = (l0 >= -1e-9) & (l1 >= -1e-9) & (l2 >= -1e-9)
        iz = l0 / zs[0] + l1 / zs[1] + l2 / zs[2]          # perspective-correct depth
        z = np.where(inside, 1 / np.where(iz > 0, iz, 1), np.inf)
        sub = zb[by0:by1 + 1, bx0:bx1 + 1]
        np.minimum(sub, z, out=sub)
    return zb


def _line(img, x0, y0, x1, y1, col):
    x0, y0, x1, y1 = (int(round(v)) for v in (x0, y0, x1, y1))
    n = max(abs(x1 - x0), abs(y1 - y0))
    for i in range(n + 1):
        x = x0 + round((x1 - x0) * i / n) if n else x0
        y = y0 + round((y1 - y0) * i / n) if n else y0
        if 0 <= x < W and 0 <= y < H:
            img[y, x] = col


def draw_edges(img, sc: Scene, cam: Camera, zb: np.ndarray) -> None:
    """Each edge drawn where it is seen: sampled finely along its length, a sample seen if no
    nearer surface covers it (its depth within the nearest about it: its own faces')."""
    zmax = np.maximum.reduce([np.roll(np.roll(zb, dy, 0), dx, 1) for dy in (-1, 0, 1) for dx in (-1, 0, 1)])
    for a, b, col in sc.edges:
        (xa, xb), (ya, yb), (za, zb_) = cam.project(np.array([a, b]))
        if za <= 0.01 or zb_ <= 0.01:
            continue
        n = max(2, int(math.hypot(xb - xa, yb - ya) * SS * 2))
        t = np.linspace(0, 1, n)
        p = np.outer(1 - t, a) + np.outer(t, b)
        xs, ys, zs = cam.project(p)
        ix, iy = (xs * SS).astype(int), (ys * SS).astype(int)
        ok = (ix >= 0) & (ix < W * SS) & (iy >= 0) & (iy < H * SS)
        seen = np.zeros(n, bool)
        seen[ok] = zs[ok] <= zmax[iy[ok], ix[ok]] * (1 + 2e-4) + 1e-6
        # runs of seen samples -> segments at the screen's resolution
        k = 0
        while k < n:
            if not seen[k]:
                k += 1
                continue
            j = k
            while j + 1 < n and seen[j + 1]:
                j += 1
            _line(img, xs[k], ys[k], xs[j], ys[j], col)
            k = j + 1


def draw_sprites(img, sc: Scene, cam: Camera, zb: np.ndarray) -> None:
    """Each sprite standing radially (its up the planetoid's up there, as seen), its foot at its
    point, if that point is seen: each screen pixel about it looked up in the sprite, turned back
    (in square units: a pixel PIXEL_ASPECT wide)."""
    cols = {"r": RED, "y": YELLOW, "g": GREEN}
    for p, image in sc.sprites:
        p = np.asarray(p, float)
        x, y, z = cam.project(p)
        ix, iy = int(x * SS), int(y * SS)
        if not (0 <= ix < W * SS and 0 <= iy < H * SS) or z > zb[max(0, iy - 2):iy + 3, max(0, ix - 2):ix + 3].max() * (1 + 1e-3):
            continue
        x2, y2, _ = cam.project(p + _unit(p) * 0.05)
        upx, upy = (x2 - x) * PIXEL_ASPECT, y2 - y         # the radial up, in square units
        n = math.hypot(upx, upy)
        upx, upy = upx / n, upy / n
        if image is RAIDER:                                   # the game's, its anchor at the point
            a, (ax, ay) = raider_image(math.degrees(math.atan2(-upx, -upy)))
            h, w = a.shape
            left, top = round(x - ax), round(y - ay)
            for j in range(h):
                for i in range(w):
                    if a[j, i] and 0 <= left + i < W and 0 <= top + j < H:
                        img[top + j, left + i] = a[j, i]
            continue
        ang = math.atan2(upy, upx)                            # within 15 degrees of a quarter turn:
        snap = round(ang / (math.pi / 2)) * (math.pi / 2)     # on it (small sprites turn badly)
        if abs(ang - snap) < math.radians(15):
            upx, upy = round(math.cos(snap)), round(math.sin(snap))
        rtx, rty = -upy, upx                                 # the sprite's right
        h, w = len(image), len(image[0])
        reach = int(math.hypot(w, h)) + 2
        for py in range(int(y) - reach, int(y) + reach + 1):
            for px in range(int(x) - reach, int(x) + reach + 1):
                if not (0 <= px < W and 0 <= py < H):
                    continue
                dx, dy = (px + 0.5 - x) * PIXEL_ASPECT, py + 0.5 - y
                i = dx * rtx + dy * rty + w / 2               # across the sprite
                j = h - (dx * upx + dy * upy)                 # down it, from its foot
                if 0 <= i < w and 0 <= j < h and image[int(j)][int(i)] != ".":
                    img[py, px] = cols[image[int(j)][int(i)]]


# The title's letters, after the arcade marquees' (the Defender cabinet's, its perspective undone:
# upright, condensed, heavy, the counters slits, the bowls' outer corners rounded): in strokes,
# TITLE_W wide (I: one) and TITLE_H high, y up from the baseline; each a list of (outline, fill)
# drawn in order (fill 0 cuts a counter)
TITLE_W, TITLE_H, TITLE_GAP = 3.2, 4.0, 0.42
_W, _H, _R = TITLE_W, TITLE_H, 0.9               # (_R: a bowl's corner's radius)
_M0, _M1 = 1.5, 2.5                               # the middle bar's bottom and top


def _rrect(x0, y0, x1, y1, r=(0, 0, 0, 0)) -> list:
    """A rectangle's outline, its corners (bottom left, bottom right, top right, top left)
    rounded by those radii."""
    out = []
    for (cx, cy, rad, a0) in ((x0, y0, r[0], 180), (x1, y0, r[1], 270),
                               (x1, y1, r[2], 0), (x0, y1, r[3], 90)):
        sx = 1 if cx == x0 else -1
        sy = 1 if cy == y0 else -1
        if rad == 0:
            out.append((cx, cy))
            continue
        ox, oy = cx + sx * rad, cy + sy * rad
        for k in range(7):
            a = math.radians(a0 + 90 * k / 6)
            out.append((ox + rad * math.cos(a), oy + rad * math.sin(a)))
    return out


def _box(x0, y0, x1, y1) -> list:
    return _rrect(x0, y0, x1, y1)


TITLE_GLYPHS = {
    'E': [(_box(0, 0, _W, _H), 1), (_box(1, 1, _W, _M0), 0), (_box(1, _M1, _W, _H - 1), 0),
          (_box(_W - 0.42, _M0, _W, _M1), 0)],
    'L': [(_box(0, 0, 1, _H), 1), (_box(0, 0, _W, 1), 1)],
    'T': [(_box(0, _H - 1, _W, _H), 1), (_box((_W - 1) / 2, 0, (_W + 1) / 2, _H), 1)],
    'H': [(_box(0, 0, 1, _H), 1), (_box(_W - 1, 0, _W, _H), 1), (_box(0, _M0, _W, _M1), 1)],
    'I': [(_box(0, 0, 1, _H), 1)],
    'P': [(_box(0, 0, 1, _H), 1), (_rrect(0, _M0, _W, _H, (0, _R, _R, 0)), 1), (_box(1, _M1, _W - 1, _H - 1), 0)],
    'R': [(_box(0, 0, 1, _H), 1), (_rrect(0, _M0, _W, _H, (0, _R, _R, 0)), 1), (_box(1, _M1, _W - 1, _H - 1), 0),
          ([(1.35, _M0 + 0.01), (2.6, _M0 + 0.01), (_W, 0), (2.05, 0)], 1)],
    'D': [(_rrect(0, 0, _W, _H, (0, _R, _R, 0)), 1), (_box(1, 1, _W - 1, _H - 1), 0)],
    'O': [(_rrect(0, 0, _W, _H, (_R, _R, _R, _R)), 1), (_box(1, 1, _W - 1, _H - 1), 0)],
    'A': [(_rrect(0, 0, _W, _H, (0, 0, _R, _R)), 1), (_box(1, _M1, _W - 1, _H - 1), 0), (_box(1, 0, _W - 1, _M0), 0)],
    'N': [(_box(0, 0, 1, _H), 1), (_box(_W - 1, 0, _W, _H), 1), ([(0, _H), (1.15, _H), (_W, 0), (_W - 1.15, 0)], 1)],
    'Z': [(_box(0, _H - 1, _W, _H), 1), (_box(0, 0, _W, 1), 1),
          ([(_W - 1.2, _H - 1), (_W, _H - 1), (1.2, 1), (0, 1)], 1)],
    'S': [(_rrect(0, _M0, _W, _H, (0, 0, 0, _R)), 1), (_box(1, _M1, _W, _H - 1), 0),
          (_rrect(0, 0, _W, _M1, (0, _R, 0, 0)), 1), (_box(0, 1, _W - 1, _M0), 0)],
}

# The title on one plane leaning back (tilt, degrees from upright), both lines (lead: between
# their baselines, in strokes), seen by an eye in front of the lower line's baseline (eye: its
# height above it and its distance from the plane, in strokes); each letter extruded
# perpendicular to the plane, back (depth), so its underside shows below it, red; a black rule
# (rule pixels; 0: none) about each letter and between its face and side; fitted to TITLE_BOX.
TITLE_BOX = (4, 25, 295, 84)                    # x0, y0, x1, y1: the title fitted within (centred on ROOM_X)
TITLE_STYLE = dict(lines=("PLANETOID", "HORIZONS"), lead=5.6, tilt=35.0, eye=(1.0, 12.0), depth=2.4, rule=1)


def _title_letters(st: dict) -> list:
    """The title's letters on the plane (x right, y up it; the lower line's baseline at y = 0,
    each line centred): per letter, its line, its centre's x and its (outline, fill)s."""
    out = []
    n = len(st["lines"])
    for k, text in enumerate(st["lines"]):
        base = (n - 1 - k) * st["lead"]
        widths = [1.0 if ch == "I" else TITLE_W for ch in text]
        x = -(sum(widths) + TITLE_GAP * (len(text) - 1)) / 2
        for ch, wd in zip(text, widths):
            ops = [([(x + px, base + py) for px, py in poly], fill) for poly, fill in TITLE_GLYPHS[ch]]
            out.append((k, x + wd / 2, ops))
            x += wd + TITLE_GAP
    return out


def _grow(m):
    """A mask grown a pixel every way."""
    g = m.copy()
    for dy in (-1, 0, 1):
        for dx in (-1, 0, 1):
            g |= np.roll(np.roll(m, dy, 0), dx, 1)
    return g


def draw_title(img, style: dict | None = None) -> None:
    """The title: letter by letter (the farther line first, each line's outer letters first, as
    their sides lie behind the inner letters' faces), each outlined black, its slab's sides red,
    back to front, then its face yellow, in perspective, fitted to TITLE_BOX; drawn SS times finer
    and resolved to whole pixels (half covered or more)."""
    from PIL import Image, ImageDraw
    st = dict(TITLE_STYLE, **(style or {}))
    letters = _title_letters(st)
    t = math.radians(st["tilt"])
    eh, ed = st["eye"]

    def proj(x, y, z):                                  # (x, y) on the plane, z back from it
        wy = y * math.cos(t) - z * math.sin(t)          # up
        wz = y * math.sin(t) + z * math.cos(t)          # away
        return x / (ed + wz), -(wy - eh) / (ed + wz)

    pts = [proj(x, y, z) for _, _, ops in letters for poly, _ in ops for x, y in poly for z in (0.0, st["depth"])]
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    x0, y0, x1, y1 = TITLE_BOX
    k = min((x1 + 1 - x0) / (max(xs) - min(xs)) * PIXEL_ASPECT, (y1 + 1 - y0) / (max(ys) - min(ys)))
    ox = (x0 + x1 + 1) / 2 - k / PIXEL_ASPECT * (max(xs) + min(xs)) / 2
    oy = y0 - k * min(ys)

    def mask(ops, z):
        m = Image.new("L", (W * SS, H * SS), 0)
        dr = ImageDraw.Draw(m)
        for poly, fill in ops:
            dr.polygon([((ox + k * proj(x, y, z)[0] / PIXEL_ASPECT) * SS, (oy + k * proj(x, y, z)[1]) * SS)
                        for x, y in poly], fill=255 * fill)
        return np.asarray(m) > 127

    cover = lambda m: m.reshape(H, SS, W, SS).mean(axis=(1, 3)) >= 0.5    # noqa: E731
    n = 32
    for _, _, ops in sorted(letters, key=lambda l: (l[0], -abs(l[1]))):
        side = np.zeros((H * SS, W * SS), bool)
        for j in range(n, 0, -1):                       # the slab, back to front
            side |= mask(ops, st["depth"] * j / n)
        fc = cover(mask(ops, 0.0))
        ec = cover(side) | fc
        if st["rule"]:
            img[_grow(ec)] = BLACK
        img[ec & ~fc] = RED
        if st["rule"]:
            img[_grow(fc) & ec & ~fc] = BLACK
        img[fc] = YELLOW


def draw_text(img, text: str, top: int, scale: tuple[int, int], col: int, shadow: int | None = None,
              left: int | None = None) -> None:
    sx, sy = scale
    width = (4 * len(text) - 1) * sx
    x0 = (W - width) // 2 if left is None else left
    for pass_, (dx, dy, c) in enumerate(((sx // 2 or 1, sy // 2 or 1, shadow), (0, 0, col))):
        if c is None:
            continue
        for k, ch in enumerate(text):
            g = FONT[ch]
            for j in range(5):
                for i in range(3):
                    if g[3 * j + i] == "1":
                        x, y = x0 + (4 * k + i) * sx + dx, top + j * sy + dy
                        img[y:y + sy, x:x + sx] = c


def draw_byline(img) -> None:
    """The byline, yellow Lobster, centred over the title (on ROOM_X), BYLINE_ROWS from its ascenders to its
    descenders; drawn SS times finer and resolved to whole pixels (BYLINE_COVER covered)."""
    from PIL import Image, ImageDraw, ImageFont
    font = ImageFont.truetype(str(BYLINE_FONT_FILEPATH), 100 * SS)
    asc, desc = font.getmetrics()
    size = round(100 * SS * BYLINE_ROWS * SS / (asc + desc))
    font = ImageFont.truetype(str(BYLINE_FONT_FILEPATH), size)
    asc, desc = font.getmetrics()
    m = Image.new("L", (W * SS, H * SS), 0)
    dr = ImageDraw.Draw(m)
    x0, _, x1, _ = dr.textbbox((0, 0), BYLINE, font=font)
    left = ROOM_X * SS - (x1 - x0) / 2 - x0
    dr.text((left, BYLINE_TOP * SS + (BYLINE_ROWS * SS - asc - desc) / 2), BYLINE, font=font, fill=255)
    a = np.asarray(m, float) / 255
    img[a.reshape(H, SS, W, SS).mean(axis=(1, 3)) >= BYLINE_COVER] = YELLOW


def render(version: str = VERSION, show_bar: float | None = None) -> np.ndarray:
    sc, cam = planetoid_scene()
    zb = depth_buffer(sc, cam)
    img = np.zeros((H, W), np.uint8)
    draw_edges(img, sc, cam, zb)
    draw_sprites(img, sc, cam, zb)
    bx0, by0, bx1, by1 = BAR
    img[by0 - 1:by1 + 2, bx0 - 2:bx1 + 3] = BLACK           # the bar's room, kept clear
    draw_title(img)
    draw_byline(img)
    sx = VERSION_SCALE[0]                                   # the version at the right, under the bar
    draw_text(img, version, VERSION_TOP, VERSION_SCALE, GREEN, left=BAR[2] + 2 - (4 * len(version) - 1) * sx)
    img[by0, bx0:bx1 + 1] = img[by1, bx0:bx1 + 1] = RED      # the bar's outline (the loader fills it)
    img[by0:by1 + 1, bx0] = img[by0:by1 + 1, bx1] = RED
    if show_bar is not None:                                # a preview of the loader's fill
        fill_bar(img, int(BAR_FILL_ROWS * show_bar))
    return img


def fill_bar(img: np.ndarray, rows: int) -> None:
    """The bar filled as the loader fills it: rows yellow, up from its bottom, whole bytes."""
    _, _, _, by1 = BAR
    xb0, xb1 = BAR_FILL_BYTES
    img[by1 - 1 - rows:by1 - 1, 4 * xb0:4 * xb1 + 4] = YELLOW


def mode1_bytes(img: np.ndarray) -> bytes:
    """The screen as MODE 1 lays it out at &3000: 32 character rows of 80 cells, each cell 8
    bytes (its pixel rows), each byte 4 pixels (pixel p's colour bits at 7 - p and 3 - p)."""
    out = bytearray(W * H // 4)
    for y in range(H):
        for xb in range(W // 4):
            b = 0
            for p in range(4):
                c = int(img[y, 4 * xb + p])
                b |= ((c >> 1) & 1) << (7 - p) | (c & 1) << (3 - p)
            out[(y // 8) * 640 + xb * 8 + (y % 8)] = b
    return bytes(out)


def preview_png(img: np.ndarray, filepath: Path, scale: int = 3) -> None:
    from PIL import Image
    rgb = np.zeros((H, W, 3), np.uint8)
    for c, v in RGB.items():
        rgb[img == c] = v
    im = Image.fromarray(rgb).resize((round(W * scale * PIXEL_ASPECT), H * scale), Image.NEAREST)
    im.save(filepath)


def main() -> None:
    OUT_DIRPATH.mkdir(parents=True, exist_ok=True)
    img = render()
    (OUT_DIRPATH / "TITLE").write_bytes(mode1_bytes(img))
    preview_png(img, OUT_DIRPATH / "title.png")
    preview_png(render(show_bar=0.6), OUT_DIRPATH / "title-bar.png")
    print(OUT_DIRPATH / "title.png")


def readme_picture() -> None:
    """The README's picture of the loading screen: each version bump remakes it (.bumpversion.toml)."""
    preview_png(render(show_bar=0.6), README_PICTURE_FILEPATH, scale=2)


if __name__ == "__main__":
    readme_picture() if "--readme" in sys.argv[1:] else main()
