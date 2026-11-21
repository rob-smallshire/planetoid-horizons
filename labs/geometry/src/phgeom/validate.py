"""Independent validation of a B-rep file.

This deliberately shares no code with the exact CGAL tool. It re-derives the
topological invariants from the file contents alone, checks geometric
consistency in floating point (with tolerances appropriate to doubles
rounded from exact rationals), and -- most importantly -- compares the
surface against the analytic radial model of the scene (``radial.py``) along
many random rays. The exact tool proves its own postconditions; this module
checks that the *file* says what the exact tool meant, and that the Boolean
construction agrees with the mathematics of docs/geometry/construction.md.
"""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from .radial import RadialModel
from .rng import Rng


@dataclass
class Brep:
    raw: dict[str, Any]
    vertices: np.ndarray
    faces: list[dict[str, Any]]
    edges: list[dict[str, Any]]
    planes: list[dict[str, Any]]
    tri_indices: np.ndarray  # (T, 3)
    tri_face: np.ndarray  # (T,)

    @staticmethod
    def load(filepath: Path | str) -> "Brep":
        raw = json.loads(Path(filepath).read_text())
        if raw.get("format") != "planetoid-horizons/brep":
            raise ValueError("not a planetoid-horizons B-rep file")
        return Brep(
            raw,
            np.array(raw["vertices"], float).reshape(-1, 3),
            raw["faces"],
            raw["edges"],
            raw["planes"],
            np.array(raw["triangles"]["indices"], int).reshape(-1, 3),
            np.array(raw["triangles"]["face"], int),
        )

    def radial_model(self) -> RadialModel:
        sc = self.raw["scene"]
        return RadialModel(
            np.array(sc["core_points"], float),
            [(np.array(p["apex"]), np.array(p["corners"])) for p in self.raw["pyramids"]],
        )


@dataclass
class Result:
    checks: list[tuple[str, bool, str]] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        self.checks.append((name, bool(ok), detail))
        return bool(ok)

    @property
    def ok(self) -> bool:
        return all(ok for _, ok, _ in self.checks)

    def failures(self) -> list[tuple[str, bool, str]]:
        return [c for c in self.checks if not c[1]]

    def format(self) -> str:
        lines = [f"  [{'pass' if ok else 'FAIL'}] {name}" + (f" -- {d}" if d else "") for name, ok, d in self.checks]
        return "\n".join(lines)


def _newell(P: np.ndarray, loop: list[int]) -> np.ndarray:
    p = P[loop]
    q = np.roll(p, -1, axis=0)
    return 0.5 * np.cross(p, q).sum(axis=0)


def ray_cast_from_origin(P: np.ndarray, tris: np.ndarray, dirs: np.ndarray, chunk: int = 256):
    """Möller–Trumbore for rays from the origin. Returns, per ray, the list of
    (t, triangle index) hits with t > 0."""
    a, b, c = P[tris[:, 0]], P[tris[:, 1]], P[tris[:, 2]]
    e1, e2 = b - a, c - a
    out: list[list[tuple[float, int]]] = []
    for s in range(0, len(dirs), chunk):
        d = dirs[s : s + chunk]  # (R, 3)
        pvec = np.cross(d[:, None, :], e2[None, :, :])  # (R, T, 3)
        det = (e1[None] * pvec).sum(-1)
        with np.errstate(divide="ignore", invalid="ignore"):
            inv = 1.0 / det
            tvec = -a[None]  # origin - a
            u = (tvec * pvec).sum(-1) * inv
            qvec = np.cross(tvec, e1[None])  # (1, T, 3)
            v = (d[:, None, :] * qvec).sum(-1) * inv
            t = (e2[None] * qvec).sum(-1) * inv
        eps = 1e-12
        hit = (np.abs(det) > 1e-18) & (u >= -eps) & (v >= -eps) & (u + v <= 1 + eps) & (t > 0)
        for r in range(len(d)):
            idx = np.nonzero(hit[r])[0]
            out.append(sorted((float(t[r, i]), int(i)) for i in idx))
    return out


def validate(brep: Brep, rays: int = 4000, seed: int = 12345) -> Result:
    res = Result()
    P = brep.vertices
    F, E = len(brep.faces), len(brep.edges)
    V = len(P)
    scale = float(brep.raw["scene"]["reference_radius"])

    # --- combinatorics ---------------------------------------------------------
    holes = sum(len(f["loops"]) - 1 for f in brep.faces)
    res.check("euler", V - E + F - holes == 2, f"V-E+F-H = {V}-{E}+{F}-{holes} = {V - E + F - holes}")

    directed = Counter()
    loop_edge_ok = True
    for fi, f in enumerate(brep.faces):
        for loop, ledges in zip(f["loops"], f["loop_edges"]):
            if len(loop) < 3:
                loop_edge_ok = False
            for i, le in enumerate(ledges):
                fwd = le >= 0
                e = brep.edges[le if fwd else ~le]
                a, b = (e["v"][0], e["v"][1]) if fwd else (e["v"][1], e["v"][0])
                side = e["faces"][0] if fwd else e["faces"][1]
                if a != loop[i] or b != loop[(i + 1) % len(loop)] or side != fi:
                    loop_edge_ok = False
                directed[(a, b)] += 1
    res.check("loops_reference_edges_consistently", loop_edge_ok)
    each_once = all(n == 1 for n in directed.values())
    paired = all((b, a) in directed for (a, b) in directed)
    res.check("each_edge_traversed_once_each_way", each_once and paired and len(directed) == 2 * E,
              f"{len(directed)} directed traversals for {E} edges")
    adj_coplanar = sum(brep.faces[e["faces"][0]]["plane"] == brep.faces[e["faces"][1]]["plane"] for e in brep.edges)
    res.check("adjacent_faces_distinct_planes", adj_coplanar == 0)
    deg = Counter()
    for e in brep.edges:
        deg[e["v"][0]] += 1
        deg[e["v"][1]] += 1
    res.check("vertex_degree_at_least_3", all(deg[v] >= 3 for v in range(V)))
    used = set()
    for f in brep.faces:
        for loop in f["loops"]:
            used.update(loop)
    res.check("no_unused_vertices", len(used) == V)

    # --- geometry --------------------------------------------------------------
    max_planar = 0.0
    orient_ok = True
    front_ok = True
    for f in brep.faces:
        pl = brep.planes[f["plane"]]
        n, h = np.array(pl["normal"]), float(pl["offset"])
        for li, loop in enumerate(f["loops"]):
            max_planar = max(max_planar, float(np.abs(P[loop] @ n - h).max()))
            area = _newell(P, loop) @ n
            if (li == 0) != (area > 0):
                orient_ok = False
        if h <= 0:
            front_ok = False
    res.metrics["max_planarity_residual"] = max_planar
    res.check("faces_planar_to_double_precision", max_planar < 1e-12 * scale * 16, f"max residual {max_planar:.3g}")
    res.check("outer_loops_ccw_holes_cw", orient_ok)
    res.check("faces_front_facing_from_centre", front_ok)

    # Render triangles: watertight, wound with their face, tiling its area.
    T = brep.tri_indices
    tri_edges = Counter()
    for t in T:
        for i in range(3):
            tri_edges[(int(t[i]), int(t[(i + 1) % 3]))] += 1
    tri_closed = all(n == 1 and tri_edges.get((b, a), 0) == 1 for (a, b), n in tri_edges.items())
    res.check("render_mesh_watertight", tri_closed)
    tn = 0.5 * np.cross(P[T[:, 1]] - P[T[:, 0]], P[T[:, 2]] - P[T[:, 0]])
    face_normals = np.array([brep.planes[brep.faces[fi]["plane"]]["normal"] for fi in brep.tri_face])
    res.check("render_triangles_wound_with_face", bool(np.all((tn * face_normals).sum(1) > 0)))
    area_err = 0.0
    tri_area = np.zeros(F)
    np.add.at(tri_area, brep.tri_face, (tn * face_normals).sum(1))
    for fi, f in enumerate(brep.faces):
        n = np.array(brep.planes[f["plane"]]["normal"])
        poly = sum(_newell(P, loop) @ n for loop in f["loops"])
        area_err = max(area_err, abs(poly - tri_area[fi]))
    res.check("render_triangles_tile_faces", area_err < 1e-12 * scale * scale * 64, f"max area error {area_err:.3g}")

    # --- the analytic oracle ------------------------------------------------------
    rng = Rng(seed)
    dirs = np.array([rng.unit_vector() for _ in range(rays)])
    hits = ray_cast_from_origin(P, T, dirs)
    model = brep.radial_model()
    r_model, src_model = model.radius_and_source(dirs)
    counts = []
    err = []
    src_agree = 0
    for k, h in enumerate(hits):
        # Hits on a shared triangle edge are reported twice; merge by distance.
        ts = []
        for t, ti in h:
            if not ts or abs(t - ts[-1][0]) > 1e-9 * scale:
                ts.append((t, ti))
        counts.append(len(ts))
        if ts:
            err.append(abs(ts[0][0] - r_model[k]))
            face = brep.faces[int(brep.tri_face[ts[0][1]])]
            src = face["source"]["pyramid"] if face["source"]["kind"] != "core" else -1
            src_agree += src == src_model[k]
    counts = np.array(counts)
    res.metrics["rays"] = rays
    res.metrics["ray_hit_count_histogram"] = {int(k): int(v) for k, v in zip(*np.unique(counts, return_counts=True))}
    res.check("every_ray_hits_exactly_once", bool(np.all(counts == 1)),
              f"hit counts {res.metrics['ray_hit_count_histogram']}")
    max_err = float(np.max(err)) if err else float("inf")
    res.metrics["max_radial_error_vs_analytic"] = max_err
    res.check("surface_matches_analytic_radial_function", max_err < 1e-9 * scale, f"max |r_mesh - r_model| = {max_err:.3g}")
    res.metrics["source_agreement_fraction"] = src_agree / rays
    # Sources disagree only on rays passing within rounding of a face boundary.
    res.check("surface_sources_match_analytic", src_agree >= rays - 2, f"{src_agree}/{rays} rays")

    # --- minimum feature size (refined planetoids) ------------------------------
    ref = brep.raw["scene"].get("params", {}).get("refinement")
    if ref:
        from .features import find_features

        small = find_features(brep, ref["min_feature"], ref["min_turn_deg"])
        res.metrics["small_features"] = len(small)
        res.check("min_feature_size", not small,
                  f"{len(small)} features below {ref['min_feature']} R or turning < {ref['min_turn_deg']} deg")

    # --- the exact tool's own verdict ------------------------------------------
    v = brep.raw.get("validation", {})
    failed = [c["name"] for c in v.get("checks", []) if not c["passed"]]
    res.check("exact_validation_passed", bool(v.get("ok")) and not failed, ", ".join(failed))
    return res
