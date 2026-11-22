"""Exact terrain-radius queries for the runtime: a cube-map index of convex solids.

Because the planetoid is star-shaped and a union of convex solids (the core,
and one convex cone per pyramid; docs/geometry/construction.md §2), the
terrain radius along a unit direction d is

    r(d) = 1 / g(d),   g(d) = min( g_core(d), min over pyramids p with d in footprint(p) of g_p(d) )

where each convex solid's *gauge* is the maximum over its planes of m . d,
with m = n / h precomputed (n the outward unit normal, h the offset). So a
query is dot products, maxima and minima, and a single divide at the end:
no trigonometry. It is exact (identical to the analytic radial model), so it
serves collision detection as well as the altimeter.

To avoid testing every solid, the sphere is divided by a gnomonic cube map,
N x N cells per face. Each cell lists the core facets and pyramids whose
radial footprints might overlap it (a conservative spherical-cap test). A
query picks the cube face by the largest coordinate of d, finds (u, v) =
the other two coordinates divided by it (one divide), and tests only the
cell's candidates.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.spatial import ConvexHull

from .validate import Brep

# cube faces: (axis, sign); the face of d is the axis of its largest |coordinate|
FACES = [(0, 1), (0, -1), (1, 1), (1, -1), (2, 1), (2, -1)]


def _face_uv(d: np.ndarray) -> tuple[int, float, float]:
    a = int(np.argmax(np.abs(d)))
    sgn = 1 if d[a] > 0 else -1
    f = FACES.index((a, sgn))
    o = [i for i in range(3) if i != a]
    return f, float(d[o[0]] / abs(d[a])), float(d[o[1]] / abs(d[a]))


def _cell_dir(f: int, u: float, v: float) -> np.ndarray:
    a, sgn = FACES[f]
    o = [i for i in range(3) if i != a]
    d = np.zeros(3)
    d[a] = sgn
    d[o[0]], d[o[1]] = u, v
    return d / np.linalg.norm(d)


def _cap(dirs: np.ndarray) -> tuple[np.ndarray, float]:
    """A spherical cap (centre, angular radius) containing the given unit
    directions; centre is the normalised mean (good enough when the set spans
    well under a hemisphere)."""
    c = dirs.mean(axis=0)
    c /= np.linalg.norm(c)
    return c, float(np.max(np.arccos(np.clip(dirs @ c, -1, 1))))


@dataclass
class Counts:
    cells_visited: int = 0
    dots: int = 0  # 3-component dot products (3 multiplies each)
    divides: int = 0


class RadialIndex:
    def __init__(self, brep: Brep, cells_per_face: int = 32, margin: float = 1e-9):
        """margin (radians) widens each cell's candidate test: a query whose direction is
        rounded (the target's 1.14 fixed point) may land in a neighbouring cell."""
        self.N = cells_per_face
        sc = brep.raw["scene"]
        core_pts = np.array(sc["core_points"], float)
        hull = ConvexHull(core_pts)
        n, c = hull.equations[:, :3], hull.equations[:, 3]
        self.core_m = n / (-c)[:, None]  # gauge vectors n / h
        core_caps = []
        for simplex in hull.simplices:
            dirs = core_pts[simplex] / np.linalg.norm(core_pts[simplex], axis=1, keepdims=True)
            core_caps.append(_cap(dirs))
        self.pyr_m, self.pyr_walls, pyr_caps = [], [], []
        for p in brep.raw["pyramids"]:
            apex, corners = np.array(p["apex"]), np.array(p["corners"])
            ms = []
            for k in range(4):
                a, b = corners[k], corners[(k + 1) % 4]
                nn = np.cross(a - apex, b - apex)
                nn /= np.linalg.norm(nn)
                ms.append(nn / float(nn @ apex))
            self.pyr_m.append(np.array(ms))
            self.pyr_walls.append(np.array([np.cross(corners[k], corners[(k + 1) % 4]) for k in range(4)]))
            dirs = corners / np.linalg.norm(corners, axis=1, keepdims=True)
            pyr_caps.append(_cap(dirs))

        # cell caps and candidate lists
        self.cells_core: list[list[list[int]]] = []
        self.cells_pyr: list[list[list[int]]] = []
        cc = np.array([c for c, _ in core_caps]); cr = np.array([r for _, r in core_caps])
        pc = np.array([c for c, _ in pyr_caps]); pr = np.array([r for _, r in pyr_caps])
        edges = np.linspace(-1, 1, self.N + 1)
        for f in range(6):
            fc, fp = [], []
            for i in range(self.N):
                rc, rp = [], []
                for j in range(self.N):
                    corners = [_cell_dir(f, u, v) for u in (edges[i], edges[i + 1]) for v in (edges[j], edges[j + 1])]
                    centre, rad = _cap(np.array(corners))
                    rc.append([int(x) for x in np.nonzero(np.arccos(np.clip(cc @ centre, -1, 1)) <= cr + rad + margin)[0]])
                    rp.append([int(x) for x in np.nonzero(np.arccos(np.clip(pc @ centre, -1, 1)) <= pr + rad + margin)[0]])
                fc.append(rc)
                fp.append(rp)
            self.cells_core.append(fc)
            self.cells_pyr.append(fp)

    def cell(self, d: np.ndarray) -> tuple[int, int, int]:
        f, u, v = _face_uv(d)
        i = min(self.N - 1, int((u + 1) / 2 * self.N))
        j = min(self.N - 1, int((v + 1) / 2 * self.N))
        return f, i, j

    def radius(self, d: np.ndarray, counts: Counts | None = None) -> float:
        d = np.asarray(d, float)
        d = d / np.linalg.norm(d)
        f, i, j = self.cell(d)
        g = -math.inf
        cand = self.cells_core[f][i][j]
        g_core = max(float(self.core_m[k] @ d) for k in cand)
        g = g_core
        dots = len(cand)
        for p in self.cells_pyr[f][i][j]:
            walls = self.pyr_walls[p]
            inside = True
            for w in walls:
                dots += 1
                if w @ d <= 0:
                    inside = False
                    break
            if not inside:
                continue
            gp = float(np.max(self.pyr_m[p] @ d))
            dots += 4
            g = min(g, gp)
        if counts is not None:
            counts.cells_visited += 1
            counts.dots += dots
            counts.divides += 2  # gnomonic (u, v) and the final 1 / g
        return 1.0 / g

    def memory_bytes(self, bytes_per_index: int = 2, bytes_per_vector: int = 12) -> dict:
        lists = sum(len(c) for f in self.cells_core for r in f for c in r) + \
            sum(len(c) for f in self.cells_pyr for r in f for c in r)
        cells = 6 * self.N * self.N
        vectors = len(self.core_m) + sum(len(m) + len(w) for m, w in zip(self.pyr_m, self.pyr_walls))
        return {
            "cells": cells,
            "candidate_entries": lists,
            "index_bytes": cells * 4 + lists * bytes_per_index,  # per-cell offset + counts, then entries
            "vector_bytes": vectors * bytes_per_vector,  # 3 x 32-bit fixed point
        }

    def stats(self) -> dict:
        nc = [len(c) for f in self.cells_core for r in f for c in r]
        np_ = [len(c) for f in self.cells_pyr for r in f for c in r]
        return {"core_candidates_mean": float(np.mean(nc)), "core_candidates_max": int(max(nc)),
                "pyramid_candidates_mean": float(np.mean(np_)), "pyramid_candidates_max": int(max(np_))}
