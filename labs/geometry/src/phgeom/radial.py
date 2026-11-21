"""The analytic radial model of a scene.

A scene is the union of a convex *core* K (containing the origin strictly in
its interior) with a set of pyramids P_i whose base corners lie in K. As shown
in docs/geometry/construction.md this union is star-shaped with respect to the
origin, and its boundary is described exactly by the radial function

    r(d) = max( r_K(d), max_i r_i(d) )

where, for a unit direction d,

* r_K(d)  = min over core facet planes (n, h) with n.d > 0 of h / (n.d)
* r_i(d)  = min over the four lateral planes of pyramid i of h / (n.d),
            defined only for d inside the pyramid's *footprint* (the cone from
            the origin over its base corners), and -inf elsewhere.

This module evaluates that function in floating point with numpy. It is used
to place secondary pyramids on the first-order terrain and, crucially, as an
oracle that is completely independent of the exact Boolean construction: the
validator compares ray casts against the generated B-rep with this function.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.spatial import ConvexHull


@dataclass
class HalfspaceSet:
    """Planes n.x = h with unit outward normals n and offsets h > 0."""

    normals: np.ndarray  # (m, 3)
    offsets: np.ndarray  # (m,)


def convex_planes(points: np.ndarray) -> HalfspaceSet:
    """Facet planes of the convex hull of ``points`` (offsets relative to the
    origin, so they may be negative if the origin lies outside)."""
    hull = ConvexHull(np.asarray(points, float))
    eq = hull.equations
    return HalfspaceSet(eq[:, :3].copy(), -eq[:, 3].copy())


def core_planes(points: np.ndarray) -> HalfspaceSet:
    hull = ConvexHull(np.asarray(points, float))
    eq = hull.equations  # n.x + c <= 0 inside, |n| = 1
    normals = eq[:, :3]
    offsets = -eq[:, 3]
    if np.any(offsets <= 0):
        raise ValueError("origin is not strictly inside the core")
    return HalfspaceSet(normals, offsets)


def pyramid_lateral_planes(apex: np.ndarray, corners: np.ndarray) -> HalfspaceSet:
    """Outward planes of the four lateral faces (apex, c_k, c_k+1)."""
    normals = []
    offsets = []
    for k in range(4):
        a, b = corners[k], corners[(k + 1) % 4]
        n = np.cross(a - apex, b - apex)
        n /= np.linalg.norm(n)
        h = float(n @ apex)
        normals.append(n)
        offsets.append(h)
    return HalfspaceSet(np.array(normals), np.array(offsets))


def _ray_exit(planes: HalfspaceSet, dirs: np.ndarray) -> np.ndarray:
    """For a convex region containing the origin, the distance along each
    unit direction at which the ray leaves it (min over planes facing the
    ray). Planes with n.d <= 0 never stop the ray."""
    nd = dirs @ planes.normals.T  # (M, m)
    with np.errstate(divide="ignore", invalid="ignore"):
        t = np.where(nd > 0, planes.offsets[None, :] / nd, np.inf)
    return t.min(axis=1)


def in_footprint(corners: np.ndarray, dirs: np.ndarray, strict: bool = True) -> np.ndarray:
    """Directions strictly inside the cone from the origin over the base
    corners (ordered counter-clockwise seen from outside)."""
    ok = np.ones(len(dirs), bool)
    for k in range(4):
        w = np.cross(corners[k], corners[(k + 1) % 4])
        s = dirs @ w
        ok &= (s > 0) if strict else (s >= 0)
    return ok


class RadialModel:
    """r(d) for a scene; see module docstring."""

    def __init__(self, core_points: np.ndarray, pyramids: list[tuple[np.ndarray, np.ndarray]]):
        self.core = core_planes(core_points)
        self.pyramids = [
            (np.asarray(apex, float), np.asarray(corners, float), pyramid_lateral_planes(np.asarray(apex, float), np.asarray(corners, float)))
            for apex, corners in pyramids
        ]

    @staticmethod
    def from_scene(scene) -> "RadialModel":
        return RadialModel(
            scene.core_points,
            [(p.apex, p.corners) for p in scene.pyramids],
        )

    @property
    def core_inradius(self) -> float:
        return float(self.core.offsets.min())

    def core_radius(self, dirs: np.ndarray) -> np.ndarray:
        return _ray_exit(self.core, _unit(dirs))

    def pyramid_radius(self, i: int, dirs: np.ndarray) -> np.ndarray:
        d = _unit(dirs)
        apex, corners, planes = self.pyramids[i]
        r = _ray_exit(planes, d)
        return np.where(in_footprint(corners, d), r, -np.inf)

    def radius_and_source(self, dirs: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """r(d) and the index of the solid attaining it (-1 for the core)."""
        d = _unit(dirs)
        best = self.core_radius(d)
        src = np.full(len(d), -1)
        for i in range(len(self.pyramids)):
            r = self.pyramid_radius(i, d)
            better = r > best
            best = np.where(better, r, best)
            src = np.where(better, i, src)
        return best, src

    def radius(self, dirs: np.ndarray) -> np.ndarray:
        return self.radius_and_source(dirs)[0]


def _unit(d: np.ndarray) -> np.ndarray:
    d = np.atleast_2d(np.asarray(d, float))
    return d / np.linalg.norm(d, axis=1, keepdims=True)
