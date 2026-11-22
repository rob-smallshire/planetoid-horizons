"""Game objects and a whole-scene line budget.

Adds to the terrain everything else the 6502 must draw each frame:

* the player's ship: a small convex wedge, ahead of the chase camera;
* raiders: octahedra;
* motherships: inverted Thargoid-style octagonal frusta above the
  atmosphere;
* humans: an inverted L on the surface (two short lines).

Convex objects are back-face culled. Terrain occludes objects (a raider
behind a mountain is hidden), computed exactly by ray casting. Objects do not
occlude terrain or each other: wireframe overlap, as in Elite. Each visible
run is costed for several screen modes with the same structural line model
as ``budget.py``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .budget import SCREENS, Camera, Screen, _look_at, _ray_occluded
from .hlr import _project_edge
from .rng import Rng
from .sampling import tangent_frame
from .validate import Brep

# ---------------------------------------------------------------------------
# Shapes (unit size, local frame: x forward, y left, z up)
# ---------------------------------------------------------------------------


@dataclass
class Shape:
    name: str
    vertices: np.ndarray  # (n, 3)
    faces: list[list[int]]  # CCW seen from outside; empty -> no culling
    edges: list[tuple[int, int]] = field(default_factory=list)

    def __post_init__(self):
        if not self.edges:
            es = set()
            for f in self.faces:
                for i in range(len(f)):
                    a, b = f[i], f[(i + 1) % len(f)]
                    es.add((min(a, b), max(a, b)))
            self.edges = sorted(es)


def octahedron() -> Shape:
    v = np.array([[1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1]], float)
    f = [[0, 2, 4], [2, 1, 4], [1, 3, 4], [3, 0, 4], [2, 0, 5], [1, 2, 5], [3, 1, 5], [0, 3, 5]]
    return Shape("raider", v, f)


def mothership() -> Shape:
    """Octagonal frustum, wide octagon underneath (an inverted Thargoid)."""
    n = 8
    top = [(0.55 * math.cos(2 * math.pi * k / n), 0.55 * math.sin(2 * math.pi * k / n), 0.25) for k in range(n)]
    bot = [(1.0 * math.cos(2 * math.pi * k / n), 1.0 * math.sin(2 * math.pi * k / n), -0.25) for k in range(n)]
    v = np.array(top + bot, float)
    faces = [list(range(n)), list(range(2 * n - 1, n - 1, -1))]
    for k in range(n):
        k1 = (k + 1) % n
        faces.append([k, n + k, n + k1, k1])
    return Shape("mothership", v, faces)


def player_ship() -> Shape:
    """A flattened arrowhead: nose plus a wide hexagonal tail."""
    tail = [(-1.0, 0.45 * math.cos(a), 0.18 * math.sin(a)) for a in np.linspace(0, 2 * math.pi, 7)[:-1]]
    v = np.array([(1.0, 0.0, 0.0)] + tail, float)
    faces = [[0, 1 + k, 1 + (k + 1) % 6] for k in range(6)]
    faces.append([1 + k for k in range(6)][::-1])
    return Shape("ship", v, faces)


def human() -> Shape:
    """Inverted L: a radial stalk with a short arm at the top. Not culled."""
    v = np.array([(0, 0, 0), (0, 0, 1), (0.45, 0, 1)], float)
    return Shape("human", v, [], [(0, 1), (1, 2)])


@dataclass
class Placed:
    shape: Shape
    category: str
    world: np.ndarray  # (n, 3) vertices in world space

    @staticmethod
    def place(shape: Shape, category: str, centre, forward, up, size: float) -> "Placed":
        up = up / np.linalg.norm(up)
        fwd = forward - (forward @ up) * up
        fwd /= np.linalg.norm(fwd)
        left = np.cross(up, fwd)
        m = np.stack([fwd, left, up], axis=1)  # local -> world
        return Placed(shape, category, centre + size * shape.vertices @ m.T)


# ---------------------------------------------------------------------------
# Scenarios
# ---------------------------------------------------------------------------

SIZES = {"ship": 0.022, "raider": 0.012, "mothership": 0.07, "human": 0.010}  # in R


def _surface_point(model, d):
    d = d / np.linalg.norm(d)
    return float(model.radius(d[None])[0]) * d


def scatter_objects(brep: Brep, rng: Rng, raiders=16, motherships=4, humans=20) -> list[Placed]:
    """Patrol: objects scattered over the whole planet."""
    R = float(brep.raw["scene"]["reference_radius"])
    model = brep.radial_model()
    out = []
    for _ in range(raiders):
        d = np.array(rng.unit_vector())
        f, _ = tangent_frame(d, rng.uniform(0, 2 * math.pi))
        out.append(Placed.place(octahedron(), "raider", rng.uniform(1.10, 1.30) * R * d, f, d, SIZES["raider"] * R))
    for _ in range(motherships):
        d = np.array(rng.unit_vector())
        f, _ = tangent_frame(d, rng.uniform(0, 2 * math.pi))
        out.append(Placed.place(mothership(), "mothership", rng.uniform(1.6, 1.7) * R * d, f, d, SIZES["mothership"] * R))
    for _ in range(humans):
        d = np.array(rng.unit_vector())
        f, _ = tangent_frame(d, rng.uniform(0, 2 * math.pi))
        p = _surface_point(model, d)
        out.append(Placed.place(human(), "human", p, f, d, SIZES["human"] * R))
    return out


def attack_objects(brep: Brep, rng: Rng, start, heading, along: float, raiders=6) -> list[Placed]:
    """Attack: a cluster of raiders, a mothership and humans just ahead of the
    ship's position ``along`` (radians) on its great circle."""
    R = float(brep.raw["scene"]["reference_radius"])
    model = brep.radial_model()
    out = []

    def at(angle, lateral):
        d = math.cos(angle) * start + math.sin(angle) * heading
        side = np.cross(start, heading)
        d = d + lateral * side
        return d / np.linalg.norm(d)

    for _ in range(raiders):
        d = at(along + rng.uniform(0.15, 0.45), rng.uniform(-0.15, 0.15))
        f, _ = tangent_frame(d, rng.uniform(0, 2 * math.pi))
        out.append(Placed.place(octahedron(), "raider", rng.uniform(1.10, 1.25) * R * d, f, d, SIZES["raider"] * R))
    d = at(along + 0.7, 0.0)
    f, _ = tangent_frame(d, 0.3)
    out.append(Placed.place(mothership(), "mothership", 1.65 * R * d, f, d, SIZES["mothership"] * R))
    for _ in range(4):
        d = at(along + rng.uniform(0.1, 0.4), rng.uniform(-0.1, 0.1))
        f, _ = tangent_frame(d, rng.uniform(0, 2 * math.pi))
        out.append(Placed.place(human(), "human", _surface_point(model, d), f, d, SIZES["human"] * R))
    return out


# ---------------------------------------------------------------------------
# Screen modes and line costs
# ---------------------------------------------------------------------------


@dataclass
class Mode:
    """A BBC screen mode with a line-drawing cost model derived from NJ's
    unrolled routines (``budget.py``): shallow lines cost a 5-cycle step per
    pixel within a byte, ~31 cycles per byte crossing and ~39 per y step;
    steep lines ~30 per pixel plus ~15 per x step."""

    name: str
    screen: Screen
    pixels_per_byte: int
    screen_kb: int
    colours: str
    measured: bool  # True if the counts are read off NJ's routine for this mode

    def line_cycles(self, dx: float, dy: float, setup: float = 300.0) -> float:
        if self.pixels_per_byte == 8:  # MODE 4: NJ linedraw4
            return setup + (9 * dx + 37 * dy if dx >= dy else 28 * dy + 13 * dx)
        per_dx = 5 + 31 / self.pixels_per_byte
        return setup + (per_dx * dx + 39 * dy if dx >= dy else 30 * dy + 15 * dx)

    def sprite_cycles(self, w_px: float, h_px: float, setup: float = 150.0) -> float:
        """A pre-shifted, masked sprite of the object's projected bounding box:
        per byte LDA (src),Y : AND mask : ORA (scr),Y ... ~20 cycles, plus
        ~15 per row for the address step and ~150 setup (our estimate)."""
        bytes_per_row = math.ceil(max(1.0, w_px) / self.pixels_per_byte) + 1
        rows = max(1.0, h_px)
        return setup + rows * (15 + 20 * bytes_per_row)

    @property
    def playfield_clear_cycles(self) -> float:
        bytes_per_row = 40 if self.screen_kb == 10 else 80
        return bytes_per_row * 192 * 5


MODES = [
    Mode("MODE 5", SCREENS[1], 4, 10, "4 colours, 160x256", True),
    Mode("MODE 4", SCREENS[0], 8, 10, "2 colours, 320x256", True),
    Mode("MODE 1", SCREENS[0], 4, 20, "4 colours, 320x256", False),
    Mode("MODE 2", SCREENS[1], 2, 20, "8 colours (+8 flashing), 160x256", False),
]

CATEGORIES = ("terrain", "ship", "raider", "mothership", "human")


@dataclass
class SceneFrame:
    runs: dict[str, int]  # category -> visible runs
    cycles: dict[str, dict[str, float]]  # mode -> category -> line cycles
    sprite_cycles: dict[str, dict[str, float]]  # mode -> category -> cycles if objects were sprites
    sprites: dict[str, int]  # category -> visible objects


def _visible_runs(samples_list, eye, occ_tris):
    """Exact terrain occlusion of sampled segments; returns per segment the
    list of visible runs as (ndc0, ndc1)."""
    if not samples_list:
        return []
    allw = np.vstack([s.world for s in samples_list])
    occ = _ray_occluded(eye, allw, *occ_tris)
    out, off = [], 0
    for s in samples_list:
        n = len(s.world)
        vis = ~occ[off:off + n]
        off += n
        padded = np.concatenate([[False], vis, [False]])
        starts = np.nonzero(padded[1:] & ~padded[:-1])[0]
        ends = np.nonzero(~padded[1:] & padded[:-1])[0]
        out.append([(s.ndc[a], s.ndc[b - 1]) for a, b in zip(starts, ends)])
    return out


def measure_scene(brep: Brep, cam: Camera, scenario: str = "patrol", frames: int = 60, seed: int = 7,
                  record: bool = False):
    R = float(brep.raw["scene"]["reference_radius"])
    P = brep.vertices
    W, H = SCREENS[0].width, SCREENS[0].height
    aspect = W / H
    tan_h = math.tan(math.radians(cam.hfov_deg) / 2)
    faces = brep.faces
    is_core = np.array([f["source"]["kind"] == "core" for f in faces])
    normals = np.array([brep.planes[f["plane"]]["normal"] for f in faces])
    offsets = np.array([brep.planes[f["plane"]]["offset"] for f in faces])
    drawable = [not (is_core[e["faces"][0]] and is_core[e["faces"][1]]) for e in brep.edges]
    T = brep.tri_indices
    TA, TB, TC = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    TN = np.cross(TB - TA, TC - TA)

    rng = Rng(seed)
    start = np.array(rng.unit_vector())
    heading, _ = tangent_frame(start, rng.uniform(0, 2 * math.pi))
    obj_rng = Rng(seed + 1)
    static = scatter_objects(brep, obj_rng) if scenario == "patrol" else []

    results: list[SceneFrame] = []
    recorded = []
    for k in range(frames):
        s = 2 * math.pi * k / frames
        up_dir = math.cos(s) * start + math.sin(s) * heading
        fwd = -math.sin(s) * start + math.cos(s) * heading
        ship = cam.altitude * R * up_dir
        eye = ship - cam.back * R * fwd + cam.up * R * up_dir
        target = ship + cam.ahead * R * fwd - cam.look_drop * R * up_dir
        basis = _look_at(eye, target, up_dir)

        objs = list(static)
        if scenario == "attack":
            objs += attack_objects(brep, Rng(seed * 1000 + k // 15), start, heading, s)
        objs.append(Placed.place(player_ship(), "ship", ship, fwd, up_dir, SIZES["ship"] * R))

        tri_front = ((TA - eye) * TN).sum(1) < 0
        occ_tris = (TA[tri_front], (TB - TA)[tri_front], (TC - TA)[tri_front])

        segs, cats, seg_obj = [], [], []
        front = normals @ eye - offsets > 0
        for i, e in enumerate(brep.edges):
            if drawable[i] and (front[e["faces"][0]] or front[e["faces"][1]]):
                es = _project_edge(P[e["v"][0]], P[e["v"][1]], eye, basis, tan_h, aspect, cam.near * R)
                if es is not None:
                    segs.append(es)
                    cats.append("terrain")
                    seg_obj.append(-1)
        for oi, o in enumerate(objs):
            if o.shape.faces:
                c = o.world.mean(axis=0)
                ff = []
                for f in o.shape.faces:
                    a, b, cc = o.world[f[0]], o.world[f[1]], o.world[f[2]]
                    n = np.cross(b - a, cc - a)
                    if n @ (a - c) < 0:
                        n = -n  # guard against winding slips: outward from the centroid
                    ff.append(n @ (eye - a) > 0)
                edge_ok = set()
                for f, ok in zip(o.shape.faces, ff):
                    if ok:
                        for j in range(len(f)):
                            a, b = f[j], f[(j + 1) % len(f)]
                            edge_ok.add((min(a, b), max(a, b)))
            else:
                edge_ok = set(o.shape.edges)
            for a, b in o.shape.edges:
                if (a, b) not in edge_ok:
                    continue
                es = _project_edge(o.world[a], o.world[b], eye, basis, tan_h, aspect, cam.near * R)
                if es is not None:
                    segs.append(es)
                    cats.append(o.category)
                    seg_obj.append(oi)
        vis = _visible_runs(segs, eye, occ_tris)

        runs = {c: 0 for c in CATEGORIES}
        cycles = {m.name: {c: 0.0 for c in CATEGORIES} for m in MODES}
        sprite_cycles = {m.name: {c: 0.0 for c in CATEGORIES} for m in MODES}
        sprites = {c: 0 for c in CATEGORIES}
        frame_rec = []
        # Per object: visible runs and projected size, for the sprite alternative.
        per_obj: dict[int, list] = {}
        for idx, (cat, rs) in enumerate(zip(cats, vis)):
            if cat != "terrain":
                per_obj.setdefault(seg_obj[idx], []).extend(rs)
        for oi, rs in per_obj.items():
            if not rs:
                continue
            pts = np.array([q for r in rs for q in r])
            cat = objs[oi].category
            for m in MODES:
                w = (pts[:, 0].max() - pts[:, 0].min()) * m.screen.width / 2
                h = (pts[:, 1].max() - pts[:, 1].min()) * m.screen.height / 2
                sprite_cycles[m.name][cat] += m.sprite_cycles(w, h)
            sprites[cat] += 1
        for cat, rs in zip(cats, vis):
            for q0, q1 in rs:
                if max(abs(q1[0] - q0[0]) * W / 2, abs(q1[1] - q0[1]) * H / 2) < 0.5:
                    continue
                runs[cat] += 1
                frame_rec.append((cat, q0.tolist(), q1.tolist()))
                for m in MODES:
                    dx = abs(q1[0] - q0[0]) * m.screen.width / 2
                    dy = abs(q1[1] - q0[1]) * m.screen.height / 2
                    cycles[m.name][cat] += m.line_cycles(dx, dy)
        results.append(SceneFrame(runs, cycles, sprite_cycles, sprites))
        recorded.append(frame_rec)
    return (results, recorded) if record else results


CPU_HZ = 2_000_000
VSYNC_HZ = 50
DRAW_SHARE = 0.75  # of the 6502: scanner, sound and input take the rest (the ARM does the game)


def fps_for(cycles: float) -> float:
    budget = DRAW_SHARE * CPU_HZ / VSYNC_HZ
    return VSYNC_HZ / max(1, math.ceil(cycles / budget))


def scene_report(results: dict[str, list[SceneFrame]]) -> str:
    out = ["| scenario | lines/frame p95: terrain | ship | raiders | motherships | humans | total |",
           "|---|---|---|---|---|---|---|"]
    for scen, rs in results.items():
        p = {c: np.percentile([r.runs[c] for r in rs], 95) for c in CATEGORIES}
        tot = np.percentile([sum(r.runs.values()) for r in rs], 95)
        out.append(f"| {scen} | {p['terrain']:.0f} | {p['ship']:.0f} | {p['raider']:.0f} | {p['mothership']:.0f} | "
                   f"{p['human']:.0f} | {tot:.0f} |")
    out += ["", "| scenario | mode | colours | kcycles p95: objects as wireframe (terrain + objects) | fps p95 | "
            "kcycles p95: raiders and humans as sprites | fps p95 | kcycles p95: all objects as sprites | fps p95 | cost model |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for scen, rs in results.items():
        for m in MODES:
            wire = np.array([sum(r.cycles[m.name].values()) for r in rs])
            terr = np.array([r.cycles[m.name]["terrain"] for r in rs])
            # sprite LOD: raiders and humans as sprites; ship and motherships stay wireframe
            spr = np.array([r.cycles[m.name]["terrain"] + r.cycles[m.name]["ship"] + r.cycles[m.name]["mothership"]
                            + r.sprite_cycles[m.name]["raider"] + r.sprite_cycles[m.name]["human"] for r in rs])
            allspr = np.array([r.cycles[m.name]["terrain"] + sum(r.sprite_cycles[m.name][c] for c in CATEGORIES if c != "terrain")
                               for r in rs])
            w95, s95, a95, t95 = (float(np.percentile(x, 95)) for x in (wire, spr, allspr, terr))
            clear = m.playfield_clear_cycles
            note = "NJ routine" if m.measured else "derived"
            out.append(f"| {scen} | {m.name} | {m.colours} | {w95 / 1000:.0f} ({t95 / 1000:.0f} + {(w95 - t95) / 1000:.0f}) | "
                       f"{fps_for(w95 + clear):.1f} | {s95 / 1000:.0f} | {fps_for(s95 + clear):.1f} | "
                       f"{a95 / 1000:.0f} | {fps_for(a95 + clear):.1f} | {note} |")
    out.append("")
    out.append(f"Frame rates: double-buffered (shadow RAM for 20 KB modes) with a 192-row playfield clear; "
               f"{int(DRAW_SHARE * 100)}% of the 6502 for drawing; quantised to whole vsyncs.")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Rendering in BBC colours
# ---------------------------------------------------------------------------

BBC = {"black": (0, 0, 0), "red": (255, 0, 0), "green": (0, 255, 0), "yellow": (255, 255, 0),
       "blue": (0, 0, 255), "magenta": (255, 0, 255), "cyan": (0, 255, 255), "white": (255, 255, 255)}

# MODE 5: black plus three logical colours, chosen from the eight physical ones.
PALETTES = {
    "MODE 5": {"terrain": "red", "ship": "white", "raider": "yellow", "mothership": "white", "human": "yellow"},
    # after Acornsoft's Planetoid (docs/decisions.md): red landscape, green raiders,
    # white ship; humans and motherships here a single colour (the real sprites are multi-colour)
    "MODE 2": {"terrain": "red", "ship": "white", "raider": "green", "mothership": "magenta", "human": "yellow"},
}


def render_scene_frame(frame_rec, mode_name: str = "MODE 5") -> np.ndarray:
    """Native-resolution frame for a 160- or 320-wide mode, in BBC colours."""
    mode = next(m for m in MODES if m.name == mode_name)
    sc = mode.screen
    pal = PALETTES.get(mode_name, PALETTES["MODE 2"])
    img = np.zeros((sc.height, sc.width, 3), np.uint8)
    # terrain first so objects draw on top
    for cat, a, b in sorted(frame_rec, key=lambda r: r[0] != "terrain"):
        x0, y0 = (a[0] + 1) * sc.width / 2, (1 - a[1]) * sc.height / 2
        x1, y1 = (b[0] + 1) * sc.width / 2, (1 - b[1]) * sc.height / 2
        n = int(math.ceil(max(abs(x1 - x0), abs(y1 - y0)))) + 1
        xs = np.clip(np.round(np.linspace(x0, x1, n)).astype(int), 0, sc.width - 1)
        ys = np.clip(np.round(np.linspace(y0, y1, n)).astype(int), 0, sc.height - 1)
        img[ys, xs] = BBC[pal[cat]]
    return img
