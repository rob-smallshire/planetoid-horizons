# Planetoid geometry: construction, analysis and architecture

Status: first milestone implemented in `labs/geometry` and `labs/viewer`
(November 2026). Every model in the gallery is constructed in exact
arithmetic and carries a machine-checked validation report.

![Planetoid with 80 primary and 79 secondary pyramids, arcade colours](../images/planetoid-1-s80-arcade.png)

## 1. Summary

* The planetoid is the union of a **convex polyhedral core** K and a set of
  **radial square pyramids**, each extended by a buried "cone" into a convex
  *support* (the core or a primary pyramid). With this construction the solid
  is **provably star-shaped** about the centre, and its surface is exactly the
  graph of the radial function r(d) = max(r_K(d), maxᵢ rᵢ(d)) over directions d.
* The union is computed by **exact Boolean corefinement** (CGAL 6.2,
  `Polygon_mesh_processing::corefine_and_compute_union`, Epeck kernel). Inputs
  are doubles, which are exact rationals, so every predicate and every
  constructed vertex is exact. There are no tolerances anywhere in the
  construction.
* The polygonal B-rep is extracted by **exact plane identity**, not by
  coplanarity tolerances. Each union triangle's oriented plane is put into
  canonical rational form and looked up among the source planes. Maximal
  connected same-plane regions are the faces, and vertices incident to only
  one or two faces are removed (they are exactly coplanar or collinear). What
  remains are the structural vertices, the edge chains between them, and
  faces with holes.
* The tool **proves its own postconditions exactly**: closed, outward-oriented,
  free of self-intersections, Euler characteristic of a sphere, two faces per
  edge, no coplanar neighbours, exactly planar faces, render triangles tiling
  each face, and star-shapedness (§5). A separate floating-point validator
  shares no code with the tool. It re-checks the file and compares thousands of
  ray casts against the analytic r(d), agreeing to ~10⁻¹⁵.
* Generation is fast: the exact union of 270 solids takes 1.0 s, and most of
  the run time is validation.

The remaining problems are **aesthetic and conditioning** issues, not
correctness ones: slivers from near-coincidences, and fragmented exposed core.
They are discussed in §6 and are the next things to work on.

## 2. The construction

### 2.1 Definitions

* **Reference sphere** S_R: radius R about the origin O. It positions features
  and is never rendered.
* **Core** K: the convex hull of a finite point set. In the generator this is
  every primary base corner plus blue-noise "fill" points on S_R. Fill points
  inside any pyramid footprint are discarded, because they could only poke
  through that pyramid as spikes. O must lie strictly inside K.
* **Radial pyramid** P: apex A, four base corners c₀..c₃ (counter-clockwise
  seen from outside), base perpendicular to the axis u = A/|A|.
  * *Primary* (as in the brief): corners on S_R at angular half-diagonal δ,
    rotated by a uniform random angle about u, apex at height
    `aspect × width` above the base plane.
  * *Secondary*: axis direction d, apex at r₁(d) + h, where r₁ is the
    first-order terrain radius along d. Lateral edges descend with a slope set
    by a nominal width w at the terrain level, and are extended downward until
    the base lies inside a convex support (below).
* **Support** Σ(P): a convex solid known to lie inside the planetoid that
  contains P's base corners. It is K for every primary, and K or the buried
  cone of a primary for a secondary.
* **Inner point** q(P): a point strictly inside Σ(P), below the base.
* **Cone** C(P) = conv(q, A, c₀..c₃). This is what the exact tool unions. It
  is a strictly convex polyhedron with 8 triangular faces: 4 lateral
  (A, cₖ, cₖ₊₁) and 4 buried walls (q, cₖ₊₁, cₖ).
* **Planetoid** Π = K ∪ ⋃ C(Pᵢ).

### 2.2 Why the cones, and why the union is unchanged

conv(q, base) ⊂ Σ(P) because Σ is convex and contains q and the corners.
Therefore C(P) ⊂ P ∪ Σ(P) ⊂ P ∪ Π, and

    Π = K ∪ ⋃ C(Pᵢ) = K ∪ ⋃ Pᵢ.

The cone is only a *better-conditioned representative* of the same solid. It
has no face coplanar with a core facet. A bare primary pyramid's base would
lie exactly in the core's boundary, a coplanar overlap; the walls touch the
core boundary at most along the base chord.

### 2.3 Star-shapedness: the core is necessary

A naked pyramid is not star-shaped about O: a ray through its base enters the
base and leaves through a lateral face. A union of naked pyramids also has
holes between them. The core fixes both problems:

* K is convex with O inside, so it is star-shaped about O.
* conv(O, Pᵢ) is convex and contains O, so it is star-shaped about O.
* conv(O, Pᵢ) ∖ Pᵢ = conv(O, baseᵢ) ⊂ Π, because baseᵢ ⊂ Σᵢ ⊂ Π and Π
  (inductively: primaries first, then secondaries) is star-shaped. So
  Π = K ∪ ⋃ conv(O, Pᵢ).
* A union of sets that are star-shaped about the same point is star-shaped
  about it.

Every ray from O therefore meets Π in a segment [0, r(d)], with

    r(d) = max( r_K(d), maxᵢ rᵢ(d) ),
    r_K(d) = min over core facets (n, h), n·d > 0, of h / (n·d),
    rᵢ(d) = min over the 4 lateral planes of Pᵢ of h / (n·d)  if d is in Pᵢ's footprint, else −∞.

For "exactly one boundary point" we also need the boundary to contain no
radial segment. That holds if every boundary face lies on a plane with O
*strictly* on its inner side. Core facets satisfy this because O is interior
to K. Lateral faces satisfy it because O lies beyond the base, on the
opposite side from the apex. Walls never reach the boundary, because q is
strictly inside Σ. The tool checks all three conditions exactly (§5), so the
brief's requirement is established by the construction and certified for
every model, not assumed.

An aside on gauge functions: 1/r(d) is the gauge (Minkowski functional) of
Π. For each convex piece it is a maximum of linear functions of d, and the
union takes the minimum. The surface is therefore the lower envelope of
convex piecewise-linear homogeneous functions. This is a clean way to see
why the problem is "really" a 2-dimensional arrangement on the sphere, and it
underlies the alternative architecture in §7.3.

### 2.4 Secondary pyramids

The brief specifies secondary pyramids by their position on the first-order
*surface* and their radial axis, but leaves their base undefined. Putting the
base on the terrain surface would expose radial walls wherever the terrain
slopes, which would break star-shapedness. Instead the secondary is extended
downward with its own slope until its base fits inside a convex support:

1. Try the core K: scan the depth t and take the shallowest depth at which all
   four corners clear K by at least half the best clearance available.
2. Otherwise try the buried cones of primaries whose footprint contains the
   axis.
3. If no support fits, reject the secondary. In practice about 1 in 80 is
   rejected, when a wide secondary sits on a tall narrow peak.

The base, walls and the large buried part of the secondary's faces are
hidden. Only the part above the first-order terrain is exposed, which gives
exactly the oblique emergence the brief asks for (see the `pierce`, `graze`
and `ridge` scenes).

## 3. Issues in the brief: inconsistencies, ambiguities and decisions

1. **"Corners on the reference sphere" cannot be exact.** Points computed
   with sin and cos are not exactly on any sphere in floating point. Nothing
   depends on it: the core is the hull of the corners *as given*. The sphere
   is a placement device only, as the brief intends.

2. **The visible foot of a primary is generally not its base.** The hull of
   points on a sphere is their spherical Delaunay triangulation, so a base
   chord cₖcₖ₊₁ is a core edge only if it happens to be a Delaunay edge.
   Otherwise core facets run *above* the chord (at radius ≈ 0.95R for a
   30° pyramid), and the lateral face meets them along a bent polyline (see
   lateral face 1 in the `pierce` scene: 5 vertices, not 3). This is correct
   geometry, but it means "corners on the sphere" does not produce clean
   square footprints. If clean feet matter, bury the primary bases too
   (extend them like secondaries) and let the core define the "sea level";
   see §6.2.

3. **The core is not optional, and it is visible.** Between pyramids the
   surface *is* the core: flat triangular "plains". In the current planetoids
   these are 11–23% of the area but 37–65% of the faces (with the default low slopes), because the core
   fragments into many small facets around pyramid feet. The brief's wish to
   avoid plains is a density and size tuning problem, but the fragmentation
   is structural (§6.2).

4. **Secondary pyramids need a base rule.** Resolved as in §2.4. The nominal
   secondary width is measured at the terrain level on the axis. On slopes
   the exposed size depends on the relative slope of the two pyramids: when
   a secondary's downhill face is nearly parallel to the host face, its
   exposed footprint runs far downhill (the `graze` scene: 58° versus 56°).
   Consider constraining secondary face slopes to exceed the host's by a
   margin.

5. **"Base width and height from distributions."** Implemented as a width
   distribution (via the angular half-diagonal δ) and an **aspect**
   (height/width) distribution, with occasional "tall" peaks. Independent
   width and height distributions produce absurd needles and pancakes. This
   is easy to change.

6. **"Coplanar subdivisions eliminated wherever possible."** In exact
   arithmetic this is always possible, and the extraction does it completely:
   adjacent faces never share a plane (checked). The consequence is that
   faces are **arbitrary simple polygons with holes**: up to 22 vertices, and
   one face in ~300 has a hole in the large models. Two *disjoint* faces may
   lie on the same plane, which is correct: they are different regions of the
   same pyramid face. Any convex decomposition wanted at runtime must be a
   *derived* representation whose extra edges are flagged as non-structural.
   The render triangulation is the first example.

7. **"Every edge belongs to exactly two faces" presumes a manifold.** Unions
   can be non-manifold when solids touch exactly, at an edge or a vertex.
   This has probability zero for random inputs, *except* for designed
   contacts: primary corners lie exactly on the core boundary. The extraction
   checks manifoldness explicitly (consistent twin chains, one outer loop per
   face, Euler characteristic). A non-manifold result would fail validation,
   not pass silently.

8. **Exact is not the same as well-conditioned.** The brief asks for "robust
   handling of intersecting and nearly coincident planes". Exact arithmetic
   handles them *correctly*: the result is topologically valid. But a nearly
   coincident pair of planes produces a genuine sliver face or very short edge
   (down to 1.2×10⁻⁶ R before refinement). These are meaningless at game
   scale and would collapse under fixed-point rounding. The fix is a
   **minimum-feature-size policy in the generator** (§6.1), not tolerances in
   the geometry; it is implemented, and gallery planetoids have no feature
   below 2×10⁻³ R.

9. **Rounded vertices are not coplanar.** Exact vertices are rationals; the
   JSON stores the nearest doubles, and a later ARM format will store fixed
   point. A polygon with more than 3 vertices is then only approximately
   planar (the residual is ~3×10⁻¹⁶ R now, but will be ~2⁻¹⁶ R in 16.16
   fixed point). The authoritative model should therefore be **planes plus
   combinatorics**, with vertices derived. Collision and elevation queries
   should use the face *planes*, which stay exactly consistent with the
   star-shape argument, rather than re-deriving planes from rounded vertices.
   The file already stores both.

10. **Deterministic generation from a seed**, with two subtleties:
    * The generator uses `sin`/`cos` from the platform libm, so seed → scene
      is reproducible on a given platform only. The **scene file** stores
      round-trippable doubles and is the authoritative input. Scene → B-rep is
      exact, so it is bit-reproducible on any platform.
    * CGAL's corefinement orders its output by memory address in places, so
      raw mesh numbering varied from run to run. The extraction renumbers
      everything canonically from the exact geometry: vertices sorted
      lexicographically, then faces and edges. This was found by the
      determinism test and fixed.

11. **Flight ceiling and terrain height.** The tallest peaks reach 1.5R. If
    the flight ceiling (relative to the nominal radius) is below the highest
    terrain, mountains become walls the ship must fly around, which may be
    exactly what is wanted. Either way, the generator should report the
    terrain radius range (it does: `min_vertex_radius`, `max_vertex_radius`)
    so the ceiling can be set against it.

12. **Scanner.** A stereographic projection from the antipode maps the
    player-centred hemisphere to a disc of radius 2R·tan(45°) = 2R, so the
    hemisphere boundary is a finite circle, as the brief wants. Nothing
    inconsistent; noted only because "upper surface hemisphere" should read
    "the hemisphere centred on the player's radial direction".

## 4. Degenerate cases and how they are handled

| Case | Handling | Test |
|---|---|---|
| Fully coincident solids (duplicate pyramid) | Exact corefinement handles coplanar overlapping faces; the result equals the single pyramid | `test_duplicate_pyramid_is_idempotent` |
| Pyramid entirely inside another | Vanishes; no faces | `test_buried_pyramid_vanishes` |
| Coplanar core facets (cospherical coplanar points) | Merged by exact plane identity | (by construction) |
| Primary corners exactly on the core boundary | Designed contact; exact predicates | every planetoid |
| Small pyramid piercing a face interior | Face with one quadrilateral hole, concave collar | `test_small_pyramid_piercing_a_face` |
| Grazing emergence across a ridge | Long, many-sided exposed region | `graze` scene |
| Secondary on a ridge or a base edge | Cuts two faces, or a face and the core | `ridge` scene |
| Pinch vertices (a face touching itself at a vertex) | Loop walk rotates through the face's own triangles; a vertex is structural if the face sequence around it changes more than twice | (by construction) |
| Corefinement vertices in the middle of an edge | Exactly collinear (two distinct planes); removed; counted as `interior_points` | every model |
| Walls exposed (support violated) | Precondition fails exactly before the union; a post-check rejects any triangle on a wall-only plane | `test_precondition_violation_is_rejected` |
| Nearly coincident planes | Exact and valid, but produces slivers: a *quality* problem | metrics `min_edge_length`, `min_face_area`, viewer "short edges" |

## 5. Validation

Exact checks, run by `phbrep` on every model and written into the output
under `validation.checks`:

* **Preconditions**: the core is a polyhedron with O strictly inside; every
  cone is strictly convex and outward-oriented; inner points are strictly
  inside, and corners inside, their support; O is strictly inside every
  lateral plane.
* **Union mesh**: closed; no degenerate triangles; every triangle lies
  *exactly* on an oriented source plane; no triangle on a buried wall plane;
  no self-intersections; outward-oriented; positive volume.
* **B-rep**: every boundary loop contains a structural vertex; every edge
  chain has a consistent twin (two faces, opposite orientation); one outer
  loop per face; V − E + F − H = 2 (H = holes; sphere topology); vertex
  degree ≥ 3; no duplicate edges; no edge between two faces of the same plane
  (so no artificial edges); every face vertex satisfies its plane equation
  exactly; loop/edge incidences consistent; render triangles tile each face
  exactly (exact vector-area identity).
* **Star-shapedness certificate**: (a) every face plane has O strictly on its
  inner side, so the central projection of the surface onto the unit sphere
  is an orientation-preserving local homeomorphism; (b) one generic ray
  (verified to miss all edges) crosses the surface exactly once, so the
  projection is a covering of degree 1. Together these mean every ray from O
  meets the surface exactly once.

The **independent validator** (`phgeom validate`, Python/numpy, sharing no
code with the tool) re-derives the Euler characteristic, the directed-edge
pairing, vertex degrees, planarity residuals, loop orientation, front-facing,
and render-mesh watertightness and tiling. It then casts thousands of seeded
random rays from O and checks that each hits exactly once, that the hit
radius equals the analytic r(d) of §2.3, and that the hit face's source
pyramid equals the analytic argmax. Results so far: every ray hits once, the
maximum radial error is 4×10⁻¹⁵ R, and source agreement is 100%.

Automated tests (`uv run pytest`, 20 tests) cover generation determinism,
bit-exact scene round trips, frame orthonormality, blue-noise evenness,
pyramid geometry, the analytic model, and the milestone cases with their
analytically known topology. They also cover degeneracies, rejection of
precondition violations, determinism of the exact construction (identical
JSON across runs), and the validator's ability to detect tampering.

## 6. Results and open problems

| model | pyramids | V | E | F | holes | max face verts | core area | min edge / R | time s (union) |
|---|---|---|---|---|---|---|---|---|---|
| core | 0 | 48 | 138 | 92 | 0 | 3 | 100% | 3.1e-01 | 0.0 (0.00) |
| single | 1 | 53 | 153 | 102 | 0 | 3 | 95% | 3.2e-01 | 0.0 (0.00) |
| pair | 2 | 61 | 170 | 111 | 0 | 5 | 92% | 3.0e-02 | 0.0 (0.00) |
| pierce | 2 | 58 | 159 | 104 | 1 | 7 | 94% | 6.7e-02 | 0.0 (0.00) |
| graze | 2 | 60 | 162 | 104 | 0 | 8 | 92% | 4.1e-02 | 0.0 (0.00) |
| ridge | 3 | 71 | 179 | 110 | 0 | 7 | 92% | 5.7e-03 | 0.1 (0.00) |
| planetoid-1 | 80 | 1270 | 2351 | 1083 | 0 | 20 | 23% | 1.1e-04 | 4.3 (0.15) |
| planetoid-2 | 80 | 1174 | 2132 | 960 | 0 | 14 | 19% | 1.2e-06 | 5.0 (0.19) |
| planetoid-1-steep | 80 | 991 | 1780 | 791 | 0 | 12 | 13% | 2.7e-05 | 4.6 (0.15) |
| planetoid-1-s80 | 160 | 1974 | 3426 | 1460 | 6 | 20 | 21% | 2.6e-06 | 9.9 (0.36) |
| planetoid-3-s160 | 270 | 3026 | 4994 | 1975 | 5 | 22 | 11% | 2.7e-05 | 29.6 (1.05) |

(Apple M1 Max, single-threaded. Most of the time goes on exact validation,
chiefly the self-intersection test and the ray-crossing certificate.)

![The pierce test case: a quadrilateral collar where the small pyramid emerges](../images/pierce-closeup.png)

### 6.0 Look: lower slopes, hidden core facets

The default primary aspect (height/width) is U(0.18, 0.38), with a 10% chance
of a ×2.6 steep peak. This replaces the original U(0.35, 0.75) with ×1.9
peaks, which is kept as the `planetoid-1-steep` gallery model for comparison.
Pyramid shapes come from their own random stream, so the two share an
identical layout and widths. In the viewer, with core facets hidden (the core
still occludes as opaque black plains, and only pyramid feet are drawn), this
is the closest so far to the intended look:

![planetoid-1, core facets hidden](../images/planetoid-1-nocore.png)

### 6.1 Minimum feature size

Exact construction faithfully reproduces near-coincidences in its input as
slivers, very short edges and creases between nearly coplanar faces. These
are meaningless at game scale and would collapse under fixed-point rounding.
They are removed **in the generator**, by changing its free choices; the
geometry kernel is never touched.

**Measures** (`phgeom/features.py`), in units of R:

* *Local feature size* of a face: the smallest of its edge lengths and of the
  distances from each of its vertices to each non-incident edge of the same
  face. This catches short edges, slivers (a thin triangle's height) and
  narrow necks in larger polygons.
* *Flat edges*: edges whose faces turn by less than a minimum angle. They are
  drawn but barely visible.

Defaults: ε = 2×10⁻³ R and 1°. Before refinement, planetoid-1 has 123 such
features: 58 short edges, 13 necks and 52 flat edges, the shortest edge being
1.1×10⁻⁴ R.

**Provenance.** Every feature is attributed to the generator choices that
own it: `p<i>` for primary i, `s<j>` for the j-th secondary draw, and `f<k>`
for core fill candidate k. Owners come from the source planes of the faces
meeting at the feature, and from the core points at its vertices. The core
points are input doubles, so they survive into the B-rep bit for bit. About
70% of features involve the core, because the core is the hull of the
pyramid corners: wherever one pyramid's corner lands near another pyramid's
face, or corners are nearly co-circular, the core must have a sliver or a
shallow crease.

**Search** (`phgeom/refine.py`). This is a local search with the exact
construction in the loop:

1. Pick at most one owner per small feature, never two keys that co-own a
   feature, so that each key's effect can be judged on its own.
2. Give each picked key a fresh, *small* perturbation attempt: a rotation
   nudge of up to 4°, doubling with each attempt; then a height change of up
   to a few percent; then a small move of the axis. Fill points are jittered
   and eventually dropped.
3. Keep each key's attempt only if the number of features it owns fell.
   Revert the whole round if the reconciled total rose, so the total never
   increases.

Two first attempts failed instructively. *Random re-rolls* of the owners do
not converge, because a re-rolled pyramid has, on average, as many
near-coincidences as before; the count hovered around 60–120 for 25
iterations. *Judging keys without a monotone guard* let the total wander
upward. With small moves and accept/revert it converges.

Inner builds use `phbrep --fast`, which skips the self-intersection and
star certificates (exit status 3, and the report records the omission), so
a round costs about 1.5 s. The final model is always built and validated in
full, and the independent validator re-checks the minimum feature size of
any refined model (`min_feature_size`). The accepted perturbation table is
stored in the scene's params, so a refined planetoid is reproducible from
(seed, params) alone. It is also committed under `labs/geometry/refinements/`
so that the gallery need not search again; a stored table is used only when
the seed, base params and thresholds match, and the result is re-verified.

| model | small features before | after | rounds | perturbed keys | min edge / R after |
|---|---|---|---|---|---|
| planetoid-1 | 123 | 0 | 90 | 59 | 2.5e-03 |
| planetoid-2 | 81 | 0 | 87 | 44 | 2.1e-03 |
| planetoid-1-steep | 95 | 0 | 47 | 50 | 2.2e-03 |

Each converged in a few minutes. **Known limitation:** with many secondaries
it does not yet converge reliably. planetoid-1-s80 went from 165 small
features to 6 in 100 rounds and stalled, so the gallery builds the two
secondary-heavy models unrefined. The diagnosed causes and fixes, not yet
implemented, are:

* Moves are too large (a 4° rotation moves a corner ~10ε), so they
  decorrelate a pyramid from its neighbours. They should be sized in units
  of ε.
* Each attempt replaces, rather than adds to, a key's earlier accepted fix.
  Accepted moves should accumulate.

### 6.2 Core aesthetics, and a recommendation withdrawn

An earlier version of this section recommended **burying the primary
bases** in an independent, smooth core. It was implemented and measured,
and it is withdrawn. It reduces small features (123 → 25 on planetoid-1)
but destroys the look. A shallow pyramid's lateral edges are almost tangent
to the sphere: at aspect 0.18 the edge line never gets below about 0.999R.
So its base can only be inside a core that passes *through* its corners.
Lowering the corners even 3% to fit an independent core steepens the faces
enough to halve the visible footprint. In the experiment 70% of the surface
became exposed core, and no two pyramids intersected at all.

Shallow pyramids therefore need the brief's construction, in which the core
is the hull of the corners, and the slivers that this core produces are
handled by refinement (§6.1). Other options for the exposed core remain:

* Increase density or width so that plains shrink.
* Treat exposed core as a distinct terrain class, such as landing zones for
  humans.
* In the game view, core facets are already drawn as opaque black plains
  with no core-to-core edges (§6.0).

### 6.3 Other next steps

* **Radial query structure.** Because the surface is star-shaped, the
  central projection of its faces tiles the unit sphere. Elevation, ray and
  clearance queries become point location in a spherical subdivision. Use a
  cube-map (six gnomonic charts) with per-cell face lists: under the gnomonic
  projection each face is an exact straight-edged polygon, so the cells can
  be built exactly. This is ideal for fixed-point ARM code.
* **Human placement**: faces with a slope (normal versus radial) below a
  threshold and an inscribed circle above a minimum size.
* **Binary runtime format** derived from the B-rep: face planes, vertex
  table, edge table with face pairs, and the cube-map index.

## 7. Architecture

### 7.1 Pipeline

```
 seed + params ──► [phgeom scene]  (Python)  ──► *.scene.json   authoritative input:
                    blue-noise axes, pyramid                    doubles, round-trippable
                    shapes, core points,
                    supports, inner points
                                │
                                ▼
                   [phbrep]  (C++, CGAL Epeck, exact)
                    1. core = convex_hull_3(points); cones; preconditions (exact)
                    2. union by sequential corefinement; prune lazy DAGs
                    3. classify triangles by canonical exact plane
                    4. faces = connected same-plane regions; structural vertices
                    5. loops, edge chains + twins, holes (exact signed area)
                    6. canonical renumbering
                    7. constrained Delaunay render triangulation per face
                    8. exact validation + metrics
                                │
                                ▼
                         *.brep.json  ──► [phgeom validate]  independent check
                                │
                                ▼
                    [labs/viewer]  three.js inspector
```

Separating scene generation (cheap, iterative, Python) from exact
construction (C++, deterministic) lets the generator evolve freely, for
example with feature-size feedback loops, without touching the kernel.

### 7.2 Choice of techniques and libraries

* **CGAL 6.2, Epeck kernel, PMP corefinement** (chosen). Exact, documented to
  handle coplanar and coincident configurations, and fast enough that speed
  is irrelevant at this scale. Its triangulated output is *not* a problem
  here, because the polygonal structure is recovered **exactly**: every output
  triangle lies on one of the known source planes, and identity of oriented
  planes is decidable in rational arithmetic. This is the opposite of the
  rejected "recover structure from a triangle mesh with tolerances"
  approach: nothing is approximated, and the merge is a proof obligation that
  is checked.
* **CGAL Nef_polyhedron_3** (considered). Gives maximal planar faces
  directly, but is typically one to two orders of magnitude slower and far
  more memory-hungry. It is worth keeping as a cross-check for small scenes.
* **Manifold** (considered). A very fast and robust floating-point Boolean
  library using symbolic perturbation. Its results are not exact planes,
  which complicates exact face merging; a candidate only if we later need
  online Booleans.
* **OpenCascade and other tolerance-based B-rep kernels** (rejected).
  Tolerance semantics are exactly what the brief warns against.
* **Radial sampling or height-field envelopes** (rejected, as the brief
  says). The radial function is used here only as an *oracle* for validation.

### 7.3 An alternative worth remembering

Because the surface is the lower envelope of the gauges of convex pieces
(§2.3), it could be computed directly as an **arrangement on the sphere**.
Project every source face gnomonically, and compute the minimisation diagram
of the linear functions n·d/h in each chart; CGAL's Arrangement_2 and
envelope packages do this exactly. This would produce the radial query
structure and the B-rep in one step, with no 3D Booleans. It is more code
than corefinement, so it is deferred. If the corefinement route ever proves
limiting, this is the principled replacement.

## 8. Repository layout

* `labs/geometry/src/phgeom/`: scene generation (`scene.py`, `sampling.py`,
  `rng.py`), analytic model (`radial.py`), independent validator
  (`validate.py`), CLI (`cli.py`).
* `labs/geometry/cgal/`: the exact tool `phbrep`.
* `labs/geometry/tests/`: pytest suite.
* `labs/viewer/`: three.js inspector.
* `labs/out/`: generated scenes and B-reps (not committed).
* `docs/geometry/formats.md`: file formats.
