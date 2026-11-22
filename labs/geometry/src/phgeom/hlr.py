"""Hidden-line removal by selection only: candidate algorithms for the ARM.

The game cannot use a depth buffer: the ARM must decide which pieces of
which edges to send to the 6502. This module models candidate algorithms in
floating point and scores them, frame by frame, against the exact answer
(ray-cast visibility, as in ``budget.py``).

Algorithms:

``backface``
    Draw every drawable edge (not core-core) with at least one front-facing
    face. Because the surface is closed, this alone removes the far side of
    the planet, so nothing is ever seen "through" the plains into the hollow
    world. Near-side occlusion is ignored.

``horizon-face``
    Back-face culling, then a floating horizon: faces in front-to-back
    order (by nearest vertex); each face's edges are drawn only where they
    lie above the current per-column skyline, after which the skyline is
    raised to the face's top outline. Core faces raise the skyline but are
    never drawn, which is what makes the plains opaque.

``horizon-solid``
    As ``horizon-face``, but faces are grouped by source solid (each pyramid,
    and each core facet). Front faces of a convex solid never occlude one
    another, so a whole group is tested before the skyline is raised with
    it, and only the order *between* groups can be wrong.

Scores are pixel counts along the major axis at 320x256: correctly drawn,
wrongly drawn (should be hidden) and wrongly hidden (should be drawn).
"""

from __future__ import annotations

import math
from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from .budget import SCREENS, Camera, _clip_param_to_screen, _clip_segment, _look_at, _ray_occluded
from .rng import Rng
from .sampling import tangent_frame
from .validate import Brep

ALGORITHMS = ("backface", "horizon-face", "horizon-solid", "horizon-best")

# Variants of the floating horizon, for experiments: (grouping, order key, tolerance in pixels).
# order keys: "nearest" vertex distance, "centroid" distance of the group's front-face vertices,
# "apex" (a pyramid's apex distance; core facets by centroid), "screen" (lowest point on screen first).
VARIANTS: dict[str, tuple[str, str, float]] = {
    "horizon-face": ("face", "nearest", -0.5),
    "horizon-solid": ("solid", "nearest", -0.5),
    # best found so far: pyramids by apex distance, core plains by their far
    # edge, half a pixel of tolerance
    "horizon-best": ("solid", "apex-corefar", 0.5),
    # horizon-best plus a per-column owner face and a plane test before hiding
    "horizon-owner": ("solid-owner", "apex-corefar", 0.5),
    "conservative-face": ("conservative-face", "", 0.5),
    "conservative-tri": ("conservative-tri", "", 0.5),
}


@dataclass
class Score:
    correct_px: float = 0.0
    false_drawn_px: float = 0.0
    false_hidden_px: float = 0.0
    runs: int = 0
    tested_samples: int = 0  # ARM work proxy: skyline tests + updates

    def add(self, o: "Score"):
        self.correct_px += o.correct_px
        self.false_drawn_px += o.false_drawn_px
        self.false_hidden_px += o.false_hidden_px
        self.runs += o.runs
        self.tested_samples += o.tested_samples


@dataclass
class FrameResult:
    exact_px: float
    scores: dict[str, Score]
    # with record=True: per algorithm, NDC runs classified as ok/false_drawn/false_hidden
    runs: dict[str, dict[str, list]] | None = None


@dataclass
class EdgeSamples:
    ndc: np.ndarray  # (n, 2)
    px: np.ndarray  # (n, 2) 320x256 pixel coordinates, y down
    world: np.ndarray  # (n, 3)
    step_px: float  # major-axis pixel length represented by each sample


def _project_edge(p0, p1, eye, basis, tan_h, aspect, near, oversample=2.0):
    right, cup, cfwd = basis
    a = np.array([(p0 - eye) @ right, (p0 - eye) @ cup, (p0 - eye) @ cfwd])
    b = np.array([(p1 - eye) @ right, (p1 - eye) @ cup, (p1 - eye) @ cfwd])
    c = _clip_segment(a, b, near)
    if c is None:
        return None
    a, b = c
    na = np.array([a[0] / (a[2] * tan_h), a[1] / (a[2] * tan_h / aspect)])
    nb = np.array([b[0] / (b[2] * tan_h), b[1] / (b[2] * tan_h / aspect)])
    tt = _clip_param_to_screen(na, nb)
    if tt is None:
        return None
    W, H = SCREENS[0].width, SCREENS[0].height
    span = 0.5 * np.abs(nb - na) * np.array([W, H]) * (tt[1] - tt[0])
    major = float(span.max())
    n = max(2, int(math.ceil(oversample * major)) + 1)
    ts = np.linspace(tt[0], tt[1], n)
    iz = (1 - ts) / a[2] + ts / b[2]
    w = (ts / b[2]) / iz
    cam_pts = a[None] * (1 - w)[:, None] + b[None] * w[:, None]
    world = eye + cam_pts[:, 0:1] * right + cam_pts[:, 1:2] * cup + cam_pts[:, 2:3] * cfwd
    ndc = na[None] * (1 - ts)[:, None] + nb[None] * ts[:, None]
    px = np.stack([(ndc[:, 0] + 1) * W / 2, (1 - ndc[:, 1]) * H / 2], axis=1)
    return EdgeSamples(ndc, px, world, major / (n - 1))


def _runs(mask: np.ndarray):
    padded = np.concatenate([[False], mask, [False]])
    starts = np.nonzero(padded[1:] & ~padded[:-1])[0]
    ends = np.nonzero(~padded[1:] & padded[:-1])[0]
    return list(zip(starts, ends))


def evaluate(brep: Brep, cam: Camera, circles: int = 1, frames_per_circle: int = 60, seed: int = 7,
             record: bool = False, algorithms=None, variants=None) -> list[FrameResult]:
    algorithms = list(algorithms or ALGORITHMS)
    variants = dict(VARIANTS, **(variants or {}))
    R = float(brep.raw["scene"]["reference_radius"])
    P = brep.vertices
    W, H = SCREENS[0].width, SCREENS[0].height
    aspect = W / H
    tan_h = math.tan(math.radians(cam.hfov_deg) / 2)

    faces = brep.faces
    is_core = np.array([f["source"]["kind"] == "core" for f in faces])
    normals = np.array([brep.planes[f["plane"]]["normal"] for f in faces])
    offsets = np.array([brep.planes[f["plane"]]["offset"] for f in faces])
    face_verts = [sorted({v for loop in f["loops"] for v in loop}) for f in faces]
    face_edges = [sorted({(le if le >= 0 else ~le) for loop in f["loop_edges"] for le in loop}) for f in faces]
    # convex source solid of each face: pyramid id, or a unique id per core facet
    group = np.array([f["source"]["pyramid"] if not is_core[i] else -1 - i for i, f in enumerate(faces)])
    drawable = np.array([not (is_core[e["faces"][0]] and is_core[e["faces"][1]]) for e in brep.edges])

    T = brep.tri_indices
    TA, TB, TC = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    TN = np.cross(TB - TA, TC - TA)

    rng = Rng(seed)
    results: list[FrameResult] = []
    for _ in range(circles):
        start = np.array(rng.unit_vector())
        heading, _ = tangent_frame(start, rng.uniform(0, 2 * math.pi))
        for k in range(frames_per_circle):
            s = 2 * math.pi * k / frames_per_circle
            up_dir = math.cos(s) * start + math.sin(s) * heading
            fwd = -math.sin(s) * start + math.cos(s) * heading
            ship = cam.altitude * R * up_dir
            eye = ship - cam.back * R * fwd + cam.up * R * up_dir
            target = ship + cam.ahead * R * fwd - cam.look_drop * R * up_dir
            basis = _look_at(eye, target, up_dir)

            front = normals @ eye - offsets > 0
            # candidate edges: at least one front-facing face
            cand = [i for i, e in enumerate(brep.edges) if front[e["faces"][0]] or front[e["faces"][1]]]
            samples: dict[int, EdgeSamples] = {}
            for i in cand:
                es = _project_edge(P[brep.edges[i]["v"][0]], P[brep.edges[i]["v"][1]], eye, basis, tan_h, aspect,
                                   cam.near * R)
                if es is not None:
                    samples[i] = es

            # exact visibility of drawable samples
            tri_front = ((TA - eye) * TN).sum(1) < 0
            ta, te1, te2 = TA[tri_front], (TB - TA)[tri_front], (TC - TA)[tri_front]
            draw_ids = [i for i in samples if drawable[i]]
            exact: dict[int, np.ndarray] = {}
            if draw_ids:
                allw = np.vstack([samples[i].world for i in draw_ids])
                occ = _ray_occluded(eye, allw, ta, te1, te2)
                off = 0
                for i in draw_ids:
                    n = len(samples[i].world)
                    exact[i] = ~occ[off:off + n]
                    off += n
            exact_px = sum(float(v.sum()) * samples[i].step_px for i, v in exact.items())

            tri_occluders = []
            if any(variants.get(n, ("",))[0] == "conservative-tri" for n in algorithms):
                fi = np.nonzero(tri_front)[0]
                for t in fi:
                    vs = T[t]
                    d = float(np.max(np.linalg.norm(P[vs] - eye, axis=1)))
                    pxs = []
                    for a_, b_ in ((vs[0], vs[1]), (vs[1], vs[2]), (vs[2], vs[0])):
                        es = _project_edge(P[a_], P[b_], eye, basis, tan_h, aspect, cam.near * R, oversample=1.0)
                        if es is not None:
                            pxs.append(es.px)
                    if pxs:
                        tri_occluders.append((d, pxs))

            # front faces in order (nearest vertex distance)
            ff = np.nonzero(front)[0]
            dist = {int(f): float(np.min(np.linalg.norm(P[face_verts[f]] - eye, axis=1))) for f in ff}

            def run_algorithm(name):
                drawn: dict[int, np.ndarray] = {}
                tested = 0
                if name == "backface":
                    for i in draw_ids:
                        drawn[i] = np.ones(len(samples[i].world), bool)
                elif variants[name][0].startswith("conservative"):
                    # An occluder raises the skyline for an edge only once it is
                    # entirely nearer than the edge (its farthest point nearer than
                    # the edge's nearest), so it cannot be behind the edge. Ambiguous
                    # pairs do not occlude: the bias is towards drawing.
                    grouping, _, tol = variants[name]
                    horizon = np.full(W, float(H))
                    if grouping == "conservative-face":
                        occluders = []  # (farthest distance, list of sample arrays)
                        for f in ff:
                            d = float(np.max(np.linalg.norm(P[face_verts[int(f)]] - eye, axis=1)))
                            occluders.append((d, [samples[e].px for e in face_edges[int(f)] if e in samples]))
                    else:
                        occluders = tri_occluders
                    occluders.sort(key=lambda o: o[0])
                    order = sorted(draw_ids, key=lambda i: float(np.min(np.linalg.norm(samples[i].world - eye, axis=1))))
                    k = 0
                    for i in order:
                        dmin = float(np.min(np.linalg.norm(samples[i].world - eye, axis=1)))
                        while k < len(occluders) and occluders[k][0] < dmin:
                            for px in occluders[k][1]:
                                xi = np.clip(px[:, 0].astype(int), 0, W - 1)
                                np.minimum.at(horizon, xi, px[:, 1])
                                tested += len(xi)
                            k += 1
                        es = samples[i]
                        xi = np.clip(es.px[:, 0].astype(int), 0, W - 1)
                        drawn[i] = es.px[:, 1] < horizon[xi] + tol
                        tested += len(xi)
                else:
                    grouping, key, tol = variants[name]
                    horizon = np.full(W, float(H))
                    gmap = defaultdict(list)
                    for f in ff:
                        gmap[int(f) if grouping == "face" else int(group[f])].append(int(f))

                    def gkey(g):
                        vs = sorted({v for f in g for v in face_verts[f]})
                        if key == "nearest":
                            return min(dist[f] for f in g)
                        if key == "centroid":
                            return float(np.linalg.norm(P[vs].mean(axis=0) - eye))
                        if key in ("apex", "apex-corefar"):
                            src = faces[g[0]]["source"]
                            if src["kind"] != "core":
                                return float(np.linalg.norm(np.array(brep.raw["pyramids"][src["pyramid"]]["apex"]) - eye))
                            d = np.linalg.norm(P[vs] - eye, axis=1)
                            # a plain occludes only what lies beyond its far edge
                            return float(d.max() if key == "apex-corefar" else np.linalg.norm(P[vs].mean(axis=0) - eye))
                        if key == "screen":
                            ys = [samples[e].px[:, 1].max() for f in g for e in face_edges[f] if e in samples]
                            return -max(ys) if ys else 0.0
                        raise ValueError(key)

                    groups = sorted(gmap.values(), key=gkey)
                    use_owner = grouping == "solid-owner"
                    owner = np.full(W, -1)  # face whose outline set each column's skyline
                    done = set()
                    for g in groups:
                        g_edges = sorted({e for f in g for e in face_edges[f] if e in samples})
                        for i in g_edges:
                            if i in done:
                                continue
                            done.add(i)
                            if drawable[i]:
                                es = samples[i]
                                xi = np.clip(es.px[:, 0].astype(int), 0, W - 1)
                                vis = es.px[:, 1] < horizon[xi] + tol
                                if use_owner:
                                    # A face can only hide a point that lies behind its
                                    # plane as seen from the eye; if the point is on the
                                    # eye's side, the skyline was set by something behind it.
                                    o = owner[xi]
                                    has = o >= 0
                                    side = np.full(len(xi), -1.0)
                                    side[has] = (normals[o[has]] * es.world[has]).sum(1) - offsets[o[has]]
                                    vis |= has & (side > -1e-9 * R)
                                drawn[i] = vis
                                tested += len(xi)
                        for i in g_edges:
                            es = samples[i]
                            xi = np.clip(es.px[:, 0].astype(int), 0, W - 1)
                            if use_owner:
                                # the faces of this group that own edge i
                                ef = [f for f in brep.edges[i]["faces"] if f in g]
                                f_own = ef[0] if ef else g[0]
                                ys = es.px[:, 1]
                                for x_, y_ in zip(xi, ys):
                                    if y_ < horizon[x_]:
                                        horizon[x_] = y_
                                        owner[x_] = f_own
                            else:
                                np.minimum.at(horizon, xi, es.px[:, 1])
                            tested += len(xi)
                sc = Score(tested_samples=tested)
                rec = {"ok": [], "false_drawn": [], "false_hidden": []} if record else None
                for i in draw_ids:
                    d = drawn.get(i, np.zeros(len(samples[i].world), bool))
                    x = exact[i]
                    st = samples[i].step_px
                    sc.correct_px += float((d & x).sum()) * st
                    sc.false_drawn_px += float((d & ~x).sum()) * st
                    sc.false_hidden_px += float((~d & x).sum()) * st
                    sc.runs += len(_runs(d))
                    if record:
                        for cls, m in (("ok", d & x), ("false_drawn", d & ~x), ("false_hidden", ~d & x)):
                            for s0, e0 in _runs(m):
                                rec[cls].append((samples[i].ndc[s0].tolist(), samples[i].ndc[e0 - 1].tolist()))
                return sc, rec

            scores, recs = {}, {}
            for name in algorithms:
                scores[name], recs[name] = run_algorithm(name)
            results.append(FrameResult(exact_px, scores, recs if record else None))
    return results


def summary(results: list[FrameResult], algorithms=None) -> str:
    exact = sum(r.exact_px for r in results)
    lines = ["| algorithm | wrongly drawn (% of exact px) | wrongly hidden (% of exact px) | "
             "worst frame: wrongly drawn px | worst frame: wrongly hidden px | skyline samples/frame |",
             "|---|---|---|---|---|---|"]
    for name in algorithms or list(results[0].scores):
        fd = sum(r.scores[name].false_drawn_px for r in results)
        fh = sum(r.scores[name].false_hidden_px for r in results)
        wfd = max(r.scores[name].false_drawn_px for r in results)
        wfh = max(r.scores[name].false_hidden_px for r in results)
        ts = np.mean([r.scores[name].tested_samples for r in results])
        lines.append(f"| {name} | {100 * fd / exact:.1f}% | {100 * fh / exact:.1f}% | {wfd:.0f} | {wfh:.0f} | {ts:.0f} |")
    return "\n".join(lines)


def diagnostic_image(fr: FrameResult, name: str, screen=SCREENS[0]) -> np.ndarray:
    """Correct pixels orange, wrongly drawn red, wrongly hidden cyan."""
    from .budget import FrameStats, rasterise

    img = np.zeros((screen.height, screen.width, 3), np.uint8)
    for cls, colour in (("ok", (255, 154, 31)), ("false_hidden", (0, 220, 255)), ("false_drawn", (255, 40, 60))):
        f = FrameStats(0, 0, {}, {}, 0, False, fr.runs[name][cls], None)
        layer = rasterise(f, screen, colour)
        m = layer.any(axis=2)
        img[m] = layer[m]
    return img


def player_image(fr: FrameResult, name: str, screen=SCREENS[0]) -> np.ndarray:
    """What the algorithm draws (correct and wrongly drawn pixels), all orange."""
    from .budget import FrameStats, rasterise

    runs = fr.runs[name]["ok"] + fr.runs[name]["false_drawn"]
    return rasterise(FrameStats(0, 0, {}, {}, 0, False, runs, None), screen)


def drawn_image(fr: FrameResult, name: str, screen=SCREENS[0]) -> np.ndarray:
    """What the algorithm draws, with its wrongly drawn pixels in red; wrongly
    hidden pixels are left black, exactly as the player would (not) see them."""
    from .budget import FrameStats, rasterise

    img = rasterise(FrameStats(0, 0, {}, {}, 0, False, fr.runs[name]["ok"], None), screen)
    red = rasterise(FrameStats(0, 0, {}, {}, 0, False, fr.runs[name]["false_drawn"], None), screen, (255, 40, 60))
    m = red.any(axis=2)
    img[m] = red[m]
    return img

