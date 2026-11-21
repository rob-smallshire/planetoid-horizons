"""Even, direction-free point distributions on the unit sphere."""

from __future__ import annotations

import math

import numpy as np

from .rng import Rng


def best_candidate_directions(
    rng: Rng, n: int, candidates: int = 24, existing: np.ndarray | None = None
) -> np.ndarray:
    """Mitchell's best-candidate blue-noise sampling on the unit sphere.

    Each new point is the one, of ``candidates`` uniformly drawn directions,
    farthest (in chordal distance) from all points chosen so far. This gives a
    Poisson-disc-like distribution with no clusters and no large gaps, and,
    unlike a Fibonacci lattice, no privileged axis.

    ``existing`` points (if given) repel the new points but are not returned.
    """
    pts: list[np.ndarray] = []
    fixed = np.zeros((0, 3)) if existing is None else np.asarray(existing, float)
    for _ in range(n):
        cands = np.array([rng.unit_vector() for _ in range(candidates)])
        ref = np.vstack([fixed, *pts]) if pts else fixed
        if len(ref) == 0:
            pts.append(cands[0])
            continue
        # max over candidates of (min distance to reference set)
        d2 = ((cands[:, None, :] - ref[None, :, :]) ** 2).sum(axis=2).min(axis=1)
        pts.append(cands[int(np.argmax(d2))])
    return np.array(pts).reshape(-1, 3)


def tangent_frame(u: np.ndarray, theta: float) -> tuple[np.ndarray, np.ndarray]:
    """An orthonormal tangent basis (e1, e2) at unit vector ``u`` with
    e1 x e2 = u, rotated by ``theta`` about ``u``.

    The un-rotated basis depends on the coordinate axes, but ``theta`` is drawn
    uniformly, so the resulting frame has no preferred orientation.
    """
    u = u / np.linalg.norm(u)
    a = np.zeros(3)
    a[int(np.argmin(np.abs(u)))] = 1.0
    t1 = np.cross(u, a)
    t1 /= np.linalg.norm(t1)
    t2 = np.cross(u, t1)
    c, s = math.cos(theta), math.sin(theta)
    e1 = c * t1 + s * t2
    e2 = np.cross(u, e1)
    return e1, e2
