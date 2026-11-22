"""The terrain's radius in a direction, in integers, as the ARM finds it.

The planetoid is star-shaped and a union of convex solids: the core, and one
per pyramid (docs/geometry/construction.md). Along a unit direction d the
terrain's radius is 1 / g(d), where g is the smallest of the solids' gauges
that apply, a gauge being the largest m . d over the solid's planes (m = n / h,
precomputed). A pyramid applies only inside its four walls. A cube map
(N x N cells a face) lists the candidate solids of each cell, so a query is a
cell lookup, a few dot products, and one division. This is labs'
radial_index (exact), in fixed point: the game's geometry carries the index
(phgeom game-geometry: gauges and walls in 1.14, the cells' lists widened by
a margin for rounded directions).

It gives the terrain beneath the ship (the camera's clearance, the altimeter,
collision) and, later, line-of-sight tests for sprites. arm/radial.s does
exactly this.
"""

from __future__ import annotations

from dataclasses import dataclass

from .render_ref import idiv, m16

S = 8192  # world units per R


@dataclass
class Radial:
    n: int
    core_m: list
    pyramids: list           # {"walls": [4 x 3], "m": [4 x 3]}, 1.14
    cells_core: list         # per cell (f, i, j) in order, core indices
    cells_pyr: list          # pyramid indices

    @classmethod
    def from_geometry(cls, doc: dict) -> "Radial":
        r = doc["radial"]
        return cls(r["N"], r["core_m"], r["pyramids"], r["cells_core"], r["cells_pyr"])


def dot(a, b) -> int:
    """2.28, from 1.14 vectors."""
    return m16(a[0], b[0]) + m16(a[1], b[1]) + m16(a[2], b[2])


def cell(rad: Radial, d) -> int:
    """The cube-map cell of d (1.14): the face of its largest coordinate (first of equals),
    then the other two coordinates over it, N cells across."""
    ax = [abs(c) for c in d]
    a = 0 if ax[0] >= ax[1] and ax[0] >= ax[2] else (1 if ax[1] >= ax[2] else 2)
    f = 2 * a + (0 if d[a] > 0 else 1)
    o = [k for k in range(3) if k != a]
    half = rad.n // 2
    i, j = (min(rad.n - 1, idiv(m16(d[k] + ax[a], half), ax[a], 12)) for k in o)
    return (f * rad.n + i) * rad.n + j


def radius(rad: Radial, d) -> int:
    """The terrain's radius along d (1.14, unit), world units."""
    c = cell(rad, d)
    g = max(dot(rad.core_m[k], d) for k in rad.cells_core[c])
    for p in rad.cells_pyr[c]:
        pyr = rad.pyramids[p]
        if all(dot(w, d) > 0 for w in pyr["walls"]):
            g = min(g, max(dot(m, d) for m in pyr["m"]))
    return idiv(1 << 27, g >> 14, 16)  # S / (g / 2^28), with g to 14 bits


def blob_words(rad: Radial) -> list[int]:
    """The index as arm/radial.s reads it, position-independent (offsets from its start):
    5 header words (N, then the byte offsets of the cells, the entries, the core gauges and
    the pyramids); a word a cell, (first entry << 8) | (core count << 3) | pyramid count;
    the entries, each the byte offset of a core gauge (3 words) or a pyramid (4 walls,
    then 4 gauges: 24 words)."""
    ncells = 6 * rad.n * rad.n
    entries, cells = [], []
    head = 5
    cells_at = 4 * head
    entries_at = cells_at + 4 * ncells
    n_entries = sum(len(c) for c in rad.cells_core) + sum(len(p) for p in rad.cells_pyr)
    core_at = entries_at + 4 * n_entries
    pyr_at = core_at + 12 * len(rad.core_m)
    for cc, cp in zip(rad.cells_core, rad.cells_pyr):
        assert len(cc) < 16 and len(cp) < 8
        cells.append((len(entries) << 8) | (len(cc) << 3) | len(cp))
        entries += [core_at + 12 * k for k in cc] + [pyr_at + 96 * p for p in cp]
    vectors = [c for m in rad.core_m for c in m]
    for p in rad.pyramids:
        vectors += [c for v in p["walls"] + p["m"] for c in v]
    return [rad.n, cells_at, entries_at, core_at, pyr_at] + cells + entries + vectors
