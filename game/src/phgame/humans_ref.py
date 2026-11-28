"""The humans: where they stand, which sprite each gets, and whether the terrain hides it; in
integers, exactly as the ARM does them (arm/humans.s).

As the prototype (docs/gameplay.md): 24 humans start on low ground (the
geometry's "humans", the prototype's own seeded choice), standing on the
terrain (radial_ref.radius), drawn as sprites anchored at their feet:

* a size step (4, 6 or 8 rows) by depth, the nearest to 0.02 R projected (the
  first of equals); none below half the smallest;
* the rotation nearest the on-screen direction of the radial at their feet;
* whole: one whose feet are off the screen, or whose sprite is not wholly on
  the screen below the scanner, is not drawn;
* far to near by depth, before the ship; at most MAX_DRAWN, the nearest.

First, a cull that changes nothing drawn: a human beyond the horizon of the
core's inscribed sphere (by one dot product against a threshold made once a
frame) is hidden by the core, and skipped.

Whether the terrain hides a human is exact, where the prototype marches the
line of sight through the terrain index: the segment from the eye to a point
TEST_UP above the feet is tested against the terrain's convex solids
(radial_ref's planes, 1.14):

* the core: if the eye is outside the core plane beneath the human, the core
  (convex) cannot meet the segment; otherwise, as for a sphere, it does if the
  segment's point nearest the centre is inside it (within the inscribed
  sphere, or else beneath every core plane of that point's cell);
* the pyramids: the segment is clipped by each one's 4 walls and 4 gauge
  planes, for the human's blockers: the pyramids not wholly in the shadow the
  core's inscribed sphere casts from its test point (a sight line into the
  shadow passes inside that sphere, so the core test hides it). They are
  fixed, as the humans stand still, about 12 of the 80 each; and so are their
  planes' values at the test point.

Against a fine march (0.001 R steps) this agrees on all but grazing sights
within 0.005 R of the terrain (tests/test_humans.py).
"""

from __future__ import annotations

from dataclasses import dataclass

from . import sprites as SP
from .radial_ref import cell, dot, radius
from .render_ref import idiv, m16, project_point

S = 8192
HUMAN_FIRST = SP.SHIP_COUNT          # sprite numbers: the ship's 45, then the humans' 15, the raiders'
RAIDER_FIRST = HUMAN_FIRST + 3 * SP.ROTATIONS
TEST_UP = round(0.006 * S)           # the hiding test's point, above the feet
TIP_UP = round(0.01 * S)             # the radial's tip, for the rotation
MAX_BLOCKERS = 16
MAX_DRAWN = 12                       # humans drawn a frame, at most: the nearest
SIZE_K = 22702                       # 4 x rows = (SIZE_K iz) >> 18: 0.02 R at depth z (5.12 fy)
STEP_LIMITS = (20, 28)               # quarter rows: up to 5 rows the 4-row sprite, up to 7 the 6-row
SMALLEST = 8                         # quarter rows: below 2 rows, none
ROT_NEAR, ROT_FAR = 16204, 5150      # |dx| k < 1000 b: within 7.5 and 22.5 degrees (pixels 2.13 wide)
ONE = 1 << 27                        # S in 1.14 x world units: a gauge plane is m . x = ONE


@dataclass
class Human:
    d: tuple        # unit direction, 1.14
    r: int          # the ground's radius there, world units
    core: int       # the core plane beneath it (radial_ref core_m index)
    blockers: tuple # the pyramids that could hide it (not wholly in its shadow), nearest first
    feet: tuple     # world points: the feet, the radial's tip, the hiding test's point
    tip: tuple
    top: tuple


@dataclass
class Candidate:
    index: int
    point: tuple    # the hiding test's point on screen (x16, y16)
    depth: int      # the feet's iz: far to near is ascending
    sprite: tuple   # (left, top, number)


def along(d, r: int) -> tuple[int, int, int]:
    return tuple(m16(c, r) >> 14 for c in d)


def starts(doc: dict, rad, g) -> list[Human]:
    """The humans where the prototype starts them; offline, for each the core plane beneath
    it and its blockers."""
    pyr_vertices = {}
    for f in g.faces:
        if not f["core"]:
            pyr_vertices.setdefault(f["pyramid"], set()).update(f["vertices"])
    import math
    rho = math.isqrt(core_in2(rad)) - 16
    out = []
    for d in doc["humans"]:
        d14 = tuple(round(c * (1 << 14)) for c in d)
        r = radius(rad, d14)
        top = along(d14, r + TEST_UP)
        core = max(range(len(rad.core_m)), key=lambda k: (dot(rad.core_m[k], d14), -k))
        blockers = [k for k in range(len(rad.pyramids))
                    if not all(in_shadow(top, g.vertices[v], rho) for v in pyr_vertices[k])]
        apex = {k: g.pyramids[k]["apex"] for k in blockers}
        blockers.sort(key=lambda k: -sum(a * b for a, b in zip(apex[k], d)) / math.dist(apex[k], (0, 0, 0)))
        assert len(blockers) <= MAX_BLOCKERS
        out.append(Human(d14, r, core, tuple(blockers), along(d14, r), along(d14, r + TIP_UP), top))
    return out


def in_shadow(p, x, rho: float) -> bool:
    """Is x in the shadow a sphere of radius rho (about the centre) casts from p: in the cone
    from p tangent to it, beyond the plane of the tangent circle? (A convex region: a solid
    whose vertices are all in it is wholly in it.) Floats, offline."""
    import math
    pl = math.sqrt(sum(c * c for c in p))
    a = [-c / pl for c in p]
    v = [xi - pi for xi, pi in zip(x, p)]
    va = sum(vi * ai for vi, ai in zip(v, a))
    return va >= (pl * pl - rho * rho) / pl and va * va >= (1 - (rho / pl) ** 2) * sum(vi * vi for vi in v)


def to_camera(pose: dict, p) -> tuple[int, int, int]:
    """A world point in camera space; with the planetoid gone (pose["far"]: render's CTX_FAR), a
    point farther than that from the eye (a coordinate) is (0, 0, 0), behind the near plane."""
    d = [a - b for a, b in zip(p, pose["eye"])]
    far = pose.get("far")
    if far and any(abs(c) > far for c in d):
        return 0, 0, 0
    return tuple((m16(d[0], row[0]) + m16(d[1], row[1]) + m16(d[2], row[2])) >> 14 for row in pose["basis"])


def in_view(g, c) -> bool:
    """Beyond the near plane and within 45 degrees of the view axis both ways: inside that,
    project_point's products stay in 16 bits (the screen, 60 by 48 degrees, lies within)."""
    x, y, z = c
    return z > g.znear and abs(x) < z and abs(y) < z


def on_screen(g, c) -> bool:
    """Is a camera point (a human's feet) possibly on the screen: beyond the near plane, and
    within a margin of the screen's 30 degrees either side (8 |x| < 5 z, tan 32) and 24
    above and below (2 |y| < z, tan 26.6)? (The projection is then checked unclamped.)"""
    x, y, z = c
    return z > g.znear and 8 * abs(x) < 5 * z and 2 * abs(y) < z


def rotation(dx16: int, dy16: int) -> int:
    """The rotation (0-4: -30 to 30 degrees) nearest the on-screen direction (dx, dy; up the
    screen is negative) of a radial."""
    b = -dy16
    a = abs(dx16)
    if b <= 0:
        return 4 if dx16 >= 0 else 0
    if m16(a, ROT_NEAR) < m16(b, 1000):
        return 2
    if m16(a, ROT_FAR) < m16(b, 1000):
        return 3 if dx16 > 0 else 1
    return 4 if dx16 > 0 else 0


HORIZON_MARGIN = 16 << 14               # 16 world units, in 1.14 x world units


@dataclass
class Horizon:
    """The constants of the horizon cull: rho2 a radius squared within the core's inscribed
    sphere, rho_cosb = rho cos B and sinb = sin B (1.14, rounded to cull less), B the angle
    from a point at the humans' highest test point's radius to its tangent to that sphere."""
    rho2: int
    rho_cosb: int
    sinb: int


def horizon(rad, humans: list[Human]) -> Horizon:
    import math
    rho = math.isqrt(core_in2(rad))
    b = max(math.sqrt(sum(c * c for c in h.top)) for h in humans) + 8
    cosb = math.floor(rho / b * (1 << 14))
    sinb = math.ceil(math.sqrt(1 - (rho / b) ** 2) * (1 << 14))
    return Horizon(rho * rho, rho * cosb, sinb)


def horizon_threshold(hz: Horizon, e) -> int:
    """T for the frame: a human in direction d (1.14) with d . e < T is beyond the horizon of
    the core's inscribed sphere (the angle from the eye beyond arccos(rho/|e|) + B), so the
    core hides it. T = rho cos B - sin B sqrt(|e|^2 - rho^2), less a margin."""
    import math
    ee = m16(e[0], e[0]) + m16(e[1], e[1]) + m16(e[2], e[2])
    tangent = math.isqrt(max(0, ee - hz.rho2)) + 1
    return hz.rho_cosb - m16(hz.sinb, tangent) - HORIZON_MARGIN


def beyond_horizon(threshold: int, e, d) -> bool:
    return m16(d[0], e[0]) + m16(d[1], e[1]) + m16(d[2], e[2]) < threshold


def candidates(g, pose: dict, humans: list[Human], sprites: list, hz: Horizon | None = None,
               states: list | None = None) -> list[Candidate]:
    """The humans that would be drawn if the terrain hid none (beyond the horizon cull, with
    hz; on the ground, with states: game_ref's), far to near."""
    out = []
    threshold = horizon_threshold(hz, pose["eye"]) if hz else None
    for i, h in enumerate(humans):
        if states is not None and states[i] != 0:
            continue
        if hz and beyond_horizon(threshold, pose["eye"], h.d):
            continue
        feet = to_camera(pose, h.feet)
        if not on_screen(g, feet):
            continue
        x16, y16, iz = project_point(g, feet)
        if not (0 < x16 < 2559 and 0 < y16 < 4095):
            continue                         # clamped: off the screen
        q = m16(SIZE_K, iz) >> 18
        if q < SMALLEST:
            continue
        step = 0 if q <= STEP_LIMITS[0] else 1 if q <= STEP_LIMITS[1] else 2
        tip = to_camera(pose, h.tip)
        if not in_view(g, tip):
            continue
        tx, ty, _ = project_point(g, tip)
        n = HUMAN_FIRST + step * SP.ROTATIONS + rotation(tx - x16, ty - y16)
        at = SP.place(sprites[n], (x16 + 8) >> 4, (y16 + 8) >> 4)
        if at is None:
            continue
        top = to_camera(pose, h.top)
        if not in_view(g, top):
            continue
        px16, py16, _ = project_point(g, top)
        out.append(Candidate(i, (px16, py16), iz, (at[0], at[1], n)))
    out.sort(key=lambda c: (c.depth, c.index))
    return out


def plane_value(v, x) -> int:
    """v . x, v 1.14 and x world units."""
    return m16(v[0], x[0]) + m16(v[1], x[1]) + m16(v[2], x[2])


def crossing(f0: int, den: int) -> int:
    """f0 / den in 0.12, 0 <= f0 / den <= 1 (both the same sign), den to 15 bits."""
    while abs(den) > 32767:
        f0 >>= 1
        den >>= 1
    return idiv(f0 << 12, den, 16)


def segment_in_pyramid(pyr: dict, e, p) -> bool:
    """Does the segment e -> p (world units) pass through the pyramid's solid: inside its 4
    walls (w . x > 0) and its 4 gauge planes (m . x < ONE)? Each plane that the segment
    crosses cuts its t (0.12) range at f0 / (f0 - f1), f the plane's value at each end."""
    lo, hi = 0, 4096
    for v, sign, c in [(w, 1, 0) for w in pyr["walls"]] + [(m, -1, ONE) for m in pyr["m"]]:
        f0 = sign * (plane_value(v, e) - c)  # inside where f > 0
        f1 = sign * (plane_value(v, p) - c)
        if f0 <= 0 and f1 <= 0:
            return False
        if f0 > 0 and f1 > 0:
            continue
        t = crossing(f0, f0 - f1)
        if f0 > 0:
            hi = min(hi, t)                  # leaving
        else:
            lo = max(lo, t)                  # entering
        if lo >= hi:
            return False
    return True


def core_hides(rad, human: Human, e) -> bool:
    """Does the segment from the eye to the human's test point enter the (convex) core?"""
    if plane_value(rad.core_m[human.core], e) > ONE:
        return False                         # the eye is outside the plane beneath the human
    p = human.top
    d = [b - a for a, b in zip(e, p)]
    dd = m16(d[0], d[0]) + m16(d[1], d[1]) + m16(d[2], d[2])
    ed = -(m16(e[0], d[0]) + m16(e[1], d[1]) + m16(e[2], d[2]))
    t = 0 if ed <= 0 else 4096 if ed >= dd else crossing(ed, dd)
    x = [a + (m16(c, t) >> 12) for a, c in zip(e, d)]
    xx = m16(x[0], x[0]) + m16(x[1], x[1]) + m16(x[2], x[2])
    if xx < core_in2(rad):
        return True                          # inside the core's inscribed sphere
    return all(plane_value(rad.core_m[k], x) < ONE for k in rad.cells_core[cell(rad, x)])


def core_in2(rad) -> int:
    """The square of a radius (world units) inside the core's inscribed sphere: a point
    within it is beneath every core plane (with a margin for the planes' rounding), so the
    cell's test would say so too."""
    import math
    least = min(S * (1 << 14) / math.sqrt(sum(c * c for c in m)) for m in rad.core_m)
    return (math.floor(least) - 8) ** 2


def visible(rad, pose: dict, human: Human) -> bool:
    """Does the terrain leave the human's test point in sight?"""
    e = pose["eye"]
    if core_hides(rad, human, e):
        return False
    return not any(segment_in_pyramid(rad.pyramids[k], e, human.top) for k in human.blockers)


def frame_humans(g, rad, pose: dict, humans: list[Human], sprites: list, hz: Horizon | None = None,
                 states: list | None = None, with_depth: bool = False) -> list[tuple]:
    """The frame's human sprites, (left, top, number) far to near: those in view and not
    hidden by the terrain, at most MAX_DRAWN (the nearest). (hz: the horizon cull, which
    changes nothing drawn, only the work; states: only those on the ground; with_depth:
    (depth, sprite) pairs.)"""
    drawn = []
    for c in reversed(candidates(g, pose, humans, sprites, hz, states)):  # nearest first, until MAX_DRAWN
        if len(drawn) == MAX_DRAWN:
            break
        if visible(rad, pose, humans[c.index]):
            drawn.append((c.depth, c.sprite) if with_depth else c.sprite)
    return drawn[::-1]


def pyramid_boxes(g, screen: dict, front: list) -> dict:
    """Each pyramid with a front face's edge on screen: (x16 least, x16 most, y16 least)."""
    boxes = {}
    for fi, f in enumerate(g.faces):
        if f["core"] or not front[fi]:
            continue
        for e in f["edges"]:
            if e not in screen:
                continue
            (xa, ya, _), (xb, yb, _) = screen[e]
            lo, hi, top = min(xa, xb), max(xa, xb), min(ya, yb)
            b = boxes.get(f["pyramid"])
            boxes[f["pyramid"]] = (lo, hi, top) if b is None else (min(b[0], lo), max(b[1], hi), min(b[2], top))
    return boxes


BLOCKER_WORDS = 1 + 1 + 8
HUMAN_WORDS = 3 * 3 + 2 + 3 + BLOCKER_WORDS * MAX_BLOCKERS


def inside_values(pyr: dict, x) -> list[int]:
    """A pyramid's 8 planes' values at a point, as segment_in_pyramid has them: inside where
    positive (its walls' w . x, its gauges' ONE - m . x)."""
    return [plane_value(w, x) for w in pyr["walls"]] + [ONE - plane_value(m, x) for m in pyr["m"]]


def table_words(humans: list[Human], rad) -> list[int]:
    """The humans as arm/humans.s reads them, HUMAN_WORDS each: the feet, tip and test
    point (world units), the core plane's index, the blockers' count, the direction (1.14),
    then for each blocker its index, the order to clip by its planes (3 bits each, first
    lowest, over a stop bit 24: those the test point is farthest outside first, as the
    segment's clip is the same in any order, and most blockers fail their first), and its
    planes' values at the test point in that order (fixed, as both are)."""
    out = []
    for h in humans:
        blockers = []
        for k in h.blockers:
            values = inside_values(rad.pyramids[k], h.top)
            order = sorted(range(8), key=lambda j: (values[j], j))
            blockers += [k, sum(j << (3 * n) for n, j in enumerate(order)) | (1 << 24),
                         *[values[j] for j in order]]
        blockers += [0] * (BLOCKER_WORDS * MAX_BLOCKERS - len(blockers))
        out += [*h.feet, *h.tip, *h.top, h.core, len(h.blockers), *h.d, *blockers]
    return out


def _flight():
    from . import flight_ref
    return flight_ref


def write_asm_tables(dirpath, humans: list[Human], rad) -> None:
    """humans-tables.s for arm/humans.s: the constants, and the humans (table_words)."""
    from pathlib import Path
    from . import game_ref as GR
    words = table_words(humans, rad)
    hz = horizon(rad, humans)
    lines = ["@ Generated by phgame.humans_ref.write_asm_tables: do not edit.",
             f"        .equ    HUMANS, {len(humans)}",
             f"        .equ    HUMAN_BYTES, {4 * HUMAN_WORDS}",
             f"        .equ    HUMAN_FIRST, {HUMAN_FIRST}",
             f"        .equ    SIZE_K, {SIZE_K}",
             f"        .equ    STEP_LIMIT_A, {STEP_LIMITS[0]}",
             f"        .equ    STEP_LIMIT_B, {STEP_LIMITS[1]}",
             f"        .equ    SMALLEST, {SMALLEST}",
             f"        .equ    ROT_NEAR, {ROT_NEAR}",
             f"        .equ    ROT_FAR, {ROT_FAR}",
             f"        .equ    MAX_DRAWN, {MAX_DRAWN}",
             f"        .equ    CORE_IN2, {core_in2(rad)}",
             f"        .equ    HZ_RHO2, {hz.rho2}",
             f"        .equ    HZ_RHO_COSB, {hz.rho_cosb}",
             f"        .equ    HZ_SINB, {hz.sinb}",
             f"        .equ    HZ_MARGIN, {HORIZON_MARGIN}",
             f"        .equ    NPYR, {len(rad.pyramids)}",
             f"        .equ    TIP_UP, {TIP_UP}",
             f"        .equ    TEST_UP, {TEST_UP}",
             f"        .equ    NATURAL_ORDER, {sum(j << (3 * j) for j in range(8)) | (1 << 24)}",
             f"        .equ    RAIDER_FIRST, {RAIDER_FIRST}",
             f"        .equ    RAIDER_STEPS, 5",
             f"        .equ    MAX_RAIDERS, {GR.MAX_RAIDERS}",
             f"        .equ    RAIDER_BYTES, {4 * GR.RAIDER_WORDS}",
             f"        .equ    G_RAIDERS, {GR.BLOCK['RAIDERS']}",
             f"        .equ    HOVER, {GR.HOVER}",
             f"        .equ    G_HUMANS, {GR.BLOCK['HUMANS']}",
             f"        .equ    G_HD, {GR.BLOCK['HD']}",
             f"        .equ    G_HR, {GR.BLOCK['HR']}",
             f"        .equ    G_DEAD, {GR.BLOCK['DEAD']}",
             f"        .equ    G_BLAST, {GR.BLOCK['BLAST']}",
             f"        .equ    G_LIVES, {GR.BLOCK['LIVES']}",
             f"        .equ    G_PARTICLES, {GR.BLOCK['PARTICLES']}",
             f"        .equ    G_FRAME, {GR.BLOCK['FRAME']}",
             f"        .equ    G_BEAMS, {GR.BLOCK['BEAMS']}",
             f"        .equ    MAX_BEAMS, {GR.MAX_BEAMS}",
             f"        .equ    FLASH, {GR.FLASH}",
             f"        .equ    MAX_PARTICLES, {GR.MAX_PARTICLES}",
             f"        .equ    G_POPUPS, {GR.BLOCK['POPUPS']}",
             f"        .equ    G_SHRAP_AT, {GR.BLOCK['SHRAP_AT']}",
             f"        .equ    G_SHRAP, {GR.BLOCK['SHRAP']}",
             f"        .equ    NSHRAP, {GR.NSHRAP}",
             f"        .equ    SHRAP_START, {GR.SHRAP_START}",
             f"        .equ    SHRAP_FRAMES, {GR.SHRAP_FRAMES}",
             f"        .equ    SHRAP_RED, {GR.SHRAP_RED}",
             f"        .equ    DEAD_FRAMES, {GR.DEAD_FRAMES}",
             f"        .equ    SHRAP_SPRITE, {SP.SHRAP_SPRITE}",
             f"        .equ    SHIP_COLOUR, {GR.SHIP_COLOUR}",
             f"        .equ    METAL, {GR.METAL}",
             f"        .equ    PALETTE, 254",
             f"        .equ    SOUND, 253",
             f"        .equ    MUSIC, 252",
             f"        .equ    G_NEAR, {GR.BLOCK['NEAR']}",
             f"        .equ    G_WHINE, {GR.BLOCK['WHINE']}",
             f"        .equ    G_WHINE_ALT, {GR.BLOCK['WHINE_ALT']}",
             f"        .equ    G_WHINE_PAN, {GR.BLOCK['WHINE_PAN']}",
             f"        .equ    WHINE, 251",
             f"        .equ    MUSIC_FLIGHT, {GR.MUSIC_FLIGHT}",
             f"        .equ    MUSIC_BATTLE, {GR.MUSIC_BATTLE}",
             f"        .equ    MUSIC_HUSH, {GR.MUSIC_HUSH}",
             f"        .equ    CLOSE_IN, {GR.CLOSE_IN}",
             f"        .equ    G_SOUNDS, {GR.BLOCK['SOUNDS']}",
             f"        .equ    G_LEVEL, {GR.BLOCK['LEVEL']}",
             f"        .equ    G_PHASE, {GR.BLOCK['PHASE']}",
             f"        .equ    G_PHASE_T, {GR.BLOCK['PHASE_T']}",
             f"        .equ    G_GONE, {GR.BLOCK['GONE']}",
             f"        .equ    G_SHIFT, {GR.BLOCK['SHIFT']}",
             f"        .equ    G_DEBRIS, {GR.BLOCK['DEBRIS']}",
             f"        .equ    BEAMS, {GR.BEAMS}",
             f"        .equ    DEBRIS_WHITE, {GR.DEBRIS_WHITE}",
             f"        .equ    TERRAIN, {GR.TERRAIN}",
             f"        .equ    NLAND, {len(GR.LAND_COLOURS)}",
             f"        .equ    FL_AIM, {_flight().BLOCK['AIM']}",
             f"        .equ    LASER_SIN, {GR.LASER_SIN}",
             f"        .equ    LASER_LEN, {GR.LASER_LEN}",
             f"        .equ    LASER_BIAS, {GR.LASER_BIAS}",
             f"        .equ    MAX_POPUPS, {GR.MAX_POPUPS}",
             f"        .equ    POPUP_BYTES, {4 * GR.POPUP_WORDS}",
             f"        .equ    POPUP_FIRST, {SP.POPUP_FIRST}",
             f"        .equ    MAX_SPRITES, {SP.MAX_SPRITES}",
             f"        .equ    PARTICLE_BYTES, {4 * GR.PARTICLE_WORDS}",
             f"        .equ    FALLING, {GR.FALLING}",
             f"        .equ    MOVED, {GR.MOVED}",
             f"        .equ    TRACTOR, {GR.TRACTOR}",
             f"        .equ    CROSS_UP, {round(0.003 * S)}",
             f"        .equ    G_SEEN, {GR.BLOCK['SEEN']}",
             f"        .equ    G_SHOTS, {GR.BLOCK['SHOTS']}",
             f"        .equ    MAX_SHOTS, {GR.MAX_SHOTS}",
             f"        .equ    SHOT_BYTES, {4 * GR.SHOT_WORDS}",
             f"        .equ    BULLET_SPRITE, {SP.BULLET_SPRITE}",
             f"        .equ    NSEEN, {GR.NSEEN}",
             f"        .equ    G_FOES, {GR.BLOCK['FOES']}",
             f"        .equ    MAX_FOES, {GR.MAX_FOES}",
             f"        .equ    FOE_BYTES, {4 * GR.FOE_WORDS}",
             f"        .equ    F_D, {4 * GR.FOE_AT['D']}",
             f"        .equ    F_ALT, {4 * GR.FOE_AT['ALT']}",
             f"        .equ    G_MINES, {GR.BLOCK['MINES']}",
             f"        .equ    MAX_MINES, {GR.MAX_MINES}",
             f"        .equ    MINE_BYTES, {4 * GR.MINE_WORDS}",
             f"        .equ    FOE_FIRST, {SP.FOE_FIRST}",
             f"        .equ    BOMBER_FIRST, {SP.BOMBER_FIRST}",
             f"        .equ    FOE_STEPS, {SP.FOE_STEPS}",
             f"        .equ    FOE_SMALLEST, {_objects().FOE_SMALLEST}",
             f"        .equ    FOE_HALF, {_objects().FOE_HALF}",
             f"        .equ    FOE_ONE, {_objects().FOE_ONE}",
             f"        .equ    OBJECT_ROOM, {SP.MAX_SPRITES - 2}",
             "human_table:"]
    for k in range(0, len(words), HUMAN_WORDS):
        lines.append("        .word   " + ", ".join(str(w) for w in words[k:k + HUMAN_WORDS]))
    Path(dirpath).mkdir(parents=True, exist_ok=True)
    (Path(dirpath) / "humans-tables.s").write_text("\n".join(lines) + "\n")


def _objects():
    from . import objects_ref
    return objects_ref
