"""The player's ship as a 3D model, rendered offline to MODE 2 sprites.

The model extrapolates Acornsoft Planetoid's ship (its 12 x 8 MODE 2 sprite,
imgShipR at &FC0; ~/Code/planetoid-disasm e00.asm) into three dimensions. Seen
from the side, as the original is drawn, it should give back the original's
silhouette and colours:

* a long, low wedge of a fuselage, tapering to a point at the nose;
* a tall, swept fin at the back (the original's white rear spike);
* engine pods each side of the rear (the original's magenta lower rear: their sides), their
  backs white about magenta nozzles facing the chase camera;
* the light strip of red, yellow and green along the upper nose;
* thin delta wings (edge-on in the original's view, so not seen there), white
  above and magenta beneath, as are the fuselage's and pods' undersides.

Units are the original's MODE 2 rows: x forward from the tail (0) to the nose
(25.6: 12 pixels of 2.13 rows), y to the left, z up from the belly.

A sprite is rendered by flat colours and a z-buffer, supersampled within each
MODE 2 pixel (2.13 rows wide by one tall) and resolved to the colour covering
most of it (the lights counted more heavily, so the strip survives at sprite
sizes), transparent where less than COVER of it is covered; but each sprite is one
4-connected set without holes (thin parts seen edge-on, as the wings from just below,
stay joined: the user).
"""

from __future__ import annotations

import math

import numpy as np

PIXEL_ASPECT = (4 / 3) * (256 / 160)    # MODE 2 pixel width in rows
NONE, RED, GREEN, YELLOW, BLUE, MAGENTA, CYAN, WHITE = 0, 1, 2, 3, 4, 5, 6, 7
RGB = [(0, 0, 0), (255, 0, 0), (0, 255, 0), (255, 255, 0), (0, 0, 255), (255, 0, 255), (0, 255, 255),
       (255, 255, 255)]
LIGHT_WEIGHT = {RED: 2.5, YELLOW: 2.5, GREEN: 2.5}
COVER = 0.4
SUB = 8                                  # samples a pixel, each way

# Planetoid's ship, facing right (decoded from imgShipR's MODE 2 bytes)
ORIGINAL = [".W..........",
            "WWW.........",
            ".WWW........",
            ".MWWW.......",
            ".MMWWW......",
            ".MMMWWWWRYG.",
            "MMMMWWWWRYGW",
            ".MMMMWWWWWWW"]
LETTERS = {".": NONE, "W": WHITE, "M": MAGENTA, "R": RED, "Y": YELLOW, "G": GREEN}


def original() -> np.ndarray:
    return np.array([[LETTERS[c] for c in row] for row in ORIGINAL], np.uint8)


def _mirror(polys: list) -> list:
    """The polygons and their mirror images across y = 0."""
    out = list(polys)
    for verts, colour in polys:
        out.append(([(x, -y, z) for x, y, z in reversed(verts)], colour))
    return out


def model() -> list[tuple[list[tuple[float, float, float]], int]]:
    """The ship: (polygon, colour) pairs, each polygon convex."""
    polys = []
    # the fuselage: lofted through sections (x, half width, top, chine, belly); the nose a point
    sections = [(1.8, 1.6, 3.2, 1.6, 0.0), (15.0, 1.35, 2.8, 1.4, 0.0), (17.0, 1.25, 2.7, 1.35, 0.0),
                (19.2, 1.1, 2.55, 1.3, 0.0), (21.4, 0.9, 2.35, 1.2, 0.0), (23.5, 0.65, 2.0, 1.05, 0.0)]
    nose = (25.6, 0.0, 0.6)
    # ahead of the wings' roots (x 15) the nose is shortened by NOSE_LENGTH and narrowed
    # towards its point by NOSE_TAPER (the user: a long, square nose, pitched up)
    def nosed(x):
        return 15.0 + (x - 15.0) * NOSE_LENGTH if x > 15.0 else x
    sections = [(nosed(x), w * (1 - (1 - NOSE_TAPER) * max(0.0, x - 15.0) / 10.6), t, c, b_)
                for x, w, t, c, b_ in sections]
    nose = (nosed(nose[0]), nose[1], nose[2])
    upper = [WHITE, WHITE, RED, YELLOW, GREEN, WHITE]   # the top and upper sides, segment by segment

    def ring(sec):
        x, w, top, chine, belly = sec
        return {"tl": (x, w, top), "tr": (x, -w, top), "cl": (x, w, chine), "cr": (x, -w, chine),
                "bl": (x, w, belly), "br": (x, -w, belly)}
    rings = [ring(s) for s in sections]
    for i in range(len(rings)):
        a = rings[i]
        if i + 1 < len(rings):
            b = rings[i + 1]
            polys.append(([a["tl"], a["tr"], b["tr"], b["tl"]], upper[i]))
            polys.append(([a["tl"], b["tl"], b["cl"], a["cl"]], upper[i]))
            polys.append(([a["tr"], a["cr"], b["cr"], b["tr"]], upper[i]))
            polys.append(([a["cl"], b["cl"], b["bl"], a["bl"]], WHITE))
            polys.append(([a["cr"], a["br"], b["br"], b["cr"]], WHITE))
            polys.append(([a["bl"], b["bl"], b["br"], a["br"]], MAGENTA))
        else:
            polys.append(([a["tl"], a["tr"], nose], upper[i]))
            polys.append(([a["tl"], nose, a["cl"]], upper[i]))
            polys.append(([a["tr"], a["cr"], nose], upper[i]))
            polys.append(([a["cl"], nose, a["bl"]], WHITE))
            polys.append(([a["cr"], a["br"], nose], WHITE))
            polys.append(([a["bl"], nose, a["br"]], MAGENTA))
    r0 = rings[0]
    polys.append(([r0["tl"], r0["cl"], r0["bl"], r0["br"], r0["cr"], r0["tr"]], WHITE))  # the tail's face
    # the fin: a slab, swept, along the spine
    fin = [(4.5, 3.0), (0.3, 6.3), (2.0, 8.0), (4.2, 8.0), (13.5, 2.7)]
    t = 0.45
    side = [(x, t, z) for x, z in fin]
    polys += _mirror([(side, WHITE)])
    for (x0, z0), (x1, z1) in zip(fin, fin[1:] + fin[:1]):
        polys.append(([(x0, t, z0), (x1, t, z1), (x1, -t, z1), (x0, -t, z0)], WHITE))
    # the engine pods: wedges each side of the tail, nozzles aft
    pod = []
    y0, y1, top, back, nose_x, belly = 1.5, 3.5, 4.9, 1.8, 10.7, 0.0
    rear = [(back, y0, belly), (back, y1, belly), (back, y1, top), (back, y0, top)]
    front = [(nose_x, y0, belly), (nose_x, y1 - 0.8, belly)]
    pod.append((rear, WHITE))                                                    # its back
    pod.append(([(back, y1, belly), front[1], (back, y1, top)], MAGENTA))        # outer side
    pod.append(([(back, y0, top), (back, y1, top), front[1], front[0]], MAGENTA))  # the sloping top
    pod.append(([(back, y0, belly), front[0], front[1], (back, y1, belly)], MAGENTA))  # beneath
    # its nozzle, out behind
    n0, n1, nz0, nz1 = 0.0, back, 0.8, 2.3
    ya, yb = y0 + 0.3, y1 - 0.3
    pod.append(([(n0, ya, nz0), (n0, yb, nz0), (n0, yb, nz1), (n0, ya, nz1)], MAGENTA))
    pod.append(([(n0, ya, nz1), (n0, yb, nz1), (n1, yb, nz1), (n1, ya, nz1)], MAGENTA))
    pod.append(([(n0, yb, nz0), (n1, yb, nz0), (n1, yb, nz1), (n0, yb, nz1)], MAGENTA))
    pod.append(([(n0, ya, nz0), (n0, ya, nz1), (n1, ya, nz1), (n1, ya, nz0)], MAGENTA))
    pod.append(([(n0, ya, nz0), (n1, ya, nz0), (n1, yb, nz0), (n0, yb, nz0)], MAGENTA))
    polys += _mirror(pod)
    # the wings: thin deltas, white above, magenta beneath
    wing = [(15.0, 1.3), (3.5, 8.0), (2.0, 8.0), (2.0, 3.5)]
    zt, zb = 0.3, 0.05
    polys += _mirror([([(x, y, zt) for x, y in wing], WHITE), ([(x, y, zb) for x, y in reversed(wing)], MAGENTA)])
    for (x0, y0_), (x1, y1_) in zip(wing, wing[1:] + wing[:1]):
        polys += _mirror([([(x0, y0_, zt), (x1, y1_, zt), (x1, y1_, zb), (x0, y0_, zb)], WHITE)])
    return polys


NOSE_LENGTH, NOSE_TAPER = 0.8, 0.6
X_ALIGN = 0.5                            # pixels: 0.5 centres the ship on a pixel (a point at the nose)
def _components(on: np.ndarray) -> int:
    """The number of 4-connected sets of on pixels (a pixel joined to another only at a
    corner looks apart, MODE 2's pixels being twice as wide as tall)."""
    seen = np.zeros_like(on)
    h, w = on.shape
    n = 0
    for j0, i0 in zip(*np.nonzero(on)):
        if seen[j0, i0]:
            continue
        n += 1
        stack = [(j0, i0)]
        seen[j0, i0] = True
        while stack:
            j, i = stack.pop()
            for y, x in ((j - 1, i), (j + 1, i), (j, i - 1), (j, i + 1)):
                if 0 <= y < h and 0 <= x < w and on[y, x] and not seen[y, x]:
                    seen[y, x] = True
                    stack.append((y, x))
    return n


def _holes(on: np.ndarray) -> np.ndarray:
    """The off pixels not 4-connected to the border through off pixels."""
    h, w = on.shape
    outside = np.zeros_like(on)
    stack = [(j, i) for j in range(h) for i in (0, w - 1)] + [(j, i) for i in range(w) for j in (0, h - 1)]
    stack = [(j, i) for j, i in stack if not on[j, i]]
    for j, i in stack:
        outside[j, i] = True
    while stack:
        j, i = stack.pop()
        for y, x in ((j - 1, i), (j + 1, i), (j, i - 1), (j, i + 1)):
            if 0 <= y < h and 0 <= x < w and not on[y, x] and not outside[y, x]:
                outside[y, x] = True
                stack.append((y, x))
    return ~on & ~outside


def _solid(cover: np.ndarray) -> np.ndarray:
    """The pixels drawn: those COVER covered; then, while they fall apart, the most covered
    pixel beside them that joins two of their sets (down to any coverage at all); then the
    holes filled. One set, no holes: thin parts seen edge-on stay joined."""
    on = cover >= COVER
    h, w = on.shape
    while _components(on) > 1:
        n = _components(on)
        best = None
        for j, i in zip(*np.nonzero(~on & (cover > 0))):
            trial = on.copy()
            trial[j, i] = True
            if _components(trial) < n and (best is None or cover[j, i] > cover[best]):
                best = (j, i)
        if best is None:                      # no one pixel joins two: the most covered beside them
            near = [(j, i) for j, i in zip(*np.nonzero(~on & (cover > 0)))
                    if any(0 <= y < h and 0 <= x < w and on[y, x]
                           for y, x in ((j - 1, i), (j + 1, i), (j, i - 1), (j, i + 1)))]
            if not near:
                break
            best = max(near, key=lambda p: cover[p])
        on[best] = True
    return on | _holes(on)


CENTRE = (12.0, 0.0, 1.5)                # the anchor: where the ship's point is


def _rot(p, roll: float, pitch: float):
    """Roll about x (positive: the right wing down), then pitch about y (positive: nose up)."""
    x, y, z = p[0] - CENTRE[0], p[1] - CENTRE[1], p[2] - CENTRE[2]
    c, s = math.cos(roll), math.sin(roll)
    y, z = y * c - z * s, y * s + z * c
    c, s = math.cos(pitch), math.sin(pitch)
    x, z = x * c - z * s, x * s + z * c
    return x, y, z


def render(elev_deg: float, pitch_deg: float = 0.0, roll_deg: float = 0.0, scale: float = 1.0,
           side: bool = False) -> tuple[np.ndarray, int, int]:
    """A sprite: palette indices (rows x columns, trimmed) and its anchor (column, row).

    The camera is behind the ship, elev_deg above its level (looking down that much), or
    (side) on its right, looking at its right side, nose to the right."""
    e = math.radians(elev_deg)
    if side:
        right, up, fwd = (1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0)
    else:
        fwd = (math.cos(e), 0.0, -math.sin(e))
        right = (0.0, -1.0, 0.0)
        up = (math.sin(e), 0.0, math.cos(e))
    tris = []
    for verts, colour in model():
        pts = []
        for v in verts:
            q = _rot(v, math.radians(roll_deg), math.radians(pitch_deg))
            q = tuple(c * scale for c in q)
            sx = sum(a * b for a, b in zip(q, right)) / PIXEL_ASPECT + X_ALIGN
            sy = -sum(a * b for a, b in zip(q, up))
            d = sum(a * b for a, b in zip(q, fwd))
            pts.append((sx, sy, d))
        for k in range(1, len(pts) - 1):
            tris.append((pts[0], pts[k], pts[k + 1], colour))
    xs = [p[0] for t in tris for p in t[:3]]
    ys = [p[1] for t in tris for p in t[:3]]
    x0, y0 = math.floor(min(xs)) - 1, math.floor(min(ys)) - 1
    w, h = math.ceil(max(xs)) - x0 + 2, math.ceil(max(ys)) - y0 + 2
    W, H = w * SUB, h * SUB
    depth = np.full((H, W), np.inf)
    col = np.zeros((H, W), np.uint8)
    gx, gy = np.meshgrid(np.arange(W) + 0.5, np.arange(H) + 0.5)
    for a, b, c, colour in tris:
        (ax, ay, ad), (bx, by, bd), (cx, cy, cd) = [((p[0] - x0) * SUB, (p[1] - y0) * SUB, p[2]) for p in (a, b, c)]
        den = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        if abs(den) < 1e-9:
            continue
        i0, i1 = max(0, int(min(ax, bx, cx))), min(W, int(max(ax, bx, cx)) + 1)
        j0, j1 = max(0, int(min(ay, by, cy))), min(H, int(max(ay, by, cy)) + 1)
        px, py = gx[j0:j1, i0:i1], gy[j0:j1, i0:i1]
        l1 = ((by - cy) * (px - cx) + (cx - bx) * (py - cy)) / den
        l2 = ((cy - ay) * (px - cx) + (ax - cx) * (py - cy)) / den
        l3 = 1 - l1 - l2
        inside = (l1 >= 0) & (l2 >= 0) & (l3 >= 0)
        d = l1 * ad + l2 * bd + l3 * cd
        zb = depth[j0:j1, i0:i1]
        win = inside & (d < zb - 1e-6)
        zb[win] = d[win]
        col[j0:j1, i0:i1][win] = colour
    cover = np.zeros((h, w))
    best = np.zeros((h, w), np.uint8)
    for j in range(h):
        for i in range(w):
            cell = col[j * SUB:(j + 1) * SUB, i * SUB:(i + 1) * SUB]
            n = np.bincount(cell.ravel(), minlength=8).astype(float)
            cover[j, i] = n[1:].sum() / (SUB * SUB)
            for k, wgt in LIGHT_WEIGHT.items():
                n[k] *= wgt
            n[0] = 0
            best[j, i] = int(np.argmax(n))
    on = _solid(cover)
    out = np.where(on, best, 0).astype(np.uint8)
    for j, i in zip(*np.nonzero(on & (cover == 0))):        # a hole filled: its neighbours' colour
        near = [out[y, x] for y, x in ((j - 1, i), (j + 1, i), (j, i - 1), (j, i + 1))
                if 0 <= y < h and 0 <= x < w and out[y, x]]
        out[j, i] = max(set(near), key=near.count) if near else WHITE
    ax_, ay_ = -x0, -y0
    rows = np.where(out.any(axis=1))[0]
    cols = np.where(out.any(axis=0))[0]
    out = out[rows[0]:rows[-1] + 1, cols[0]:cols[-1] + 1]
    return out, int(math.floor(ax_)) - cols[0], int(math.floor(ay_)) - rows[0]


ELEVATIONS = (27.0, 18.0, 10.0)          # the camera above the ship's level: low, middle, at the ceiling
PITCHES = (0.0, 12.0, -12.0)             # level, nose up, nose down (the beam's tilt)
ROLLS = (-30.0, -15.0, 0.0, 15.0, 30.0)  # the game's five bank rotations
SCALE = 1.25                             # against the original's size


def contact_sheet(filepath, current: list | None = None) -> None:
    """A PNG for review: the original beside the model's side view; the game's current ship
    sprites (current: rows of palette-index rows, if given); the model's sprites, a row per
    elevation and pitch, a column per roll."""
    from PIL import Image, ImageDraw, ImageFont
    PX, PY = 13, 6                       # screen pixels a MODE 2 pixel (2.17:1)
    font = ImageFont.load_default(size=15)
    small = ImageFont.load_default(size=13)

    def blit(img, sprite, x, y, anchor=None):
        for j, row in enumerate(sprite):
            for i, v in enumerate(row):
                if v:
                    img.paste(RGB[v], (x + i * PX, y + j * PY, x + (i + 1) * PX, y + (j + 1) * PY))
        if anchor is not None:
            ax, ay = anchor
            cx, cy = x + ax * PX + PX // 2, y + ay * PY + PY // 2
            img.paste((0, 160, 255), (cx - 1, cy - 1, cx + 2, cy + 2))

    cell_w, cell_h = 16 * PX, 20 * PY
    sprites = {(e, p, r): render(e, p, r, SCALE) for e in ELEVATIONS for p in PITCHES for r in ROLLS}
    top = 40
    W = 140 + len(ROLLS) * cell_w
    H = top + 9 * PY + 60 + (3 * cell_h + 60 if current else 0) + len(ELEVATIONS) * len(PITCHES) * cell_h + 80
    img = Image.new("RGB", (W, H), (0, 0, 0))
    d = ImageDraw.Draw(img)
    grey = (150, 160, 180)
    d.text((10, 10), "Planetoid's ship (imgShipR) and the model's side view, at the original's size",
           font=font, fill=grey)
    blit(img, original(), 140, top)
    side, _, _ = render(0, side=True)
    blit(img, side, 140 + 16 * PX, top)
    d.text((10, top + 10), "original", font=small, fill=grey)
    d.text((140 + 16 * PX + 13 * PX, top + 10), "model", font=small, fill=grey)
    y = top + 9 * PY + 40
    if current:
        d.text((10, y), "the game's current ship sprites (level, climbing, diving; five banks)", font=font, fill=grey)
        y += 30
        for k, label in enumerate(("level", "climbing", "diving")):
            d.text((10, y + k * cell_h + 10), label, font=small, fill=grey)
            for r in range(5):
                blit(img, current[k * 5 + r], 140 + r * cell_w, y + k * cell_h)
        y += 3 * cell_h + 30
    d.text((10, y), f"the model, x{SCALE}: rows by the camera's elevation above the ship and the ship's pitch; "
                    "columns by bank (blue: the anchor)", font=font, fill=grey)
    y += 30
    for r, roll in enumerate(ROLLS):
        d.text((140 + r * cell_w + 10, y - 4), f"bank {roll:+.0f}", font=small, fill=grey)
    y += 18
    for e in ELEVATIONS:
        for p in PITCHES:
            name = {0.0: "level", 12.0: "nose up", -12.0: "nose down"}[p]
            d.text((10, y + 10), f"camera {e:.0f}°", font=small, fill=grey)
            d.text((10, y + 28), name, font=small, fill=grey)
            for r, roll in enumerate(ROLLS):
                s, ax, ay = sprites[(e, p, roll)]
                blit(img, s, 140 + r * cell_w, y, (ax, ay))
            y += cell_h
        d.line((10, y - 6, W - 10, y - 6), fill=(40, 40, 60))
    img.save(filepath)
