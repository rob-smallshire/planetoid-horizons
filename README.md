# Planetoid Horizons

A three-dimensional reinterpretation of Acornsoft's *Planetoid* (the BBC Micro
*Defender*) on a small, closed, polyhedral world of intersecting pyramids.
The eventual target is the Acorn ARM Evaluation System with a BBC Micro
host. The current work is the offline geometry, developed and validated on a
modern machine.

* [docs/brief.md](docs/brief.md): the project brief.
* [docs/geometry/construction.md](docs/geometry/construction.md): the
  geometric construction, proofs, analysis of the brief, architecture and
  status. **Start here.**
* [docs/geometry/formats.md](docs/geometry/formats.md): scene and B-rep file
  formats.
* [docs/decisions.md](docs/decisions.md): design decisions taken so far, with
  their evidence.
* [docs/runtime/line-budget.md](docs/runtime/line-budget.md): measured
  per-frame line budget for a chase camera against Nick Jameson's 6502 line
  routines; it fits at about 8–12 fps.
* [docs/runtime/game-budget.md](docs/runtime/game-budget.md): whole-scene
  budget (terrain plus ship, raiders, motherships and humans) across
  MODES 1, 2, 4 and 5.
* [docs/runtime/terrain-queries.md](docs/runtime/terrain-queries.md): exact
  terrain-radius queries (altimeter, collision, clearance) from a cube-map
  index of convex solids.
* [docs/runtime/hidden-lines.md](docs/runtime/hidden-lines.md): selection-only
  hidden-line removal for the ARM (back-face culling plus a floating
  horizon, with opaque plains), scored against exact.

## Layout

```
docs/                 notes, analysis, formats, images
labs/                 modern-computer experiments (not the shipped game)
  geometry/           Python package `phgeom`: scene generation, analytic model, validator, CLI
    cgal/             C++ exact construction tool `phbrep` (CGAL)
    tests/            pytest suite
  viewer/             three.js geometry inspector
  out/                generated scenes and B-reps (git-ignored)
```

The eventual ARM and 6502 game sources will live alongside `labs/`.

## Quick start (macOS)

```sh
brew install cgal nlohmann-json cmake          # CGAL brings Boost, GMP, MPFR
cmake -S labs/geometry/cgal -B labs/geometry/cgal/build
cmake --build labs/geometry/cgal/build

cd labs/geometry
uv run pytest                                  # 20 tests
uv run phgeom gallery                          # build + validate all sample models into labs/out

cd ..
python3 -m http.server 8000                    # then open http://localhost:8000/viewer/
```

See [labs/README.md](labs/README.md) for more.
