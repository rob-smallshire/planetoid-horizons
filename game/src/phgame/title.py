"""The title and loading screen: a MODE 1 screen dump, rendered offline.

The whole planetoid from afar (its stored geometry, the game's drawable edges, every
face opaque), motherships orbiting at their height (the game's octahedra), humans on
the surface and raiders about, with exact hidden-line removal (a supersampled depth
buffer). Above it the title, in the game's 3 x 5 glyphs enlarged; below, a line of
credits in them; down the right-hand side, room for the loader's progress bar.

MODE 1: 320 x 256, four colours. Logical 0 black (space), 1 red (the planetoid),
2 yellow, 3 green (the humans, raiders and motherships); the loader sets logical 3
to green (VDU 19,3,2;0;). A pixel is about 1.067 times as wide as it is high.

    uv run python -m phgame.title          # writes build/title/TITLE, title.png and title-bar.png
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from ._version import __version__

GAME_DIRPATH = Path(__file__).resolve().parents[2]
DATA_DIRPATH = GAME_DIRPATH / "data"
OUT_DIRPATH = GAME_DIRPATH / "build" / "title"

W, H = 320, 256
PIXEL_ASPECT = (4 / 3) / (W / H)            # a pixel's width over its height on a 4:3 screen
SS = 4                                       # the depth buffer's supersampling, each way
BLACK, RED, YELLOW, GREEN = 0, 1, 2, 3
RGB = {BLACK: (0, 0, 0), RED: (255, 0, 0), YELLOW: (255, 255, 0), GREEN: (0, 255, 0)}

MOTHERSHIP_ALT = 1.9                         # R, as the game's
MS_HALF = 0.12 * 1.8                         # R, a mothership's centre to its apexes (the game's 0.12, enlarged)

# The layout (MODE 1 pixels)
TITLE_LINES = (("PLANETOID", 5), ("HORIZONS", 35))   # (text, top row)
TITLE_SX, TITLE_SY = 6.2, 3.9                 # the title's letters: pixels a unit, across and down
TITLE_VP = (160, 150)                         # the extrusion's vanishing point
TITLE_DEPTH = 0.045                           # the extrusion: its share of the way to the vanishing point
CREDITS = "ROB SMALLSHIRE"
VERSION = __version__                         # YYYY.N (_version.py, kept by bump-my-version)
CREDITS_TOP = 244
CREDITS_SCALE = (2, 2)
BAR = (302, 70, 313, 236)                     # the progress bar's box: x0, y0, x1, y1 (inclusive), kept clear:
                                              # a red outline, a black pixel inside it, and the fill
BAR_FILL_BYTES = (BAR[0] + 2) // 4, (BAR[2] - 2) // 4   # the fill's bytes across, first and last: whole (4 pixels)
assert (BAR[0] + 2) % 4 == 0 and (BAR[2] - 1) % 4 == 0
BAR_FILL_ROWS = BAR[3] - BAR[1] - 3           # the fill's rows, up from y1 - 2 to y0 + 2
assert BAR_FILL_ROWS < 255                    # (a byte in the loader's table; &FF ends it)
SCENE = (0, 64, 300, 240)                     # the picture's box: x0, y0, x1, y1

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
RAIDER = [                                                   # the game's raider (step 2), doubled across
    "....yyyyyy....",
    "..yyyyyyyyyy..",
    "..yyyyyyyyyy..",
    "yyggyyyyyyggyy",
    "gggggggggggggg",
    "ggyyggggggyygg",
    "gggggggggggggg",
    "gg..gg..gg..gg",
    "gg....gg....gg",
    "gg....gg....gg",
]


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
    # frame: the planetoid's disc about 116 rows high, centred in the picture's box
    x0, y0, x1, y1 = SCENE
    r_rows = 64
    cam.fy = r_rows * math.sqrt(36 - 1.05 ** 2) / 1.05
    cam.fx = cam.fy / PIXEL_ASPECT
    cam.cx, cam.cy = (x0 + x1) / 2, (y0 + y1) / 2 + 6

    # motherships: at their height, about the planetoid, some before it, one behind its limb
    r, u, f = cam.r, cam.u, -cam.f              # f: towards the eye
    placements = [(-0.92, 0.2, 0.3),          # left, before the limb
                  (0.82, 0.62, -0.05),        # upper right
                  (0.42, -0.42, 0.8),         # lower right, before the planetoid
                  (-0.25, 0.97, -0.55)]       # top, half behind the limb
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


RAIDERS_AT = ((180, 0.15, 0.18), (0, 0.15, 0.12), (-90, 0.2, 0.14))   # (angle on screen, towards the eye, height)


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


# The title's letters: wide arcade capitals, thick strokes with 45-degree chamfered ends (so
# every outer corner is cut), on a box 4 units wide (I: 1.3) and 6 high; each a list of
# polylines through stroke centres
_L, _R, _T, _B, _M, _C = 0.65, 3.35, 0.65, 5.35, 3.0, 2.0
TITLE_GLYPHS = {
    'P': [[(_L, _B), (_L, _T), (_R, _T), (_R, _M), (_L, _M)]],
    'L': [[(_L, _T), (_L, _B), (_R, _B)]],
    'A': [[(_L, _B), (_L, _T), (_R, _T), (_R, _B)], [(_L, _M), (_R, _M)]],
    'N': [[(_L, _B), (_L, _T), (_R, _B), (_R, _T)]],
    'E': [[(_R, _T), (_L, _T), (_L, _B), (_R, _B)], [(_L, _M), (_R - 0.5, _M)]],
    'T': [[(_L, _T), (_R, _T)], [(_C, _T), (_C, _B)]],
    'O': [[(_L, _T), (_R, _T), (_R, _B), (_L, _B), (_L, _T)]],
    'I': [[(0.65, _T), (0.65, _B)]],
    'D': [[(_L, _T), (_R - 0.9, _T), (_R, _T + 0.9), (_R, _B - 0.9), (_R - 0.9, _B), (_L, _B), (_L, _T)]],
    'H': [[(_L, _T), (_L, _B)], [(_R, _T), (_R, _B)], [(_L, _M), (_R, _M)]],
    'R': [[(_L, _B), (_L, _T), (_R, _T), (_R, _M), (_L, _M)], [(_C, _M), (_R, _B)]],
    'Z': [[(_L, _T), (_R, _T), (_L, _B), (_R, _B)]],
    'S': [[(_R, _T), (_L, _T), (_L, _M), (_R, _M), (_R, _B), (_L, _B)]],
}
TITLE_HW, TITLE_CUT, TITLE_GAP = 0.5, 0.45, 1.0    # half a stroke's width, its ends' cut, between letters


def _stroke(a, b, hw: float, cut: float) -> list:
    """A stroke from a to b: a bar hw either side, its ends hw beyond them, their corners cut."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    d = _unit(b - a)
    n = np.array([-d[1], d[0]])
    return [tuple(p) for p in (a - d * hw + n * (hw - cut), a - d * (hw - cut) + n * hw,
                                b + d * (hw - cut) + n * hw, b + d * hw + n * (hw - cut),
                                b + d * hw - n * (hw - cut), b + d * (hw - cut) - n * hw,
                                a - d * (hw - cut) - n * hw, a - d * hw - n * (hw - cut))]


def draw_title(img) -> None:
    """The title: each line centred, its letters yellow, extruded in red towards TITLE_VP; drawn
    SS times finer and resolved to whole pixels (half covered or more)."""
    from PIL import Image, ImageDraw
    face = Image.new("L", (W * SS, H * SS), 0)
    dr = ImageDraw.Draw(face)
    for text, top in TITLE_LINES:
        widths = [1.3 if ch == "I" else 4.0 for ch in text]
        total = sum(widths) + TITLE_GAP * (len(text) - 1)
        x = (W - total * TITLE_SX) / 2
        for ch, wd in zip(text, widths):
            for line in TITLE_GLYPHS[ch]:
                for a, b in zip(line, line[1:]):
                    poly = _stroke(a, b, TITLE_HW, TITLE_CUT)
                    dr.polygon([((x + px * TITLE_SX) * SS, (top + py * TITLE_SY) * SS) for px, py in poly], fill=255)
            x += (wd + TITLE_GAP) * TITLE_SX
    f = np.asarray(face) > 127
    vx, vy = TITLE_VP[0] * SS, TITLE_VP[1] * SS
    ext = np.zeros_like(f)
    ys, xs = np.nonzero(f)
    for k in range(1, 33):                              # the face slid towards the vanishing point
        t = TITLE_DEPTH * k / 32
        ex = np.round(xs + (vx - xs) * t).astype(int)
        ey = np.round(ys + (vy - ys) * t).astype(int)
        ext[ey, ex] = True
    cover = lambda m: m.reshape(H, SS, W, SS).mean(axis=(1, 3))    # noqa: E731
    fc, ec = cover(f), cover(f | ext)
    img[(ec >= 0.5) & (fc < 0.5)] = RED
    img[fc >= 0.5] = YELLOW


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


def render(credits: str = CREDITS, version: str = VERSION, show_bar: float | None = None) -> np.ndarray:
    sc, cam = planetoid_scene()
    zb = depth_buffer(sc, cam)
    img = np.zeros((H, W), np.uint8)
    draw_edges(img, sc, cam, zb)
    draw_sprites(img, sc, cam, zb)
    bx0, by0, bx1, by1 = BAR
    img[by0 - 1:by1 + 2, bx0 - 2:bx1 + 3] = BLACK           # the bar's room, kept clear
    draw_title(img)
    sx = CREDITS_SCALE[0]                                   # the name under the picture, centred;
    cw = (4 * len(credits) - 1) * sx                        # the version at the right, under the bar
    draw_text(img, credits, CREDITS_TOP, CREDITS_SCALE, GREEN, left=(SCENE[0] + SCENE[2] - cw) // 2)
    draw_text(img, version, CREDITS_TOP, CREDITS_SCALE, GREEN, left=BAR[2] + 2 - (4 * len(version) - 1) * sx)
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


if __name__ == "__main__":
    main()
