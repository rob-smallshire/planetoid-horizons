# File formats

Both formats are JSON, chosen for inspectability. Doubles are written in
shortest round-trip form, so reading and re-writing loses nothing.
Coordinates are in units of the scene; the reference radius is
`reference_radius`. All polygons and triangles are wound **counter-clockwise
seen from outside**.

## Scene (`*.scene.json`)

The authoritative input to the exact construction. Seeds are a convenience:
the scene file, not the seed, guarantees reproduction (see
construction.md §3.10).

```jsonc
{
  "format": "planetoid-horizons/scene",
  "version": 1,
  "name": "planetoid-1",
  "description": "…",
  "seed": 1,                         // null for hand-built scenes
  "params": {                        // generator parameters used; with "seed" they reproduce the scene
    …,
    "perturb": { "p12": 3, "s4": 1, "f7": 2 },   // refinement: perturbation attempt per generator key
    "refinement": { "min_feature", "min_turn_deg", "rounds", "converged", "remaining_features", "perturbed" }
  },
  "reference_radius": 1.0,
  "core": { "points": [[x, y, z], …],     // core = convex hull of these; origin strictly inside
            "owners": ["p0", …, "f3", …] }, // generator key owning each point (optional)
  "pyramids": [
    {
      "id": 0,                       // must equal the index in this array
      "generation": 1,               // 1 primary, 2 secondary
      "axis": [x, y, z],             // unit radial direction (informational)
      "rotation": 0.3,               // radians about the axis (informational)
      "apex": [x, y, z],
      "corners": [[x, y, z] ×4],     // CCW from outside
      "inner": [x, y, z],            // strictly inside the support, below the base
      "support": -1,                 // -1 core, else id of an earlier primary
      "nominal": { … }               // generator's nominal dimensions (informational)
    }
  ]
}
```

The solid is `hull(core.points) ∪ ⋃ hull(inner, apex, corners)`.
Preconditions, all checked exactly by `phbrep`: the origin is strictly inside
the core; each cone is strictly convex; `inner` is strictly inside, and the
corners are inside, the support; the origin is strictly inside every lateral
plane (apex, cₖ, cₖ₊₁).

## B-rep (`*.brep.json`)

Written by `phbrep`. Indices are 0-based.

```jsonc
{
  "format": "planetoid-horizons/brep",
  "version": 1,
  "name": "…",
  "scene": { "name", "description", "seed", "params", "reference_radius", "core_points", "core_point_owners" },
  "pyramids": [ … ],                 // the scene's pyramid entries, verbatim

  "planes": [                        // only planes carrying at least one face
    { "normal": [nx, ny, nz],        // unit, outward
      "offset": h,                   // plane: normal · x = h  (h > 0: front-facing from centre)
      "sources": [ { "kind": "core" | "lateral", "pyramid": -1 | id, "index": k } ],
      "exact": ["a", "b", "c", "d"]  // only with --exact: rationals, a x + b y + c z + d = 0
    }
  ],

  "vertices": [[x, y, z], …],        // structural vertices only (≥ 3 incident faces),
                                     // sorted lexicographically by exact coordinates
  "vertices_exact": [["p/q", …]],    // only with --exact

  "faces": [
    { "plane": i,
      "source": { "kind", "pyramid", "index" },   // first source of the plane
      "loops": [[v, …], [v, …], …],  // loops[0] outer (CCW); loops[1..] holes (CW, seen from outside)
      "loop_edges": [[e, …], …],     // parallel to loops: e ≥ 0 means edge e traversed v0→v1,
                                     // ~e (= -e-1) means traversed v1→v0
      "union_triangles": n }         // corefinement triangles merged into this face
  ],

  "edges": [
    { "v": [v0, v1],                 // v0 < v1
      "faces": [left, right],        // left traverses v0→v1, right traverses v1→v0
      "convex": true,                // ridge (true) or valley (false), decided exactly
      "interior_points": n }         // collinear corefinement vertices removed from this edge
  ],

  "triangles": {                     // render triangulation: constrained Delaunay per face,
    "indices": [a, b, c, …],         // using structural vertices only; NOT part of the wireframe
    "face": [f, …]                   // owning face per triangle
  },

  "validation": { "ok": true, "checks": [ { "name", "passed", "detail" } ] },
                                     // a --fast build has a failed "validation.thorough" check
  "metrics": { "vertices", "edges", "faces", "holes", "min_edge_length", … },
  "timings_s": { "solids", "union", "brep", "validate", "total" }
}
```

Invariants (all verified): V − E + F − H = 2; every edge appears exactly once
in each direction across all `loop_edges`; the two faces of an edge have
different planes; every face vertex lies on its plane exactly (before
rounding to double); triangles tile their faces.

Faces are maximal: two faces sharing a plane are never adjacent along an
edge, although they may touch at a vertex. Faces can be non-convex and can
have holes.
