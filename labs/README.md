# Labs

Experiments on a modern computer. Nothing here is constrained by the eventual
ARM/6502 target.

## Geometry (`labs/geometry`)

Requirements: CGAL ≥ 6.0 (with Boost, GMP and MPFR), nlohmann-json, CMake,
and [uv](https://docs.astral.sh/uv/).

```sh
cmake -S cgal -B cgal/build && cmake --build cgal/build    # builds cgal/build/phbrep (Release)
uv run pytest
```

### Commands

```sh
uv run phgeom scene pierce                       # hand-built scenes: core single pair pierce graze ridge
uv run phgeom scene planetoid --seed 7 --primaries 80 --secondaries 60
uv run phgeom scene planetoid --seed 7 --params '{"primary": {"aspect": {"kind": "uniform", "min": 0.5, "max": 1.0}}}'
uv run phgeom build ../out/planetoid-7.scene.json  # exact construction + independent validation
uv run phgeom build SCENE --exact                  # also write exact rational coordinates
uv run phgeom validate ../out/planetoid-7.brep.json --rays 20000
uv run phgeom scene planetoid --seed 7 --min-feature 2e-3   # refine away small features (see below)
uv run phgeom gallery                              # everything into ../out, plus index.json for the viewer
uv run phgeom gallery --no-refine                  # ... without minimum-feature-size refinement
uv run phgeom budget ../out/planetoid-1.brep.json  # per-frame line budget along chase-camera flights
uv run phgeom video ../out/planetoid-1.brep.json   # seamlessly looping one-orbit video (needs ffmpeg)
```

**Minimum feature size.** Exact construction reproduces near-coincidences as
slivers and very short edges. `--min-feature EPS` (in units of R; default
`--min-turn 1` degree) runs a local search over the generator's own choices
until no edge, sliver or neck is smaller than EPS and no drawn edge is
flatter than the minimum turn. The accepted perturbations go into the scene's
params, so the result is reproducible from (seed, params). The gallery
refines its planetoids to 2×10⁻³ R, reusing the tables committed in
`refinements/`. If you change a gallery planetoid's parameters, its stored
table no longer matches and it is refined afresh. See
docs/geometry/construction.md §6.1.

`phbrep SCENE.json -o OUT.brep.json` can also be run directly. It prints each
exact check as it runs, and exits with 0 (valid), 2 (validation failure) or
1 (error, including precondition failures). `--fast` skips the
self-intersection and star-shape certificates and exits with 3 if everything
else passed; refinement uses it for its inner builds.

Generator parameters (with defaults) are in `DEFAULT_PLANETOID_PARAMS` in
`src/phgeom/scene.py`. Distributions are `{"kind": "uniform", "min", "max"}`,
`{"kind": "lognormal", "median", "sigma", "min", "max"}` or a constant.

## Viewer (`labs/viewer`)

A static page; serve `labs/` and open `/viewer/`:

```sh
python3 -m http.server 8000      # from labs/
open http://localhost:8000/viewer/
```

* Hidden-surface-removed wireframe of the **structural edges only**: the faces
  are drawn black, so they occlude. Toggle the render triangulation (`T`) to
  see the edges that are deliberately *not* drawn.
* Edge colours by kind (pyramid ridge, pyramid ∩ pyramid, pyramid foot,
  core), by ridge/valley, or in "arcade" colours by generation.
* Solid faces coloured by source pyramid (`S`), x-ray hidden edges (`X`),
  face normals (`N`), vertices (`V`), and the reference sphere.
* Hide core facets (`C`): the core faces still occlude, as black opaque
  plains, but core∩core edges are not drawn. Only the pyramid feet remain, so
  nothing can be seen through the gaps. This is the closest to the intended
  game look; try `?model=planetoid-1&opts=nocore,nomarkers&edges=arcade`.
* Click a face for its provenance, loops, holes, area and plane; shift-click
  to select its source pyramid. Selecting a pyramid highlights its exposed
  faces and draws its complete source solid, buried part included, dashed.
* "Short edges" marks features below a threshold (`M` toggles the markers);
  use it to find slivers.
* Statistics and the full exact validation report for the loaded model.
* URL parameters: `?model=pierce&cam=x,y,z&target=x,y,z&opts=solid,xray,tris,normals,verts,nocore,sphere,nomarkers&edges=kind|convexity|arcade`.
  Any `.brep.json` can also be dropped onto the page.

The trackball camera has no privileged "up", in keeping with the brief.
