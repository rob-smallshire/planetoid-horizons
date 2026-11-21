"""Small-feature analysis of a B-rep, with provenance.

Exact construction reproduces near-coincidences in the input faithfully, as
very short edges, sliver faces and narrow necks. They are geometrically
valid but meaningless at game scale, and would collapse under fixed-point
rounding. This module finds them and attributes each one to the generator
choices that caused it, so that the generator can change those choices (see
``refine.py``). The geometry kernel is never touched.

Measures, all in units of the reference radius R:

* **local feature size** of a face: the smallest of its edge lengths and of
  the distances from each of its vertices to each edge of the same face not
  incident to that vertex. This catches short edges, thin slivers (the
  height of a thin triangle) and narrow necks in larger polygons.
* **flat edges**: edges whose two faces turn by less than a minimum angle.
  They are drawn but barely visible, and they come from nearly coplanar
  planes.

Owners are keys into the generator's perturbation table: ``p<i>`` for
primary pyramid i, ``s<j>`` for the j-th secondary draw, and ``f<k>`` for
core fill point k. Pyramid faces are attributed to their pyramid; core faces
to the core points at the feature's vertices and on those faces.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .validate import Brep


@dataclass
class Feature:
    kind: str  # "short_edge" | "narrow" | "flat_edge"
    size: float  # length in R, or turn angle in degrees for flat edges
    position: np.ndarray
    vertices: list[int]
    faces: list[int]
    owners: list[str] = field(default_factory=list)

    def to_json(self):
        return {
            "kind": self.kind,
            "size": self.size,
            "position": [float(x) for x in self.position],
            "vertices": self.vertices,
            "faces": self.faces,
            "owners": self.owners,
        }


def _point_segment_distance(p, a, b) -> float:
    ab = b - a
    t = float(np.clip((p - a) @ ab / (ab @ ab), 0.0, 1.0))
    return float(np.linalg.norm(p - (a + t * ab)))


class Ownership:
    """Maps B-rep faces and vertices to generator perturbation keys."""

    def __init__(self, brep: Brep):
        self.brep = brep
        self.pyramids = brep.raw["pyramids"]
        core = np.array(brep.raw["scene"]["core_points"], float)
        # Core points survive as B-rep vertices bit-for-bit (they are input
        # doubles), so exact matching identifies them.
        owners_of_point = brep.raw["scene"].get("core_point_owners")
        self.core_lookup = {}
        if owners_of_point:
            for p, o in zip(core, owners_of_point):
                self.core_lookup[tuple(p)] = o
        self.vertex_faces: list[set[int]] = [set() for _ in range(len(brep.vertices))]
        for fi, f in enumerate(brep.faces):
            for loop in f["loops"]:
                for v in loop:
                    self.vertex_faces[v].add(fi)

    def pyramid_key(self, pid: int) -> str:
        p = self.pyramids[pid]
        if p["generation"] == 1:
            return f"p{p['nominal'].get('draw_index', pid)}"
        return f"s{p['nominal'].get('draw_index', pid)}"

    def owners(self, vertices: list[int], faces: list[int]) -> list[str]:
        out: list[str] = []
        all_faces = set(faces)
        for v in vertices:
            all_faces |= self.vertex_faces[v]
        for fi in sorted(all_faces):
            src = self.brep.faces[fi]["source"]
            if src["kind"] != "core":
                key = self.pyramid_key(src["pyramid"])
                if key not in out:
                    out.append(key)
        # Core points at the feature's vertices, and every core point of the
        # core faces it lies on: a shallow crease between two core facets, for
        # example, is controlled by all four points that span them, and the
        # far ones are often cheap fill points.
        candidates = list(vertices)
        for fi in faces:
            if self.brep.faces[fi]["source"]["kind"] == "core":
                candidates += [v for loop in self.brep.faces[fi]["loops"] for v in loop]
        for v in candidates:
            o = self.core_lookup.get(tuple(self.brep.vertices[v]))
            if o and o not in out:
                out.append(o)
        return out


def find_features(brep: Brep, min_size: float, min_turn_deg: float = 0.0) -> list[Feature]:
    R = float(brep.raw["scene"]["reference_radius"])
    eps = min_size * R
    P = brep.vertices
    own = Ownership(brep)
    feats: list[Feature] = []

    for ei, e in enumerate(brep.edges):
        a, b = e["v"]
        length = float(np.linalg.norm(P[b] - P[a]))
        if length < eps:
            feats.append(Feature("short_edge", length / R, 0.5 * (P[a] + P[b]), [a, b], list(e["faces"])))
        if min_turn_deg > 0:
            n0 = np.array(brep.planes[brep.faces[e["faces"][0]]["plane"]]["normal"])
            n1 = np.array(brep.planes[brep.faces[e["faces"][1]]["plane"]]["normal"])
            turn = math.degrees(math.acos(float(np.clip(n0 @ n1, -1.0, 1.0))))
            if turn < min_turn_deg:
                feats.append(Feature("flat_edge", turn, 0.5 * (P[a] + P[b]), [a, b], list(e["faces"])))

    for fi, f in enumerate(brep.faces):
        segs = []
        for loop in f["loops"]:
            segs += [(loop[i], loop[(i + 1) % len(loop)]) for i in range(len(loop))]
        verts = sorted({v for loop in f["loops"] for v in loop})
        best = None
        for v in verts:
            for a, b in segs:
                if v in (a, b):
                    continue
                d = _point_segment_distance(P[v], P[a], P[b])
                if d < eps and (best is None or d < best[0]):
                    best = (d, v, a, b)
        if best is not None:
            d, v, a, b = best
            # A short edge already reports itself; only add necks that are not
            # merely the far end of a short edge.
            if not (np.linalg.norm(P[v] - P[a]) < eps or np.linalg.norm(P[v] - P[b]) < eps):
                feats.append(Feature("narrow", d / R, P[v], [v, a, b], [fi]))

    for ft in feats:
        ft.owners = own.owners(ft.vertices, ft.faces)
    return feats


def summarise(feats: list[Feature]) -> dict:
    out: dict = {"count": len(feats)}
    for kind in ("short_edge", "narrow", "flat_edge"):
        ks = [f for f in feats if f.kind == kind]
        out[kind] = {"count": len(ks), "min": min((f.size for f in ks), default=None)}
    out["unowned"] = sum(1 for f in feats if not f.owners)
    return out
