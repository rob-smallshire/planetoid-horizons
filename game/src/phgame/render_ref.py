"""The terrain renderer, in integers, exactly as the ARM will do it.

This is the reference the ARM code is tested against, bit for bit. It
follows labs' float horizon-owner algorithm (labs/geometry/src/phgeom/hlr.py)
at MODE 2 resolution, using only operations the ARM1 has, or that our
routines provide:

* signed 16x16 multiplies (quarter squares), 32-bit adds and arithmetic
  shifts;
* a truncating 32/16 division.

Units: the world has 8192 per R. Basis vectors are 1.14. Screen
coordinates are 1/16 pixel on the 160x256 MODE 2 screen (y down).

Per frame:

1. Back-face cull: a face is front if n.eye > offset (n in 1.14).
2. Candidate edges: those with a front face. Transform their vertices to
   camera space, clip to the near plane and project. Clip to the screen.
3. Groups: the front faces of each pyramid together, and each core facet
   alone. Order them by squared distance (pyramids by apex, core facets by
   their farthest vertex), ties by group index.
4. Skyline, per group:
   a. Sample each new drawable edge, one sample per major-axis pixel. A
      sample is visible if it lies above the column's skyline plus a
      tolerance, or (owner test) in front of the plane of the face that
      set that skyline.
   b. Raise the skyline with all the group's edges, and record the owner.
5. Each run of visible samples becomes a line, from its first sample to its
   last, in pixels.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

W, H = 160, 256
SUB = 16  # sub-pixel units per pixel
X_MAX, Y_MAX = W * SUB, H * SUB  # exclusive
TOL = SUB // 2  # half a pixel
ASPECT = 320 / 256  # labs' NDC aspect (its 320x256 screen)
IZ_K = 1 << 21  # iz = IZ_K // z: <= 25575 at the near plane, so it fits the 16-bit multiply
UV_BITS = 12  # ray directions u' = x/z, v' = y/z in 1.12


def m16(a: int, b: int) -> int:
    """A product the ARM forms with the quarter-squares multiply: both operands 16-bit signed."""
    assert -32767 <= a <= 32767 and -32767 <= b <= 32767, (a, b)
    return a * b


def idiv(n: int, d: int, bits: int) -> int:
    """Truncating division (towards zero), as the ARM's udiv<bits> does it.

    The quotient's magnitude must fit ``bits`` bits (arm/udiv.s: 16, 15, 12, 5).
    """
    assert -(1 << 31) < n < (1 << 31) and 0 < abs(d) <= 32767, (n, d)
    q = abs(n) // abs(d)
    assert q < (1 << bits), (n, d, bits)
    return q if (n >= 0) == (d > 0) else -q


def frac15(num: int, den: int) -> int:
    """num / den as 0.15, for 0 <= num < den < 2^31: both halved until den fits 16 bits.

    At most 32767: halving can make num equal den.
    """
    assert 0 <= num < den < (1 << 31), (num, den)
    while den > 32767:
        num >>= 1
        den >>= 1
    return min(32767, idiv(num << 15, den, 16))


@dataclass
class Geometry:
    scale: int
    unit: int
    vertices: list
    faces: list
    edges: list
    pyramids: list
    poses: list
    fx: int
    fy: int
    znear: int
    rfx: int = 0  # 2^24 / fx: (X16 - 1280) * rfx >> 12 = u' in 1.12
    rfy: int = 0
    bins: list = None  # spatial bins (make_bins): faces, edges and a bounding sphere each
    face_spheres: list = None  # per face (make_face_spheres): centre, rl_side, rl_bottom

    @classmethod
    def load(cls, filepath: Path) -> "Geometry":
        d = json.loads(Path(filepath).read_text())
        tan_h = math.tan(math.radians(d["camera"]["hfov_deg"]) / 2)
        fx = round(SUB * (W / 2) / tan_h)
        fy = round(SUB * (H / 2) * ASPECT / tan_h)
        znear = round(d["camera"]["near"] * d["scale"])
        g = cls(d["scale"], d["unit"], d["vertices"], d["faces"], d["edges"], d["pyramids"], d["poses"],
                fx, fy, znear, round((1 << 24) / fx), round((1 << 24) / fy))
        g.bins = make_bins(g)
        g.face_spheres = make_face_spheres(g)
        return g


BIN_CELLS = 4  # per cube face edge: 6 * 4 * 4 = 96 bins
BIN_MARGIN = 16  # world units added to each radius, for the transform's rounding


def make_bins(g: "Geometry", n: int = BIN_CELLS) -> list[dict]:
    """Faces by cube-map cell of their centroid's direction; each edge in its first face's bin.

    Each bin's sphere holds all its faces' vertices. ``rl`` is the radius times the
    length of each frustum plane's normal (near, left/right, top/bottom), rounded up,
    so a centre whose side is below -rl has every vertex outside that plane.
    """
    cells: dict[tuple, list[int]] = {}
    for fi, f in enumerate(g.faces):
        vs = [g.vertices[v] for v in f["vertices"]]
        c = [sum(v[k] for v in vs) / len(vs) for k in range(3)]
        axis = max(range(3), key=lambda k: abs(c[k]))
        sign = c[axis] > 0
        u_, v_ = [c[k] / abs(c[axis]) for k in range(3) if k != axis]
        cell = (axis, sign, min(n - 1, int((u_ + 1) / 2 * n)), min(n - 1, int((v_ + 1) / 2 * n)))
        cells.setdefault(cell, []).append(fi)
    bins = []
    for cell in sorted(cells):
        faces = cells[cell]
        vids = sorted({v for fi in faces for v in g.faces[fi]["vertices"]})
        centre = [round(sum(g.vertices[v][k] for v in vids) / len(vids)) for k in range(3)]
        r = max(math.dist(centre, g.vertices[v]) for v in vids) + BIN_MARGIN
        # each edge in one bin, its first face's: an edge in view has both faces' bins in view
        edges = sorted({e for fi in faces for e in g.faces[fi]["edges"] if g.edges[e]["faces"][0] == fi})
        rl = (math.ceil(r), math.ceil(r * math.hypot(g.fx, 1280)), math.ceil(r * math.hypot(g.fy, 2048)))
        # the horizon cone: every face's n.eye is at most a.eye + spread * |eye|, and its
        # offset at least the smallest, so a.eye + spread * |eye| <= least << 14 means
        # no face in the bin faces the eye
        ns = [g.faces[fi]["normal"] for fi in faces]
        m = [sum(nv[k] for nv in ns) for k in range(3)]
        a = [round(x * 16384 / math.hypot(*m)) for x in m]
        spread = math.ceil(max(math.dist(a, nv) for nv in ns))
        least = min(g.faces[fi]["offset"] for fi in faces)
        bins.append(dict(faces=faces, edges=edges, centre=centre, rl=rl, axis=a, spread=spread, least=least))
    return bins


FACE_MARGIN = 64  # world units added to a face's radius: the transform's and the planes' rounding


def make_face_spheres(g: "Geometry") -> list[tuple]:
    """Each face's bounding sphere, as (centre, rl_side, rl_bottom): the radius times the
    length of the left/right and bottom planes' normals, rounded up."""
    out = []
    side, bottom = max(math.hypot(g.fx, 1280), math.hypot(g.fx, 1279)), math.hypot(g.fy, 2047)
    for f in g.faces:
        vs = [g.vertices[v] for v in f["vertices"]]
        c = [round(sum(v[k] for v in vs) / len(vs)) for k in range(3)]
        r = max(math.dist(c, v) for v in vs) + FACE_MARGIN
        out.append((c, math.ceil(r * side), math.ceil(r * bottom)))
    return out


def side_planes(g: "Geometry", pose: dict) -> list[tuple]:
    """The left, right and bottom frustum planes in world space, as (w, k) with
    w.p - k = the side of world point p (frustum_sides' left, right and bottom, to rounding)."""
    row0, row1, row2 = pose["basis"]
    ws = [[(m16(g.fx, row0[j]) + m16(1280, row2[j])) >> 14 for j in range(3)],
          [(m16(-g.fx, row0[j]) + m16(1279, row2[j])) >> 14 for j in range(3)],
          [(m16(g.fy, row1[j]) + m16(2047, row2[j])) >> 14 for j in range(3)]]
    return [(w, sum(m16(w[j], pose["eye"][j]) for j in range(3))) for w in ws]


def face_outside(g: "Geometry", fi: int, straddles: int, planes: list[tuple]) -> bool:
    """Is the face's sphere outside one of the side planes its bin straddles (bit 0 left,
    1 right, 2 bottom)? Then every vertex of it is, and its edges need not be looked at."""
    c, rl_side, rl_bottom = g.face_spheres[fi]
    for bit, (w, k), rl in zip((1, 2, 4), planes, (rl_side, rl_side, rl_bottom)):
        if straddles & bit and m16(w[0], c[0]) + m16(w[1], c[1]) + m16(w[2], c[2]) - k < -rl:
            return True
    return False


def eye_length(eye) -> int:
    """|eye| rounded up: the integer square root of eye.eye, plus one."""
    return math.isqrt(sum(m16(c, c) for c in eye)) + 1


def bin_beyond_horizon(b: dict, eye, length: int) -> bool:
    """No face in the bin faces the eye (make_bins' cone), by three multiplies and one."""
    ax, ay, az = b["axis"]
    return m16(ax, eye[0]) + m16(ay, eye[1]) + m16(az, eye[2]) + m16(b["spread"], length) <= b["least"] << 14


@dataclass
class FrameStats:
    bins: int = 0
    front_faces: int = 0
    candidate_edges: int = 0
    projected_vertices: int = 0
    groups: int = 0
    samples: int = 0
    owner_tests: int = 0
    lines: int = 0


def frustum_sides(g: "Geometry", c) -> tuple[int, ...]:
    """A camera-space point's distances inside the five clip planes (>= 0: inside).

    Near: z >= znear. The screen: X16 = 1280 + fx x / z in [0, 2559] and
    Y16 = 2048 - fy y / z in [g.top, 4095], times z > 0 (g.top: 0, or 1024 while the HUD
    shows: hud_ref).
    """
    x, y, z = c
    fxx, fyy = m16(g.fx, x), m16(g.fy, y)
    top = getattr(g, "top", 0)                  # the screen's top, Y16 (0, or 1024 below the HUD)
    return (z - g.znear, m16(1280, z) + fxx, m16(1279, z) - fxx, m16(2048 - top, z) - fyy, m16(2047, z) + fyy)


def clip_camera(g: "Geometry", a, b):
    """Clip a camera-space segment to the view: (a', b', a_moved, b_moved), or None.

    First the trivial cases from the ends' sides (cached per vertex on the ARM):
    both outside one plane, nothing left; both inside all, unchanged. Only
    the rest go plane by plane.
    """
    sides_a, sides_b = frustum_sides(g, a), frustum_sides(g, b)
    if any(x < 0 and y < 0 for x, y in zip(sides_a, sides_b)):
        return None
    if min(sides_a + sides_b) >= 0:
        return a, b, False, False
    moved_a = moved_b = False
    for k in range(5):
        sa, sb = frustum_sides(g, a)[k], frustum_sides(g, b)[k]
        if sa < 0 and sb < 0:
            return None
        if sa >= 0 and sb >= 0:
            continue
        if sa < 0:  # move a towards b (to b itself if b is on the plane)
            a = b if sb == 0 else tuple(pa + (m16(pb - pa, frac15(-sa, sb - sa)) >> 15) for pa, pb in zip(a, b))
            moved_a = True
        else:
            b = a if sa == 0 else tuple(pb + (m16(pa - pb, frac15(-sb, sa - sb)) >> 15) for pa, pb in zip(a, b))
            moved_b = True
    return a, b, moved_a, moved_b


def samples(a, b):
    """One sample per major-axis pixel from a towards b, then b itself: (x, y) in sub-pixels.
    (a and b may carry iz as a third value; it is ignored here.)

    The minor axis steps by a DDA: one division per edge, then integer error terms.
    """
    (xa, ya), (xb, yb) = a[:2], b[:2]
    dx, dy = xb - xa, yb - ya
    out = []
    if abs(dx) >= abs(dy):
        n = abs(dx) // SUB
        sx = SUB if dx >= 0 else -SUB
        step = idiv(dy * SUB, abs(dx), 5) if dx else 0           # whole minor step per sample
        rem = abs(dy * SUB) - abs(step) * abs(dx) if dx else 0  # and its remainder
        sy = 1 if dy >= 0 else -1
        x, y, err = xa, ya, 0
        for _ in range(n + 1):
            out.append((x, y))
            x += sx
            y += step
            err += rem
            if err >= abs(dx):
                err -= abs(dx)
                y += sy
    else:
        n = abs(dy) // SUB
        sy = SUB if dy >= 0 else -SUB
        step = idiv(dx * SUB, abs(dy), 5)
        rem = abs(dx * SUB) - abs(step) * abs(dy)
        sx = 1 if dx >= 0 else -1
        x, y, err = xa, ya, 0
        for _ in range(n + 1):
            out.append((x, y))
            y += sy
            x += step
            err += rem
            if err >= abs(dy):
                err -= abs(dy)
                x += sx
    if out[-1] != (xb, yb):
        out.append((xb, yb))
    return out


def project_point(g: Geometry, c) -> tuple[int, int, int]:
    """A camera-space point -> (X16, Y16, iz), with one division.

    z (at least znear) is normalised to z' = z << s in [16384, 32768), and
    rz = 2^29 / z' has 15 bits whatever the distance. Then x / z in 1.14 is
    x rz >> (15 - s), and iz = 2^21 / z is rz << s >> 8.
    """
    x, y, z = c
    z = max(z, g.znear)
    assert z < 32768, z
    s = 0
    while z << s < 16384:
        s += 1
    rz = min(32767, idiv(1 << 29, z << s, 16))
    u = m16(x, rz) >> (15 - s)
    v = m16(y, rz) >> (15 - s)
    return (min(X_MAX - 1, max(0, 1280 + (m16(g.fx, u) >> 14))),
            min(Y_MAX - 1, max(0, 2048 - (m16(g.fy, v) >> 14))),
            (rz << s) >> 8)


def project_edges(g: Geometry, pose: dict, st: FrameStats | None = None, use_bins: bool = True):
    """Stages 1 and 2: front faces, and each visible candidate edge's screen ends.

    Returns (front, screen): front[face] is a bool; screen[edge] is
    ((xa, ya, iza), (xb, yb, izb)) in sub-pixels and 1/z, ends in the edge's
    own vertex order.
    """
    st = st or FrameStats()
    ex, ey, ez = pose["eye"]
    (rx, ry, rz), (ux, uy, uz), (fx_, fy_, fz_) = pose["basis"]
    sh = 14  # basis is 1.14

    def to_cam_point(p):
        dx, dy, dz = p[0] - ex, p[1] - ey, p[2] - ez
        return ((m16(dx, rx) + m16(dy, ry) + m16(dz, rz)) >> sh,
                (m16(dx, ux) + m16(dy, uy) + m16(dz, uz)) >> sh,
                (m16(dx, fx_) + m16(dy, fy_) + m16(dz, fz_)) >> sh)

    # 0. spatial bins: beyond the horizon (no front face), or outside the frustum
    # (use_bins=False: every face)
    if use_bins:
        visible = []
        length = eye_length(pose["eye"])
        for b in g.bins:
            if bin_beyond_horizon(b, pose["eye"], length):
                continue
            sides = frustum_sides(g, to_cam_point(b["centre"]))
            rl = b["rl"]
            if all(sd >= -lim for sd, lim in zip(sides, (rl[0], rl[1], rl[1], rl[2], rl[2]))):
                straddles = (sides[1] < rl[1]) | (sides[2] < rl[1]) << 1 | (sides[4] < rl[2]) << 2
                visible.append((b, straddles))
        face_bins = [(fi, s) for b, s in visible for fi in b["faces"]]
        face_ids = [fi for fi, _ in face_bins]
        st.bins = len(visible)
    else:
        face_bins = [(fi, 0) for fi in range(len(g.faces))]
        face_ids = range(len(g.faces))

    # 1. back-face cull (faces in culled bins count as not front)
    front = [False] * len(g.faces)
    for fi in face_ids:
        f = g.faces[fi]
        front[fi] = m16(f["normal"][0], ex) + m16(f["normal"][1], ey) + m16(f["normal"][2], ez) > f["offset"] << sh
    st.front_faces = sum(front)
    # the candidate edges: the front faces' (an edge whose other face's bin is outside
    # the frustum has both ends outside one plane, and is rejected at once), less those of
    # faces outside a side plane (each such face's edges have both ends outside it)
    planes = side_planes(g, pose)
    kept = [fi for fi, s in face_bins if front[fi] and not (s and face_outside(g, fi, s, planes))]
    edge_ids = sorted({e for fi in kept for e in g.faces[fi]["edges"]})

    # 2. candidate edges, camera space, near clip, projection, screen clip
    cam: dict[int, tuple[int, int, int]] = {}

    def to_cam(v):
        c = cam.get(v)
        if c is None:
            c = cam[v] = to_cam_point(g.vertices[v])
        return c

    def project(c):
        return project_point(g, c)

    projected: dict[int, tuple] = {}  # vertex -> screen point, for unclipped ends

    def project_vertex(v):
        p = projected.get(v)
        if p is None:
            p = projected[v] = project(to_cam(v))
        return p

    screen: dict[int, tuple] = {}  # edge -> ((xa, ya, iza), (xb, yb, izb))
    for i in edge_ids:
        e = g.edges[i]
        f0, f1 = e["faces"]
        if not (front[f0] or front[f1]):
            continue
        st.candidate_edges += 1
        va, vb = e["v"]
        clipped = clip_camera(g, to_cam(va), to_cam(vb))
        if clipped is None:
            continue
        a, b, moved_a, moved_b = clipped
        screen[i] = (project(a) if moved_a else project_vertex(va), project(b) if moved_b else project_vertex(vb))
    st.projected_vertices = len(projected)

    return front, screen


def render_frame(g: Geometry, pose: dict, owner_test: bool = True, stats: FrameStats | None = None,
                 use_bins: bool = True, skyline: list | None = None):
    """The frame's lines, as (x0, y0, x1, y1) in pixels. (skyline: given, it is made the
    finished skyline, Y16 a column.)"""
    st = stats or FrameStats()
    ex, ey, ez = pose["eye"]
    front, screen = project_edges(g, pose, st, use_bins)

    # 3. groups in order
    groups: dict[int, list[int]] = {}
    for fi, f in enumerate(g.faces):
        if front[fi]:
            gid = f["pyramid"] if not f["core"] else len(g.pyramids) + fi
            groups.setdefault(gid, []).append(fi)

    def d2(p):
        dx, dy, dz = p[0] - ex, p[1] - ey, p[2] - ez
        return m16(dx, dx) + m16(dy, dy) + m16(dz, dz)

    def key(gid):
        if gid < len(g.pyramids):
            return d2(g.pyramids[gid]["apex"])
        return max(d2(g.vertices[v]) for v in g.faces[gid - len(g.pyramids)]["vertices"])

    # only groups with an edge on screen can draw or raise anything
    on_screen = {gid for gid, fs in groups.items() if any(e in screen for f in fs for e in g.faces[f]["edges"])}
    order = sorted(on_screen, key=lambda gid: (key(gid), gid))
    st.groups = len(order)

    # 4. skyline
    horizon = [Y_MAX] * W
    owner = [-1] * W
    done: set[int] = set()
    raised: set[int] = set()  # raising the skyline with an edge a second time changes nothing
    lines = []
    planes: dict[int, tuple] = {}  # owner face -> camera-space plane, made when first needed

    for gid in order:
        gfaces = groups[gid]
        g_edges = sorted({e for f in gfaces for e in g.faces[f]["edges"] if e in screen})
        for i in g_edges:
            if i in done:
                continue
            done.add(i)
            if not g.edges[i]["drawable"]:
                continue
            ea, eb = screen[i]
            ss = samples(ea, eb)
            st.samples += len(ss)
            vis = []
            for x16, y16 in ss:
                c = x16 >> 4
                v = y16 < horizon[c] + TOL
                if not v and owner_test and owner[c] >= 0:
                    v = owner_visible(g, planes, owner[c], pose, ea, eb, x16, y16, st)
                vis.append(v)
            k = 0
            while k < len(ss):
                if vis[k]:
                    j = k
                    while j + 1 < len(ss) and vis[j + 1]:
                        j += 1
                    (xa, ya), (xb, yb) = ss[k], ss[j]
                    lines.append((xa >> 4, ya >> 4, xb >> 4, yb >> 4))
                    k = j + 1
                else:
                    k += 1
        for i in g_edges:
            if i in raised:
                continue
            raised.add(i)
            ef = [f for f in g.edges[i]["faces"] if f in gfaces]
            f_own = ef[0] if ef else gfaces[0]
            for x16, y16 in samples(*screen[i]):
                c = x16 >> 4
                if y16 < horizon[c]:
                    horizon[c] = y16
                    owner[c] = f_own
    st.lines = len(lines)
    if skyline is not None:
        skyline[:] = horizon
    return lines


def camera_plane(g: Geometry, face: int, pose: dict) -> tuple[int, int, int, int]:
    """Face's plane in camera space: n_c (1.14) and d_c (world units), with n_c.P = d_c on it.

    The world plane n.p = offset with p = eye + B^T P gives (B n).P = offset - n.eye.
    """
    n, off = g.faces[face]["normal"], g.faces[face]["offset"]
    ex, ey, ez = pose["eye"]
    ncx, ncy, ncz = ((m16(b[0], n[0]) + m16(b[1], n[1]) + m16(b[2], n[2])) >> 14 for b in pose["basis"])
    d = off - ((m16(n[0], ex) + m16(n[1], ey) + m16(n[2], ez)) >> 14)
    return ncx, ncy, ncz, d


def end_side(plane: tuple, x16: int, y16: int, iz: int, g: Geometry) -> int:
    """The face's plane side of a screen point with 1/z, in 1.21: h / z for the camera-space
    point, h = n_c.P - d_c (>= 0: on the eye's side, so the face cannot hide it).

    Dividing n_c.P - d_c by z > 0 gives n_c.(u', v', 1) - d_c / z: the point's
    ray direction and 1/z, both on the screen. n_c (1.14) times u' (1.12),
    shifted right 5, and d_c times iz (= 2^21 / z).
    """
    ncx, ncy, ncz, d = plane
    u = m16(x16 - 1280, g.rfx) >> 12
    v = m16(2048 - y16, g.rfy) >> 12
    return ((m16(ncx, u) + m16(ncy, v) + (ncz << UV_BITS)) >> 5) - m16(d, iz)


def owner_cut(g: Geometry, plane: tuple, ea, eb) -> tuple[int, int]:
    """The samples of edge ea-eb the face cannot hide, as lo <= m <= hi, m being the
    sample's distance from ea along the major axis.

    h / z is affine along the edge in the screen (1/z is, and so is the point
    times 1/z), so the side at major-axis distance m of M is
    ((M - m) sa + m sb) / M from the ends' sides: one crossing at most.
    """
    sa, sb = end_side(plane, *ea, g), end_side(plane, *eb, g)
    big_m = max(abs(eb[0] - ea[0]), abs(eb[1] - ea[1]))
    if sa >= 0 and sb >= 0:
        return 0, 1 << 30
    if (sa < 0 and sb < 0) or big_m == 0:
        return 1, 0
    if sa >= 0:  # from a up to the crossing
        return 0, m16(big_m, frac15(sa, sa - sb)) >> 15
    return big_m - (m16(big_m, frac15(sb, sb - sa)) >> 15), 1 << 30


def owner_visible(g: Geometry, planes: dict, face: int, pose: dict, ea, eb, x16: int, y16: int,
                  st: FrameStats) -> bool:
    """Is the sample on the eye's side of the face's plane, so that the face cannot hide it?"""
    st.owner_tests += 1
    pl = planes.get(face)
    if pl is None:
        pl = planes[face] = camera_plane(g, face, pose)
    lo, hi = owner_cut(g, pl, ea, eb)
    if abs(eb[0] - ea[0]) >= abs(eb[1] - ea[1]):
        m = abs(x16 - ea[0])
    else:
        m = abs(y16 - ea[1])
    return lo <= m <= hi


def rasterise(lines) -> set[tuple[int, int]]:
    """Pixels of 1-pixel lines (a simple DDA, for comparing line sets)."""
    px = set()
    for x0, y0, x1, y1 in lines:
        n = max(abs(x1 - x0), abs(y1 - y0))
        for k in range(n + 1):
            t = k / n if n else 0
            px.add((round(x0 + (x1 - x0) * t), round(y0 + (y1 - y0) * t)))
    return px


def read_line_lists(filepath: Path) -> list[list[tuple]]:
    data = Path(filepath).read_bytes()
    i, out = 0, []
    while i < len(data):
        n = data[i]
        out.append([tuple(data[i + 1 + 4 * k:i + 5 + 4 * k]) for k in range(n)])
        i += 1 + 4 * n
    return out
