"""Data for the browser gameplay prototype (labs/prototype).

Exports, as one JSON file, everything the prototype needs so that nothing is
re-derived in JavaScript:

* terrain: vertices, faces (plane, convex source group, vertex and edge
  lists), edges (vertices, faces, whether drawn), pyramid apexes (for the
  hidden-line ordering);
* the exact radial index (radial_index.RadialIndex): gauge vectors and the
  per-cell candidate lists, for terrain height, collision and occlusion;
* sprites, pre-rendered by sim.sprite for MODE 2 at every size step and
  rotation (pitches for the ship; lights on and off for motherships), as
  palette-index strings;
* starting positions for humans (on low ground) and motherships.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from .radial_index import FACES, RadialIndex
from .rng import Rng
from .sim import BBC, MODES, ROTATIONS_DEG, SIZE_STEPS, game_art, rotsprite, sprite
from .validate import Brep

PALETTE = ["black", "red", "green", "yellow", "blue", "magenta", "cyan", "white"]  # index 8: opaque black


def _sprite_entry(kind, h, ri, light=True):
    if kind == "raider":            # (the art's own colours, all sixteen)
        px = rotsprite(game_art(kind), h, ROTATIONS_DEG[ri], MODES["mode2"].pixel_aspect)
        return {"w": len(px[0]), "h": len(px), "ax": len(px[0]) // 2, "ay": len(px) // 2,
                "px": [row.replace(".", "0") for row in px]}
    img, mask, ax, ay = sprite(kind, h, ri, "mode2", light)
    rgb_to_index = {tuple(BBC[c]): i for i, c in enumerate(PALETTE)}
    rows = []
    for j in range(mask.shape[0]):
        row = []
        for i in range(mask.shape[1]):
            if not mask[j, i]:
                row.append("0")
            else:
                k = rgb_to_index[tuple(int(x) for x in img[j, i])]
                row.append("8" if k == 0 else str(k))
        rows.append("".join(row))
    return {"w": int(mask.shape[1]), "h": int(mask.shape[0]), "ax": int(ax), "ay": int(ay), "px": rows}


def sprite_set() -> dict:
    """Every sprite the prototype draws: per kind, per size step, per rotation, a
    _sprite_entry (palette-index rows, anchor). Motherships with their lights on and off."""
    sprites = {}
    for kind in ("raider", "human", "ship", "ship-up", "ship-down"):
        sprites[kind] = [[_sprite_entry(kind, h, ri) for ri in range(len(ROTATIONS_DEG))] for h in SIZE_STEPS[kind]]
    sprites["mothership"] = [[_sprite_entry("mothership", h, ri, True) for ri in range(len(ROTATIONS_DEG))]
                             for h in SIZE_STEPS["mothership"]]
    sprites["mothership-off"] = [[_sprite_entry("mothership", h, ri, False) for ri in range(len(ROTATIONS_DEG))]
                                 for h in SIZE_STEPS["mothership"]]
    sprites["ship3d"] = ship3d_set()
    return sprites


def ship3d_set() -> list:
    """The ship from its 3D model (shipmodel): per view (camera elevation, then pitch: level,
    nose up, nose down; shipmodel.ELEVATIONS x PITCHES), per bank rotation (ROLLS, the game's
    five), a _sprite_entry's dict."""
    from . import shipmodel as SM
    out = []
    for e in SM.ELEVATIONS:
        for p in SM.PITCHES:
            row = []
            for r in SM.ROLLS:
                px, ax, ay = SM.render(e, p, r, SM.SCALE)
                row.append({"w": int(px.shape[1]), "h": int(px.shape[0]), "ax": int(ax), "ay": int(ay),
                            "px": ["".join(str(int(v)) for v in line) for line in px]})
            out.append(row)
    return out


def starting_positions(ix: RadialIndex, R: float = 1.0, seed: int = 7) -> tuple[list, list]:
    """The prototype's starting positions, as unit directions: 24 humans on low ground
    (terrain below 1.03 R), then 3 motherships (above the atmosphere)."""
    rng = Rng(seed)
    humans = []
    while len(humans) < 24:
        d = np.array(rng.unit_vector())
        if ix.radius(d) < 1.03 * R:
            humans.append([float(x) for x in d])
    motherships = [[float(x) for x in rng.unit_vector()] for _ in range(3)]
    return humans, motherships


def export(brep: Brep, out_filepath: Path, cells_per_face: int = 32, seed: int = 7) -> dict:
    R = float(brep.raw["scene"]["reference_radius"])
    P = brep.vertices
    faces = []
    for f in brep.faces:
        pl = brep.planes[f["plane"]]
        src = f["source"]
        faces.append({
            "n": [round(float(x), 12) for x in pl["normal"]],
            "h": float(pl["offset"]),
            "core": src["kind"] == "core",
            "pyr": src["pyramid"],
            "verts": sorted({v for loop in f["loops"] for v in loop}),
            "edges": sorted({(le if le >= 0 else ~le) for loop in f["loop_edges"] for le in loop}),
        })
    edges = []
    for e in brep.edges:
        a, b = e["faces"]
        drawable = not (faces[a]["core"] and faces[b]["core"])
        edges.append([e["v"][0], e["v"][1], a, b, 1 if drawable else 0])

    ix = RadialIndex(brep, cells_per_face)
    core_lists, pyr_lists = [], []
    for f in range(6):
        for i in range(ix.N):
            for j in range(ix.N):
                core_lists.append(ix.cells_core[f][i][j])
                pyr_lists.append(ix.cells_pyr[f][i][j])

    sprites = sprite_set()

    humans, motherships = starting_positions(ix, R, seed)

    data = {
        "format": "planetoid-horizons/prototype",
        "version": 1,
        "name": brep.raw["name"],
        "R": R,
        "vertices": [[float(x) for x in p] for p in P],
        "faces": faces,
        "edges": edges,
        "pyramid_apex": [p["apex"] for p in brep.raw["pyramids"]],
        "index": {
            "N": ix.N,
            "faces": FACES,
            "core_m": ix.core_m.tolist(),
            "pyr_m": [m.tolist() for m in ix.pyr_m],
            "pyr_walls": [w.tolist() for w in ix.pyr_walls],
            "cells_core": core_lists,
            "cells_pyr": pyr_lists,
        },
        "sprites": sprites,
        "sprite_steps": SIZE_STEPS,
        "rotations_deg": list(ROTATIONS_DEG),
        "humans": humans,
        "motherships": motherships,
    }
    out_filepath.parent.mkdir(parents=True, exist_ok=True)
    out_filepath.write_text(json.dumps(data, separators=(",", ":")))
    return {"bytes": out_filepath.stat().st_size, "faces": len(faces), "edges": len(edges)}
