"""The planetoid's debris ring and the motherships' great beams, in integers, exactly as the ARM
draws them (arm/debris.s).

The debris (the prototype's RING, ringDebris, debrisSegment, turnAbout; docs/progression.md):
the planetoid broken up, a quarter of its drawable edges (every 4th) each fly from their place on
it out to a slot in a torus in its equatorial plane (z = 0), its centre line RING_R from the
centre, RING_TUBE thick, turning about their own axes as they go; settled (4-7 s), they tumble
slowly (TUMBLE16 a frame) while the ring turns about z (ring_turn). The slots, axes, spins and
settling times are the prototype's (its mulberry32, seeded 0x9E3779B9, edge by edge), made
offline into a table for the ARM (segments): every other of its 374 (DEBRIS_SEGMENTS: the ARM's
time), of which the frame draws those in view, near enough, and as many as it has room for (the
frame's lines are 254 at most) up to DEBRIS_LINES.

All a function of the frames since the break-up (f), as the prototype's of its time; but in
integers, with these differences:

* The ring's turn is applied to the whole of a segment's flight, not only to its slot (the camera
  turned the other way, once a frame: ring_pose), so a segment leaves its place on the planetoid a
  little turned (by at most 0.07 rad, while it moves): nothing to see.
* A segment's path: its middle's direction swung from where it was (d0) along the great circle
  towards its slot's (by the eased fraction e of the angle between: d0 cos + w sin, w across d0
  towards the slot), its radius from r0 to r1 by e; its half turned about its axis (Rodrigues,
  precomputed as a + p cos + q sin) by spin e; settled, exactly its slot, and its tumble on.
  e is smoothstep(f / settle), 1.14, from f times a reciprocal.
* Drawn: each segment whose middle is within FAR of the eye (a coordinate: the products stay in
  16 bits) and whose sphere (its middle, its half's length: its reach) is not wholly outside a
  clip plane (as motherships.s culls a mothership), clipped and projected as the terrain's, in
  the terrain's colour (white for its first frames: game_ref.palette), as many as the frame has
  room for (debris_lines' room) and at most DEBRIS_LINES, in table order. No skyline: nothing is
  behind them.

The beams (the prototype's drawBeams): four parallel lines from each mothership present's lower
apex (its dock) to the terrain's surface beneath it (game_ref's foot), BEAM_OFF of the middle's
half-diagonal about the radial, turning BEAM_SPIN a frame, in the colour complementary to the
planetoid's (game_ref.COMPLEMENT); unhidden, as the prototype's.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from . import game_ref as GR
from .render_ref import m16, project_point

S = 8192
RING_R, RING_TUBE = 3.0, 0.3            # R: the ring's centre line (beyond the shell: a backdrop), its thickness
SETTLE = (4.0, 7.0)                     # s: a segment's flight out
TUMBLE16 = round(0.3 * GR.FRAME_DT * 65536 / (2 * math.pi))   # settled, its tumble: 0.3 rad/s
SEED = 0x9E3779B9
SEG_WORDS = 25                          # d0 (3), w (3), ang, r0, r1, slot (3), a (3), p (3), q (3), spin4,
                                        # settle, inv, reach (segment_words)
DEBRIS_LINES = 80                       # the most a frame draws (the ARM's time: about 0.1 ms each)
CULL_K = 4900                           # at least the side planes' normals' length (motherships.s's)


def ring_turn(f: int) -> int:
    """The ring's turn about z at f frames (16-bit turns): 8.25 a frame (0.0099 rad/s; the
    prototype's 0.01)."""
    return (33 * f) >> 2


def mulberry32(seed: int):
    """The prototype's generator: floats in [0, 1)."""
    def rnd():
        nonlocal seed
        seed = (seed + 0x6D2B79F5) & 0xFFFFFFFF
        t = ((seed ^ (seed >> 15)) * (1 | seed)) & 0xFFFFFFFF
        t = ((t + (((t ^ (t >> 7)) * (61 | t)) & 0xFFFFFFFF)) & 0xFFFFFFFF) ^ t
        return ((t ^ (t >> 14)) & 0xFFFFFFFF) / 4294967296
    return rnd


def ring_table(g) -> list[dict]:
    """The prototype's ringDebris, in floats (R): each segment's middle and half on the planetoid,
    its slot, axis, total spin and settling time."""
    rnd = mulberry32(SEED)
    out = []
    for k, e in enumerate(g.edges):
        if not e["drawable"] or k % 4:
            continue
        a, b = (tuple(c / S for c in g.vertices[v]) for v in e["v"])
        theta, rho, psi = rnd() * 2 * math.pi, RING_TUBE * math.sqrt(rnd()), rnd() * 2 * math.pi
        radial = RING_R + rho * math.cos(psi)
        axis = [rnd() - 0.5, rnd() - 0.5, rnd() - 0.5]
        n = math.sqrt(sum(c * c for c in axis))
        out.append(dict(mid0=[(x + y) / 2 for x, y in zip(a, b)], half0=[(y - x) / 2 for x, y in zip(a, b)],
                        slot=[radial * math.cos(theta), radial * math.sin(theta), rho * math.sin(psi)],
                        axis=[c / n for c in axis], spin=(rnd() - 0.5) * 4 * math.pi,
                        settle=SETTLE[0] + rnd() * (SETTLE[1] - SETTLE[0])))
    return out


@dataclass
class Segment:
    d0: tuple       # its middle's direction on the planetoid (1.14)
    w: tuple        # across d0 towards its slot (1.14)
    ang: int        # the angle between them (16-bit turns)
    r0: int         # its middle's radius on the planetoid, then in its slot (world units)
    r1: int
    slot: tuple     # its slot (world units)
    a: tuple        # its half about its axis: a + p cos + q sin (world units)
    p: tuple
    q: tuple
    spin4: int      # its total spin on the way out, a quarter (16-bit turns)
    settle: int     # its flight out, frames
    inv: int        # 2^20 / settle
    reach: int      # its half's length, and two for the rounding (world units)


DEBRIS_SEGMENTS = 187                   # (every other of the prototype's table)


def segments(g) -> list[Segment]:
    """The table for the ARM: every other of ring_table's entries, in integers."""
    out = []
    for t in ring_table(g)[::2]:
        mid0 = [c * S for c in t["mid0"]]
        slot = [c * S for c in t["slot"]]
        r0, r1 = math.sqrt(sum(c * c for c in mid0)), math.sqrt(sum(c * c for c in slot))
        d0, d1 = [c / r0 for c in mid0], [c / r1 for c in slot]
        cosang = max(-1.0, min(1.0, sum(x * y for x, y in zip(d0, d1))))
        w = [y - cosang * x for x, y in zip(d0, d1)]
        n = math.sqrt(sum(c * c for c in w))
        w = [c / n for c in w]
        k, h0 = t["axis"], [c * S for c in t["half0"]]
        kh = sum(x * y for x, y in zip(k, h0))
        a = [kh * c for c in k]
        p = [x - y for x, y in zip(h0, a)]
        q = [k[1] * h0[2] - k[2] * h0[1], k[2] * h0[0] - k[0] * h0[2], k[0] * h0[1] - k[1] * h0[0]]
        settle = round(t["settle"] / GR.FRAME_DT)
        i14 = lambda v: tuple(round(c * (1 << 14)) for c in v)
        iw = lambda v: tuple(round(c) for c in v)
        out.append(Segment(i14(d0), i14(w), min(32767, round(math.acos(cosang) * 65536 / (2 * math.pi))),
                           round(r0), round(r1), iw(slot), iw(a), iw(p), iw(q),
                           round(t["spin"] * 65536 / (2 * math.pi) / 4), settle, round((1 << 20) / settle),
                           math.ceil(math.sqrt(sum(c * c for c in h0))) + 2))
    assert len(out) == DEBRIS_SEGMENTS
    return out


def half_max(segs: list[Segment]) -> int:
    """The longest half a segment has (world units; and two for the rounding)."""
    return max(s.reach for s in segs)


def far_limit(segs: list[Segment]) -> int:
    """How far a segment's middle may be from the eye (a coordinate) and still be drawn: its ends'
    camera coordinates then within 16 bits."""
    return min(round(2.2 * S), math.floor((32767 - half_max(segs)) / math.sqrt(3)))


def segment_ends(sg: Segment, f: int) -> tuple:
    """Its middle and half (world units, in the ring's frame) f frames after the break-up."""
    mid = segment_mid(sg, f)
    return mid, segment_half(sg, f)


def segment_mid(sg: Segment, f: int) -> list:
    """Its middle (world units, in the ring's frame) f frames after the break-up."""
    if f < sg.settle:
        e = smoothstep(sg, f)
        ea = m16(e, sg.ang) >> 14
        c, sn = GR.cos16(ea), GR.sin16(ea)
        dirn = [(m16(a, c) + m16(b, sn)) >> 14 for a, b in zip(sg.d0, sg.w)]
        rad = sg.r0 + (m16(sg.r1 - sg.r0, e) >> 14)
        return [m16(c_, rad) >> 14 for c_ in dirn]
    return list(sg.slot)


def smoothstep(sg: Segment, f: int) -> int:
    """e: the eased fraction of its flight out, 1.14 (moving, f < settle)."""
    x = min(m16(f, sg.inv) >> 6, 1 << 14)
    x2 = m16(x, x) >> 14
    return 3 * x2 - 2 * (m16(x2, x) >> 14)


def segment_half(sg: Segment, f: int) -> list:
    """Its half (world units, in the ring's frame) f frames after the break-up: turned about its
    axis by its spin, eased on its way out, then its tumble."""
    if f < sg.settle:
        theta = (m16(sg.spin4, smoothstep(sg, f)) >> 12) & 0xFFFF
    else:
        theta = (4 * sg.spin4 + TUMBLE16 * (f - sg.settle)) & 0xFFFF
    c, sn = GR.cos16(theta), GR.sin16(theta)
    return [ak + ((m16(pk, c) + m16(qk, sn)) >> 14) for ak, pk, qk in zip(sg.a, sg.p, sg.q)]


def ring_pose(pose: dict, f: int) -> dict:
    """The camera in the ring's frame f frames after the break-up: turned about z by -ring_turn."""
    phi = ring_turn(f) & 0xFFFF
    c, sn = GR.cos16(phi), GR.sin16(phi)

    def rot(v):
        return [(m16(v[0], c) + m16(v[1], sn)) >> 14, (m16(v[1], c) - m16(v[0], sn)) >> 14, v[2]]
    return {"eye": rot(pose["eye"]), "basis": [rot(row) for row in pose["basis"]]}


def debris_lines(g, pose: dict, game, segs: list[Segment], room: int | None = None) -> list:
    """The debris' lines this frame (game.debris: frames since the break-up + 1; 0, none), at most
    room (and DEBRIS_LINES), in table order: each segment's middle, then (near enough, in view)
    its half."""
    from .render_ref import clip_camera
    if game.debris == 0:
        return []
    room = DEBRIS_LINES if room is None else min(room, DEBRIS_LINES)
    f = game.debris - 1
    rp = ring_pose(pose, f)
    eye, (bx, by, bz) = rp["eye"], rp["basis"]
    far = far_limit(segs)
    out = []
    for sg in segs:
        if len(out) >= room:
            break
        line = segment_line(g, eye, (bx, by, bz), segment_mid(sg, f), sg.reach, far, lambda: segment_half(sg, f))
        if line is not None:
            out.append(line)
    return out


def segment_line(g, eye, basis, mid, reach: int, far: int, half_of):
    """A segment's line (its middle mid, world units, its half from half_of(), reach its half's
    length and two), seen from eye with basis (camera rows): None if its middle is farther than far
    from the eye (a coordinate), or its sphere wholly outside a clip plane, or it is clipped away;
    else its ends clipped and projected (pixels). (The half is worked out only past the culls.)"""
    from .render_ref import clip_camera
    bx, by, bz = basis
    dm = [a - b for a, b in zip(mid, eye)]
    if any(abs(c) > far for c in dm):
        return None
    cz = (m16(dm[0], bz[0]) + m16(dm[1], bz[1]) + m16(dm[2], bz[2])) >> 14
    if cz + reach < g.znear:
        return None
    cull = reach * CULL_K
    cx = (m16(dm[0], bx[0]) + m16(dm[1], bx[1]) + m16(dm[2], bx[2])) >> 14
    fxx = m16(g.fx, cx)
    if 1280 * cz + fxx < -cull or 1279 * cz - fxx < -cull:
        return None
    cy = (m16(dm[0], by[0]) + m16(dm[1], by[1]) + m16(dm[2], by[2])) >> 14
    fyy = m16(g.fy, cy)
    if 2048 * cz - fyy < -cull or 2047 * cz + fyy < -cull:
        return None
    half = half_of()
    hx, hy, hz = ((m16(half[0], r[0]) + m16(half[1], r[1]) + m16(half[2], r[2])) >> 14 for r in (bx, by, bz))
    clipped = clip_camera(g, (cx + hx, cy + hy, cz + hz), (cx - hx, cy - hy, cz - hz))
    if clipped is None:
        return None
    ea, eb = project_point(g, clipped[0]), project_point(g, clipped[1])
    return ea[0] >> 4, ea[1] >> 4, eb[0] >> 4, eb[1] >> 4


WRECK_REACH = math.ceil(0.12 * S / math.sqrt(2)) + 4   # a wreck's segment's half (MS_HALF / sqrt 2), and more
WRECK_FAR = round(2.25 * S)             # (motherships_ref.FAR: a middle this near keeps its ends' products in 16 bits)


def wreck_half(sg: list, age: int) -> list:
    """A wreck's segment's half (world units) at its age (frames): turned about its axis by its spin
    times the age (a + p cos + q sin)."""
    theta = m16(sg[15], age) & 0xFFFF
    c, sn = GR.cos16(theta), GR.sin16(theta)
    return [a + ((m16(p, c) + m16(q, sn)) >> 14) for a, p, q in zip(sg[6:9], sg[9:12], sg[12:15])]


def wreck_lines(g, pose: dict, game) -> tuple[list, list]:
    """The motherships' wrecks (game_ref: Game.wreck, wsegs; the prototype's drawWreck), unhidden:
    (the yellow lines, the green): each wreck's first YELLOW_EDGES segments yellow, the rest green
    (as the octahedron was drawn), mothership by mothership; each culled and drawn as the debris'
    (segment_line), its middle no farther than WRECK_FAR from the eye."""
    from .motherships_ref import YELLOW_EDGES
    out = ([], [])
    eye, basis = pose["eye"], pose["basis"]
    for colour, edges in ((0, range(YELLOW_EDGES)), (1, range(YELLOW_EDGES, GR.WRECK_EDGES))):
        for m in range(len(game.wreck)):
            if not game.wreck[m]:
                continue
            age = game.wreck[m] - 1
            for e in edges:
                sg = game.wsegs[GR.WRECK_EDGES * m + e]
                line = segment_line(g, eye, basis, [c >> 4 for c in sg[0:3]], WRECK_REACH, WRECK_FAR,
                                    lambda: wreck_half(sg, age))
                if line is not None:
                    out[colour].append(line)
    return out


def beam_lines(g, pose: dict, game) -> tuple[int, list]:
    """The motherships' great beams while they fire (BEAMS, after CLOSE_IN): (their colour, their
    lines)."""
    from .objects_ref import world_line
    land = GR.land_colour(game.level, game.shift)
    if game.phase != GR.BEAMS or game.phase_t <= GR.CLOSE_IN:
        return GR.COMPLEMENT[land], []
    spin = game.phase_t * GR.BEAM_SPIN
    lines = []
    for m in range(len(game.present)):
        if not game.present[m]:
            continue
        w = game.ms_geom[m]
        c = w[50:53]
        e1 = [a - b for a, b in zip(w[6:9], c)]
        e2 = [a - b for a, b in zip(w[9:12], c)]
        apex = game.ms_dock[m]
        foot = [m16(d, game.foot[m]) >> 14 for d in game.ms_d[m]]
        for k in range(4):
            ang = (spin + k * 16384) & 0xFFFF
            cs, sn = m16(GR.cos16(ang), GR.BEAM_OFF) >> 14, m16(GR.sin16(ang), GR.BEAM_OFF) >> 14
            off = [(m16(a, cs) + m16(b, sn)) >> 14 for a, b in zip(e1, e2)]
            lines += world_line(g, pose, [a + o for a, o in zip(apex, off)], [a + o for a, o in zip(foot, off)])
    return GR.COMPLEMENT[land], lines


def sweep_lines(g, pose: dict, game) -> tuple[int, list]:
    """The motherships' sweeping beams (issue #5), while each turns (its sweep's last SWEEP_TURN
    frames): (the great beams' colour, the land's complement; their lines), each from its apex
    SWEEP_LEN along it (game_ref.sweep_beams, turned as far as its octahedron)."""
    from .objects_ref import world_line
    land = GR.land_colour(game.level, game.shift)
    lines = []
    if game.phase == GR.SPACE:
        for m in range(len(game.present)):
            t = game.sweep[m][0]
            if not game.present[m] or not 1 <= t <= GR.SWEEP_TURN:
                continue
            ang = GR.QUARTER * (GR.SWEEP_TURN - t + 1) // GR.SWEEP_TURN
            for a, b in GR.sweep_beams(game, m, ang):
                lines += world_line(g, pose, a, [ac + (m16(bc, GR.SWEEP_LEN) >> 14) for ac, bc in zip(a, b)])
    return GR.COMPLEMENT[land], lines


def write_asm_tables(dirpath, segs: list[Segment]) -> None:
    """debris-tables.s for arm/debris.s: the constants and the table."""
    from pathlib import Path
    lines = ["@ Generated by phgame.debris_ref.write_asm_tables: do not edit.",
             f"        .equ    NSEGS, {len(segs)}",
             f"        .equ    SEG_BYTES, {4 * SEG_WORDS}",
             f"        .equ    DEBRIS_FAR, {far_limit(segs)}",
             f"        .equ    DEBRIS_LINES, {DEBRIS_LINES}",
             f"        .equ    CULL_K, {CULL_K}",
             f"        .equ    TUMBLE16, {TUMBLE16}",
             f"        .equ    WRECK_REACH, {WRECK_REACH}",
             f"        .equ    WRECK_FAR, {WRECK_FAR}",
             f"        .equ    WRECK_YELLOW, {_MS().YELLOW_EDGES}",
             f"        .equ    YELLOW_C, {_MS().YELLOW}",
             f"        .equ    GREEN_C, {_MS().GREEN}",
             "d_complements:                          @ the beams' colour on each land colour (game_ref)",
             "        .byte   " + ", ".join(str(GR.COMPLEMENT[c]) for c in GR.LAND_COLOURS),
             "        .align  2",
             "d_segs:                                 @ segment_words each"]
    for sg in segs:
        lines.append("        .word   " + ", ".join(str(v) for v in segment_words(sg)))
    Path(dirpath).mkdir(parents=True, exist_ok=True)
    (Path(dirpath) / "debris-tables.s").write_text("\n".join(lines) + "\n")


def segment_words(sg: Segment) -> list[int]:
    out = [*sg.d0, *sg.w, sg.ang, sg.r0, sg.r1, *sg.slot, *sg.a, *sg.p, *sg.q, sg.spin4, sg.settle, sg.inv,
           sg.reach]
    assert len(out) == SEG_WORDS
    return out


def _MS():
    from . import motherships_ref
    return motherships_ref
