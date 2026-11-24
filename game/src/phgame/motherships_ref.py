"""The motherships: wireframe octahedra in the sky, in integers, exactly as the ARM draws them
(arm/motherships.s).

Three, in the prototype's starting directions (the geometry's "motherships"),
centred at MS_RADIUS: a yellow pyramid pointing up, away from the planetoid,
on an inverted green one, sharing a square middle; a regular octahedron of
half-height MS_HALF, its axis the radial, its middle's corners along a fixed
tangent pair.

They sit above the highest the camera goes (their lowest point, 1.78 R, over
its 1.735 R), and a sight line is never farther from the centre than its
farther end, so no mothership is ever in front of terrain: drawing one needs
only its own back faces hidden (an edge is drawn if either of its faces faces
the eye), and the terrain in front of it. Each front edge is clipped and
projected as the terrain's are, and its samples are visible where they are
above the finished skyline (with the renderer's tolerance): those runs are
its lines, yellow (the middle square and the upper edges) then green (the
lower), after the terrain's, each colour after a colour marker (marked); with the eye above their
lowest point (the vantage: above), unhidden (the skyline all sky); a
mothership flashing (hit at its weak spot, or frantic: game_ref.MS_FLASH,
FRANTIC) has all its lines white, after the others'. (The ARM first skips a mothership whose bounding
sphere is wholly outside a clip plane: none of its edges would survive.)
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from .render_ref import TOL, Y_MAX, clip_camera, m16, project_point, samples

S = 8192
MS_RADIUS = round(1.9 * S)
MS_HALF = round(0.12 * S)
YELLOW, GREEN, WHITE = 3, 2, 7

# vertices: 0 the top, 1 the bottom, 2-5 the middle's corners in turn
# faces: 0-3 upper (top, m_i, m_i+1), 4-7 lower (bottom, m_i+1, m_i)
FACES = [(0, 2 + i, 2 + (i + 1) % 4) for i in range(4)] + [(1, 2 + (i + 1) % 4, 2 + i) for i in range(4)]
# edges (a, b, face, face, colour): the middle square and the upper ridges yellow, the lower green
EDGES = ([(2 + i, 2 + (i + 1) % 4, i, 4 + i, YELLOW) for i in range(4)]
         + [(0, 2 + i, (i - 1) % 4, i, YELLOW) for i in range(4)]
         + [(1, 2 + i, 4 + (i - 1) % 4, 4 + i, GREEN) for i in range(4)])
YELLOW_EDGES = 8


@dataclass
class Mothership:
    verts: list         # 6 world points
    faces: list         # 8 (normal 1.14, offset): front if normal . eye > offset


def build(doc: dict) -> list[Mothership]:
    """The motherships, from the geometry's directions (floats, offline, then rounded)."""
    out = []
    for d in doc["motherships"]:
        u = [c / math.sqrt(sum(x * x for x in d)) for c in d]
        ref = (0.0, 0.0, 1.0) if abs(u[2]) < 0.9 else (1.0, 0.0, 0.0)
        e1 = cross(u, ref)
        n1 = math.sqrt(sum(x * x for x in e1))
        e1 = [c / n1 for c in e1]
        e2 = cross(u, e1)
        c = [MS_RADIUS * x for x in u]
        pts = [[ci + MS_HALF * ui for ci, ui in zip(c, u)], [ci - MS_HALF * ui for ci, ui in zip(c, u)]]
        for k in range(4):
            v = [e1, e2, [-x for x in e1], [-x for x in e2]][k]
            pts.append([ci + MS_HALF * vi for ci, vi in zip(c, v)])
        verts = [tuple(round(x) for x in p) for p in pts]
        faces = []
        for a, b, cc in FACES:
            n = cross([q - p for p, q in zip(pts[a], pts[b])], [q - p for p, q in zip(pts[a], pts[cc])])
            mid = [(pts[a][k] + pts[b][k] + pts[cc][k]) / 3 for k in range(3)]
            if sum(ni * (mi - ci) for ni, mi, ci in zip(n, mid, c)) < 0:
                n = [-x for x in n]
            ln = math.sqrt(sum(x * x for x in n))
            n14 = tuple(round(x / ln * (1 << 14)) for x in n)
            faces.append((n14, plane_value(n14, verts[a])))
        out.append(Mothership(verts, faces))
    return out


VERTEX_AXES = (0, 1, 2, 3, 4, 5)      # each vertex's axis: u, -u, e1, e2, -e1, -e2 (verts' order)
FACE_K = round((1 << 14) / math.sqrt(3))  # a face's normal: its three vertices' axes summed, over sqrt 3


def build_int(d) -> Mothership:
    """A mothership at a station chosen in play (direction d, 1.14, unit: game_ref.planet_lost),
    in integers, as the ARM builds it (motherships.s ms_build): as build, its middle's tangents
    u x ref (ref z, or x near the poles), normalised, and u x e1; a face's normal its vertices'
    axes summed times FACE_K, its offset the normal's value at its first vertex."""
    from .game_ref import idiv, isqrt
    u = tuple(d)
    ref = (0, 0, 1 << 14) if abs(u[2]) < NEAR_POLE else (1 << 14, 0, 0)
    e1 = cross14(u, ref)
    n = isqrt(sum(m16(c, c) for c in e1))
    e1 = tuple(idiv(c << 14, n, 15) for c in e1)
    e2 = cross14(u, e1)
    axes = [u, tuple(-c for c in u), e1, e2, tuple(-c for c in e1), tuple(-c for c in e2)]
    c = [m16(x, MS_RADIUS) >> 14 for x in u]
    verts = [tuple(ci + (m16(a, MS_HALF) >> 14) for ci, a in zip(c, ax)) for ax in axes]
    faces = []
    for a, b, cc in FACES:
        n14 = tuple(m16(axes[a][k] + axes[b][k] + axes[cc][k], FACE_K) >> 14 for k in range(3))
        faces.append((n14, plane_value(n14, verts[a])))
    return Mothership(verts, faces)


NEAR_POLE = round(0.9 * (1 << 14))


def cross14(a, b) -> tuple:
    return ((m16(a[1], b[2]) - m16(a[2], b[1])) >> 14, (m16(a[2], b[0]) - m16(a[0], b[2])) >> 14,
            (m16(a[0], b[1]) - m16(a[1], b[0])) >> 14)


def geom_words(ms: Mothership) -> list[int]:
    """A mothership's octahedron as motherships.s keeps it (its ms_table entry, and the game's
    block's): its 6 vertices, its 8 faces (normal, offset), its centre."""
    return ([c for v in ms.verts for c in v] + [c for n, off in ms.faces for c in (*n, off)]
            + [(a + b) // 2 for a, b in zip(ms.verts[0], ms.verts[1])])


def from_geom(w: list[int]) -> Mothership:
    """geom_words' inverse."""
    return Mothership([tuple(w[3 * k:3 * k + 3]) for k in range(6)],
                      [(tuple(w[18 + 4 * k:21 + 4 * k]), w[21 + 4 * k]) for k in range(8)])


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def plane_value(n, x) -> int:
    return m16(n[0], x[0]) + m16(n[1], x[1]) + m16(n[2], x[2])


def to_camera(pose: dict, p) -> tuple[int, int, int]:
    d = [a - b for a, b in zip(p, pose["eye"])]
    return tuple((m16(d[0], row[0]) + m16(d[1], row[1]) + m16(d[2], row[2])) >> 14 for row in pose["basis"])


def fronts(ms: Mothership, eye) -> list[bool]:
    return [plane_value(n, eye) > offset for n, offset in ms.faces]


FAR = round(2.25 * S)            # beyond this from the eye (a coordinate), nothing is drawn while the
                                 # planetoid is gone (render's CTX_FAR): the products stay in 16 bits


def far_away(pose: dict, p, margin: int = 0) -> bool:
    """With the planetoid gone (pose["far"]), is p (world units) farther than FAR less margin
    from the eye, a coordinate?"""
    return bool(pose.get("far")) and any(abs(a - b) > FAR - margin for a, b in zip(p, pose["eye"]))


def frame_lines(g, pose: dict, ships: list[Mothership], skyline: list[int], present=None,
                white=None) -> tuple[list, list, list]:
    """The motherships' lines for a frame, given the terrain's finished skyline (Y16 a
    column): (yellow lines, green lines, white lines), each (x0, y0, x1, y1) in pixels; only
    those present (present: a flag each, game_ref's Game.present; None: all), and (the planetoid
    gone) not far away (its centre within FAR less its half-height of the eye). A mothership
    white (white: a flag each, game_ref's Game.white: hit, or frantic) has all its edges in the
    white lines, after the others' green."""
    shown = [(present is None or present[s]) and not far_away(pose, centre(ms), MS_HALF)
             for s, ms in enumerate(ships)]
    if above(pose["eye"]):
        skyline = [Y_MAX] * len(skyline)
    front = [fronts(ms, pose["eye"]) if shown[s] else [] for s, ms in enumerate(ships)]
    cam = [[to_camera(pose, v) for v in ms.verts] if shown[s] else [] for s, ms in enumerate(ships)]
    out = {YELLOW: [], GREEN: [], WHITE: []}
    for colour in (YELLOW, GREEN, WHITE):
        for s in range(len(ships)):
            if not shown[s] or bool(white and white[s]) != (colour == WHITE):
                continue
            for a, b, fa, fb, c in EDGES:
                if c != colour and colour != WHITE or not (front[s][fa] or front[s][fb]):
                    continue
                clipped = clip_camera(g, cam[s][a], cam[s][b])
                if clipped is None:
                    continue
                ea, eb = project_point(g, clipped[0]), project_point(g, clipped[1])
                run = None
                for x16, y16 in samples(ea, eb):
                    if y16 < skyline[x16 >> 4] + TOL:
                        run = ((x16, y16) if run is None else run[0], (x16, y16))
                    elif run is not None:
                        out[colour].append(line(run))
                        run = None
                if run is not None:
                    out[colour].append(line(run))
    return out[YELLOW], out[GREEN], out[WHITE]


LOW2 = (MS_RADIUS - MS_HALF) ** 2   # the motherships' lowest point's radius, squared


def above(eye) -> bool:
    """Is the eye (world units) farther from the centre than the motherships' lowest point (the
    vantage)? Then a mothership may be in front of terrain, and is drawn unhidden: below it, no
    mothership is ever in front of terrain, and the terrain hides it by the finished skyline."""
    return m16(eye[0], eye[0]) + m16(eye[1], eye[1]) + m16(eye[2], eye[2]) > LOW2


def centre(ms: Mothership) -> tuple:
    return tuple((a + b) // 2 for a, b in zip(ms.verts[0], ms.verts[1]))


def line(run) -> tuple[int, int, int, int]:
    (xa, ya), (xb, yb) = run
    return xa >> 4, ya >> 4, xb >> 4, yb >> 4


MARKER = 255                    # a line with x0 = MARKER: the colour (its y0) for the lines after it


def marked(groups) -> list:
    """Coloured lines for the frame's list: each group (colour, lines) with lines, after a
    colour marker (MARKER, colour, 0, 0); the host switches colour on one."""
    out = []
    for colour, lines in groups:
        if lines:
            out.append((MARKER, colour, 0, 0))
            out += lines
    return out


def write_asm_tables(dirpath, ships: list[Mothership]) -> None:
    """motherships-tables.s for arm/motherships.s: the edges (shared), then each mothership's
    vertices and faces."""
    from pathlib import Path
    lines = ["@ Generated by phgame.motherships_ref.write_asm_tables: do not edit.",
             f"        .equ    NSHIPS, {len(ships)}",
             f"        .equ    YELLOW_EDGES, {YELLOW_EDGES}",
             f"        .equ    NEDGES, {len(EDGES)}",
             "ms_edges:                               @ vertex a, vertex b, face, face"]
    lines += [f"        .word   {a}, {b}, {fa}, {fb}" for a, b, fa, fb, _ in EDGES]
    lines += [f"        .equ    MS_HALF, {MS_HALF}", f"        .equ    MS_LOW2, {LOW2}",
              f"        .equ    MS_CULL, {MS_HALF * 4900}  @ the radius times at least the side planes' normals"]
    lines.append("ms_table:                               @ each: 6 vertices, 8 faces (normal, offset), centre")
    for ms in ships:
        lines.append("        .word   " + ", ".join(str(c) for v in ms.verts for c in v))
        lines.append("        .word   " + ", ".join(str(c) for n, off in ms.faces for c in (*n, off)))
        lines.append("        .word   " + ", ".join(str((a + b) // 2) for a, b in zip(ms.verts[0], ms.verts[1])))
    Path(dirpath).mkdir(parents=True, exist_ok=True)
    (Path(dirpath) / "motherships-tables.s").write_text("\n".join(lines) + "\n")
