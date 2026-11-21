"""Scenes: the explicit, authoritative input to the exact construction.

A scene lists

* the *core*: a finite point set whose convex hull K contains the origin
  strictly in its interior,
* the *pyramids*: for each, an apex, four base corners (counter-clockwise seen
  from outside) and an ``inner`` point strictly inside K on the pyramid's
  axis. The exact tool builds each pyramid as the convex solid
  hull(inner, apex, corners) -- the pyramid plus a buried "cone" down to the
  inner point. Because the corners lie in K, the union with K is exactly the
  same as with the bare pyramids, but every solid is now a simple convex
  polyhedron with no faces coplanar with the core.

All numbers are IEEE doubles written in shortest round-trip form, so a scene
file reproduces the exact construction bit-for-bit on any machine.
"""

from __future__ import annotations

import json
import math
import zlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from .radial import HalfspaceSet, RadialModel, convex_planes, core_planes, in_footprint
from .rng import Distribution, Rng
from .sampling import best_candidate_directions, tangent_frame

SCENE_FORMAT = "planetoid-horizons/scene"
SCENE_VERSION = 1


@dataclass
class Pyramid:
    id: int
    generation: int  # 1 = primary, 2 = secondary
    axis: np.ndarray  # unit radial direction
    rotation: float  # radians about the axis
    apex: np.ndarray
    corners: np.ndarray  # (4, 3) CCW from outside
    inner: np.ndarray | None = None
    support: int = -1  # -1: the core; otherwise the id of a primary pyramid
    nominal: dict[str, float] = field(default_factory=dict)

    def to_json(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "generation": self.generation,
            "axis": _floats(self.axis),
            "rotation": self.rotation,
            "apex": _floats(self.apex),
            "corners": [_floats(c) for c in self.corners],
            "inner": _floats(self.inner),
            "support": self.support,
            "nominal": self.nominal,
        }

    @staticmethod
    def from_json(o: dict[str, Any]) -> "Pyramid":
        return Pyramid(
            id=o["id"],
            generation=o["generation"],
            axis=np.array(o["axis"], float),
            rotation=o["rotation"],
            apex=np.array(o["apex"], float),
            corners=np.array(o["corners"], float),
            inner=np.array(o["inner"], float),
            support=o.get("support", -1),
            nominal=o.get("nominal", {}),
        )


@dataclass
class Scene:
    name: str
    description: str
    reference_radius: float
    core_points: np.ndarray
    pyramids: list[Pyramid]
    seed: int | None = None
    params: dict[str, Any] = field(default_factory=dict)
    # Generator key owning each core point ("p<i>" primary corner, "f<k>" fill
    # point); used to attribute small features to generator choices.
    core_owners: list[str] | None = None

    def to_json(self) -> dict[str, Any]:
        return {
            "format": SCENE_FORMAT,
            "version": SCENE_VERSION,
            "name": self.name,
            "description": self.description,
            "seed": self.seed,
            "params": self.params,
            "reference_radius": self.reference_radius,
            "core": {"points": [_floats(p) for p in self.core_points],
                     **({"owners": self.core_owners} if self.core_owners else {})},
            "pyramids": [p.to_json() for p in self.pyramids],
        }

    @staticmethod
    def from_json(o: dict[str, Any]) -> "Scene":
        if o.get("format") != SCENE_FORMAT:
            raise ValueError(f"not a scene file (format={o.get('format')!r})")
        return Scene(
            name=o["name"],
            description=o.get("description", ""),
            reference_radius=o["reference_radius"],
            core_points=np.array(o["core"]["points"], float),
            pyramids=[Pyramid.from_json(p) for p in o["pyramids"]],
            seed=o.get("seed"),
            params=o.get("params", {}),
            core_owners=o["core"].get("owners"),
        )

    def save(self, filepath: Path) -> None:
        filepath.write_text(json.dumps(self.to_json(), indent=1) + "\n")

    @staticmethod
    def load(filepath: Path) -> "Scene":
        return Scene.from_json(json.loads(Path(filepath).read_text()))


def _floats(v) -> list[float]:
    return [float(x) for x in np.asarray(v, float)]


# ---------------------------------------------------------------------------
# Pyramid constructors
# ---------------------------------------------------------------------------


def primary_pyramid(
    pid: int, axis: np.ndarray, radius: float, half_diagonal: float, aspect: float, rotation: float
) -> Pyramid:
    """A primary pyramid exactly as in the brief: square base perpendicular to
    ``axis`` with its corners on the reference sphere.

    ``half_diagonal`` is the angle subtended at the centre between the axis and
    a corner. The base side is w = sqrt(2) R sin(half_diagonal) and the apex
    stands ``aspect * w`` above the base plane.
    """
    u = axis / np.linalg.norm(axis)
    e1, e2 = tangent_frame(u, rotation)
    cd, sd = math.cos(half_diagonal), math.sin(half_diagonal)
    corners = np.array(
        [radius * (cd * u + sd * (math.cos(k * math.pi / 2) * e1 + math.sin(k * math.pi / 2) * e2)) for k in range(4)]
    )
    width = math.sqrt(2.0) * radius * sd
    height = aspect * width
    apex = (radius * cd + height) * u
    return Pyramid(
        pid, 1, u, rotation, apex, corners,
        nominal={"half_diagonal": half_diagonal, "width": width, "height": height, "aspect": aspect},
    )


def buried_pyramid(
    pid: int,
    generation: int,
    axis: np.ndarray,
    apex_radius: float,
    slope: float,
    rotation: float,
    supports: list[tuple[int, HalfspaceSet, np.ndarray]],
    nominal: dict[str, float] | None = None,
    min_margin: float = 1e-3,
) -> Pyramid | None:
    """A radial square pyramid with apex at ``apex_radius * axis`` whose
    lateral edges descend with ``slope`` (half-diagonal growth per unit of
    axial depth), extended downwards until its base lies inside one of the
    convex ``supports`` -- (support id, its halfspaces, a point strictly
    inside it) -- so that the base and the buried walls are hidden.

    The corner at axial depth t below the apex is (rA - t) u + t s e_k. For
    each support we scan t and keep the shallowest depth whose clearance
    (minimum distance of the corners inside the support) reaches half the best
    clearance available. Returns None when no support can contain the base.
    """
    u = axis / np.linalg.norm(axis)
    e1, e2 = tangent_frame(u, rotation)
    dirs = np.array([math.cos(k * math.pi / 2) * e1 + math.sin(k * math.pi / 2) * e2 for k in range(4)])
    ra, s = apex_radius, slope
    ts = np.linspace(0.0, ra, 400)[1:-1]
    # corners[t_index, k, :]
    corners_t = (ra - ts)[:, None, None] * u[None, None, :] + (ts * s)[:, None, None] * dirs[None, :, :]

    best = None  # (support_id, t, margin, inner_point)
    for sid, planes, interior in supports:
        # clearance of every corner inside the support, for every t
        dist = planes.offsets[None, None, :] - corners_t @ planes.normals.T  # (T, 4, m)
        margin = dist.min(axis=(1, 2))
        mmax = float(margin.max())
        if mmax <= min_margin:
            continue
        i = int(np.argmax(margin >= 0.5 * mmax))
        t = float(ts[i])
        base_centre = (ra - t) * u
        # Strictly inside the support (convex combination of the strictly
        # interior base centre with an interior point) and below the base.
        inner = base_centre + 0.25 * (interior - base_centre)
        if best is None or sid == -1:
            best = (sid, t, float(margin[i]), inner, base_centre)
        if sid == -1:
            break  # prefer the core when it works
    if best is None:
        return None
    sid, t, _, inner, base_centre = best
    corners = base_centre[None, :] + t * s * dirs
    return Pyramid(pid, generation, u, rotation, ra * u, corners, inner=inner, support=sid,
                   nominal=dict(nominal or {}))


# ---------------------------------------------------------------------------
# Core and inner points
# ---------------------------------------------------------------------------


def fill_points(
    rng: Rng, n: int, radius: float, avoid: list[Pyramid], min_separation: float = 0.0,
    drop: set[int] | None = None,
    jitter: dict[int, np.ndarray] | None = None,
) -> tuple[np.ndarray, list[int]]:
    """Blue-noise points on the reference sphere for the core hull.

    The candidates depend only on ``rng``, not on the pyramids, so fill point
    k keeps its identity when pyramids change. Candidates are discarded if
    they fall within a pyramid footprint (they could poke up through its
    lateral faces as spikes), lie within ``min_separation`` radians of a
    pyramid corner (they would make slivers of core), or are in ``drop``.
    Returns the kept points and their candidate indices.
    """
    if n <= 0:
        return np.zeros((0, 3)), []
    dirs = best_candidate_directions(rng, n)
    keep = np.ones(len(dirs), bool)
    for k, d in (jitter or {}).items():
        if k < len(dirs):
            dirs[k] = d
    for p in avoid:
        keep &= ~in_footprint(p.corners, dirs, strict=False)
    if min_separation > 0 and avoid:
        corners = np.vstack([p.corners for p in avoid])
        corners = corners / np.linalg.norm(corners, axis=1, keepdims=True)
        keep &= (dirs @ corners.T).max(axis=1) < math.cos(min_separation)
    for k in drop or ():
        if k < len(keep):
            keep[k] = False
    idx = [int(k) for k in np.nonzero(keep)[0]]
    return radius * dirs[keep], idx


def assign_inner_points(core_points: np.ndarray, pyramids: list[Pyramid], fraction: float = 0.5) -> float:
    """Set each pyramid's inner point on its axis at ``fraction`` of the core
    inradius, which is strictly inside the core. Returns the inradius."""
    inradius = float(core_planes(core_points).offsets.min())
    for p in pyramids:
        if p.generation == 1:
            p.inner = fraction * inradius * p.axis
    return inradius


# ---------------------------------------------------------------------------
# Hand-built test scenes (milestone cases 2-4)
# ---------------------------------------------------------------------------

DEFAULT_CORE_FILL = 48
DEFAULT_FILL_SEPARATION_DEG = 8.0


def _finish(name, description, radius, pyramids, rng, core_fill=DEFAULT_CORE_FILL, params=None, seed=None) -> Scene:
    corner_pts = np.vstack([p.corners for p in pyramids if p.generation == 1]) if any(p.generation == 1 for p in pyramids) else np.zeros((0, 3))
    primaries = [p for p in pyramids if p.generation == 1]
    fill, fill_idx = fill_points(rng, core_fill, radius, primaries, math.radians(DEFAULT_FILL_SEPARATION_DEG))
    core = np.vstack([corner_pts, fill])
    owners = [f"p{p.id}" for p in primaries for _ in range(4)] + [f"f{k}" for k in fill_idx]
    assign_inner_points(core, pyramids)
    return Scene(name, description, radius, core, pyramids, seed=seed, params=params or {}, core_owners=owners)


def scene_core_only(seed: int = 1) -> Scene:
    rng = Rng(seed)
    return _finish("core", "Milestone 1: the convex polyhedral core alone.", 1.0, [], rng, seed=seed)


def scene_single(seed: int = 1) -> Scene:
    rng = Rng(seed)
    p = primary_pyramid(0, np.array([0.0, 0.0, 1.0]), 1.0, math.radians(24), 0.8, 0.3)
    return _finish("single", "Milestone 2: one radial square pyramid on the core.", 1.0, [p], rng, seed=seed)


def scene_pair(seed: int = 1) -> Scene:
    rng = Rng(seed)
    a = primary_pyramid(0, np.array([0.0, 0.0, 1.0]), 1.0, math.radians(24), 0.8, 0.3)
    axis_b = np.array([math.sin(math.radians(20)), 0.0, math.cos(math.radians(20))])
    b = primary_pyramid(1, axis_b, 1.0, math.radians(18), 1.1, 1.1)
    return _finish("pair", "Milestone 3: two overlapping primary pyramids.", 1.0, [a, b], rng, seed=seed)


def _face_point(p: Pyramid, k: int, wa: float, wb: float) -> np.ndarray:
    """A point on lateral face k (apex, c_k, c_k+1) with barycentric weights
    (1 - wa - wb, wa, wb)."""
    return (1 - wa - wb) * p.apex + wa * p.corners[k] + wb * p.corners[(k + 1) % 4]


def supports_for(core_points: np.ndarray, primaries: list[Pyramid]) -> list[tuple[int, HalfspaceSet, np.ndarray]]:
    """Convex solids that may contain the buried base of a secondary pyramid:
    the core, and the buried cone hull(inner, apex, corners) of each primary.
    Each comes with a point strictly inside it."""
    out = [(-1, core_planes(core_points), np.zeros(3))]
    for q in primaries:
        verts = np.vstack([q.inner[None, :], q.apex[None, :], q.corners])
        out.append((q.id, convex_planes(verts), verts.mean(axis=0)))
    return out


def _secondary_at(pid, model: RadialModel, supports, direction, width, height, rotation) -> Pyramid | None:
    u = direction / np.linalg.norm(direction)
    r_terrain = float(model.radius(u[None, :])[0])
    slope = (width / math.sqrt(2.0)) / height
    # Only supports whose footprint contains the axis can plausibly hold the
    # base, plus the core.
    near = [sp for sp in supports if sp[0] == -1 or in_footprint(model.pyramids[sp[0]][1], u[None, :])[0]]
    return buried_pyramid(
        pid, 2, u, r_terrain + height, slope, rotation, near,
        nominal={"width": width, "height": height, "terrain_radius": r_terrain},
    )


def _with_secondaries(scene: Scene, specs) -> Scene:
    model = RadialModel.from_scene(scene)
    supports = supports_for(scene.core_points, [q for q in scene.pyramids if q.generation == 1])
    for direction, width, height, rotation in specs:
        sec = _secondary_at(len(scene.pyramids), model, supports, np.asarray(direction, float), width, height, rotation)
        if sec is None:
            raise ValueError("secondary pyramid has no feasible support")
        scene.pyramids.append(sec)
    return scene


def scene_pierce(seed: int = 1) -> Scene:
    """Milestone 4: a small secondary pyramid emerging obliquely through the
    interior of one triangular face of a large primary pyramid. The large face
    must become a polygon with one quadrilateral hole."""
    rng = Rng(seed)
    big = primary_pyramid(0, np.array([0.0, 0.0, 1.0]), 1.0, math.radians(30), 0.5, 0.0)
    scene = _finish("pierce", "Milestone 4: a small radial pyramid piercing the interior of a large pyramid's face.",
                    1.0, [big], rng, seed=seed)
    return _with_secondaries(scene, [(_face_point(big, 0, 0.3, 0.3), 0.08, 0.10, 0.4)])


def scene_graze(seed: int = 1) -> Scene:
    """A small pyramid whose downhill face is nearly parallel to the slope it
    emerges from, so its footprint runs far downhill and across a ridge."""
    rng = Rng(seed)
    big = primary_pyramid(0, np.array([0.0, 0.0, 1.0]), 1.0, math.radians(30), 0.75, 0.0)
    scene = _finish("graze", "A small pyramid emerging at a grazing angle and running across a ridge.",
                    1.0, [big], rng, seed=seed)
    return _with_secondaries(scene, [(_face_point(big, 0, 0.3, 0.3), 0.10, 0.08, 0.4)])


def scene_ridge(seed: int = 1) -> Scene:
    """A secondary straddling a ridge of a primary, and another straddling a
    base edge, so that it cuts both a lateral face and the core."""
    rng = Rng(seed)
    big = primary_pyramid(0, np.array([0.0, 0.0, 1.0]), 1.0, math.radians(30), 0.75, 0.0)
    scene = _finish("ridge", "Secondary pyramids straddling a primary ridge and a primary base edge.",
                    1.0, [big], rng, seed=seed)
    return _with_secondaries(scene, [
        (0.55 * big.apex + 0.45 * big.corners[1], 0.12, 0.10, 0.2),
        (0.5 * big.corners[2] + 0.5 * big.corners[3], 0.14, 0.12, 0.7),
    ])


# ---------------------------------------------------------------------------
# Procedural planetoid
# ---------------------------------------------------------------------------

DEFAULT_PLANETOID_PARAMS: dict[str, Any] = {
    "reference_radius": 1.0,
    "primary": {
        "count": 80,
        "half_diagonal_deg": {"kind": "lognormal", "median": 17.0, "sigma": 0.25, "min": 10.0, "max": 28.0},
        # Low slopes with the occasional steep peak (the look chosen in Nov 2026; see docs §6.0).
        "aspect": {"kind": "uniform", "min": 0.18, "max": 0.38},
        "tall_probability": 0.1,
        "tall_aspect_factor": 2.6,
    },
    "core": {"fill_count": 40, "fill_min_separation_deg": DEFAULT_FILL_SEPARATION_DEG},
    "secondary": {
        "count": 0,
        "width": {"kind": "uniform", "min": 0.05, "max": 0.11},
        "aspect": {"kind": "uniform", "min": 0.5, "max": 1.0},
    },
}


def _merge(base: dict, override: dict) -> dict:
    out = dict(base)
    for k, v in override.items():
        out[k] = _merge(base[k], v) if isinstance(v, dict) and isinstance(base.get(k), dict) and "kind" not in v else v
    return out


def _perturbation_rng(seed: int, key: str, attempt: int) -> Rng:
    return Rng(zlib.crc32(f"{seed}:{key}:{attempt}".encode()))


def _jitter_axis(u: np.ndarray, rng: Rng, max_angle: float) -> np.ndarray:
    e, _ = tangent_frame(u, rng.uniform(0.0, 2.0 * math.pi))
    a = rng.uniform(0.3, 1.0) * max_angle
    v = math.cos(a) * u + math.sin(a) * e
    return v / np.linalg.norm(v)


def _perturb_shape(rng: Rng, attempt: int, u, rot: float, aspect: float, angular_size: float):
    """A small, escalating perturbation of one pyramid, relative to its base
    draw: a rotation nudge of up to 4 degrees doubling with each attempt
    (capped at 45 degrees); from the 3rd attempt a height change of up to 3%
    per attempt (capped at 15%); from the 5th a move of the axis by up to 2%
    of the pyramid's angular size per attempt (capped at 15%).

    Small moves matter: a pyramid re-rolled at random has, on average, as many
    near-coincidences with its neighbours as it had before."""
    rot += rng.uniform(-1.0, 1.0) * math.radians(min(45.0, 4.0 * 2 ** (attempt - 1)))
    if attempt >= 3:
        aspect *= 1.0 + rng.uniform(-1.0, 1.0) * min(0.15, 0.03 * attempt)
    if attempt >= 5:
        u = _jitter_axis(u, rng, min(0.15, 0.02 * attempt) * angular_size)
    return u, rot, aspect


SECONDARY_DROP_AFTER = 12
FILL_DROP_AFTER = 6


def _clone(rng: Rng) -> Rng:
    import copy
    return copy.deepcopy(rng)


def generate_planetoid(seed: int, params: dict[str, Any] | None = None, name: str | None = None) -> Scene:
    """Procedural planetoid from (seed, params).

    ``params["perturb"]`` maps generator keys to perturbation attempt ids:
    ``p<i>`` primary i, ``s<j>`` secondary draw j, ``f<k>`` core fill
    candidate k. Each perturbation is drawn from a stream keyed by
    (seed, key, attempt) and applied to that item's base draw, so every other
    draw is unaffected and the result is reproducible. The table is written by
    ``refine.py``.
    """
    p = _merge(DEFAULT_PLANETOID_PARAMS, params or {})
    perturb: dict[str, int] = dict(p.get("perturb", {}))
    radius = float(p["reference_radius"])
    root = Rng(seed)
    rng_dirs, rng_shape, rng_fill, rng_sec = root.fork(), root.fork(), root.fork(), root.fork()

    pp = p["primary"]
    hd = Distribution.from_json(pp["half_diagonal_deg"])
    asp = Distribution.from_json(pp["aspect"])
    axes = best_candidate_directions(rng_dirs, int(pp["count"]))
    pyramids: list[Pyramid] = []
    for i, u in enumerate(axes):
        delta = math.radians(hd.sample(rng_shape))
        aspect = asp.sample(rng_shape)
        if rng_shape.chance(pp["tall_probability"]):
            aspect *= pp["tall_aspect_factor"]
        rot = rng_shape.uniform(0.0, 2.0 * math.pi)
        c = perturb.get(f"p{i}", 0)
        if c:
            u, rot, aspect = _perturb_shape(_perturbation_rng(seed, f"p{i}", c), c, u, rot, aspect, delta)
        pyr = primary_pyramid(i, u, radius, delta, aspect, rot)
        pyr.nominal["draw_index"] = i
        pyramids.append(pyr)

    # Core: the primary corners plus blue-noise fill points. Fill candidates
    # depend only on their own stream, so fill point k keeps its identity when
    # pyramids are perturbed.
    pc = p["core"]
    n_fill = int(pc["fill_count"])
    drop = {int(k[1:]) for k, c in perturb.items() if k.startswith("f") and c >= FILL_DROP_AFTER}
    jitter = {}
    if n_fill:
        spacing = math.sqrt(4 * math.pi / n_fill)
        base_dirs = best_candidate_directions(_clone(rng_fill), n_fill)
        for k, c in perturb.items():
            if k.startswith("f") and 0 < c < FILL_DROP_AFTER and int(k[1:]) < n_fill:
                j = int(k[1:])
                jitter[j] = _jitter_axis(base_dirs[j], _perturbation_rng(seed, k, c), 0.05 * c * spacing)
    corner_pts = np.vstack([q.corners for q in pyramids]) if pyramids else np.zeros((0, 3))
    fill, fill_idx = fill_points(rng_fill, n_fill, radius, pyramids,
                                 math.radians(pc["fill_min_separation_deg"]), drop, jitter)
    core = np.vstack([corner_pts, fill])
    owners = [f"p{q.id}" for q in pyramids for _ in range(4)] + [f"f{k}" for k in fill_idx]
    assign_inner_points(core, pyramids)

    sp = p["secondary"]
    n_sec = int(sp["count"])
    rejected = dropped = 0
    if n_sec:
        model = RadialModel(core, [(q.apex, q.corners) for q in pyramids])
        supports = supports_for(core, pyramids)
        wd = Distribution.from_json(sp["width"])
        ad = Distribution.from_json(sp["aspect"])
        dirs = best_candidate_directions(rng_sec, n_sec)
        for j, d in enumerate(dirs):
            w = wd.sample(rng_sec) * radius
            aspect = ad.sample(rng_sec)
            rot = rng_sec.uniform(0.0, 2.0 * math.pi)
            c = perturb.get(f"s{j}", 0)
            if c >= SECONDARY_DROP_AFTER:
                dropped += 1
                continue
            if c:
                d, rot, aspect = _perturb_shape(_perturbation_rng(seed, f"s{j}", c), c, d, rot, aspect, w / radius)
            sec = _secondary_at(len(pyramids), model, supports, d, w, aspect * w, rot)
            if sec is None:
                rejected += 1
            else:
                sec.nominal["draw_index"] = j
                pyramids.append(sec)
    p = dict(p, secondary=dict(sp, rejected=rejected, dropped=dropped))

    return Scene(
        name or f"planetoid-{seed}",
        f"Procedural planetoid: {pp['count']} primary, {n_sec - rejected - dropped} secondary pyramids.",
        radius, core, pyramids, seed=seed, params=p, core_owners=owners,
    )


NAMED_SCENES = {
    "core": scene_core_only,
    "single": scene_single,
    "pair": scene_pair,
    "pierce": scene_pierce,
    "graze": scene_graze,
    "ridge": scene_ridge,
}
