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

## Gameplay prototype (`labs/prototype`)

A browser prototype for evaluating the mechanics. It draws a MODE 2
framebuffer (160×256, 8 colours) at 25 fps, using what the BBC and ARM pair
would draw:

* terrain by back-face culling plus the agreed floating horizon with owner
  check;
* pre-rendered sprites with five rotations, size steps and whole-sprite
  occlusion through the exact terrain index;
* the oblique stereographic scanner and the altimeter.

```sh
cd labs/geometry && uv run phgeom proto-data ../out/planetoid-1.brep.json   # writes ../out/proto/planetoid.json
cd .. && python3 -m http.server 8000                                         # then open http://localhost:8000/prototype/
```

Keys:

* <kbd>Z</kbd>/<kbd>X</kbd> bank left and right, <kbd>K</kbd>/<kbd>M</kbd>
  climb and descend (altitude holds without input), <kbd>Space</kbd> thrust
  and <kbd>C</kbd> reverse thrust, which are mutually exclusive; holding
  both coasts. Speed decays to a hover. Reversing keeps the ship facing
  forward with the camera behind, for backing away from raiders that have
  slipped between the camera and the ship. The speed bar is magenta in
  reverse, and the assist looks along the direction of travel.
* <kbd>L</kbd> laser: straight, range-limited and stopped by terrain. It is
  aimed along the chord to the point at your own altitude at full range
  (0.8R of arc), about 20° below level at cruise. A truly level straight
  beam climbs away from the curving planetoid: from 1.12R it is about 0.1R
  above anything at your altitude by mid-range, and its vanishing point is
  above the top of the screen. The chord beam's vanishing point is about
  row 100, midway between the ship and the HUD.
* <kbd>;</kbd> bomb: ballistic under central gravity, lofted, so it can
  reach motherships above the 1.45R ceiling. Motherships take three hits.
* <kbd>A</kbd> terrain-following assist, which only ever adds climb;
  <kbd>D</kbd> drop line.
* <kbd>P</kbd> pause, <kbd>Enter</kbd> restart.

Rules (Defender's loop):

* Raiders pursue their mission and ignore the player. Each descends from a
  mothership, grabs a human and carries it slowly up (about 19 s) to the
  nearest living mothership, where the human is lost and the raider docks.
  So each raider costs at most one human, and destroying motherships slows
  the abductions. Raiders patrol when no humans are left.
* Undefended, the planet loses about 6 humans in the first minute, then
  about 3 a minute, and falls after about 7 minutes. The pacing constants
  are in `RAIDER` at the top of `game.js`.
* A small cyan cross marks the terrain directly beneath the ship, like a
  shadow, to make height readable. It is hidden behind nearer terrain. On
  the BBC it is a tiny sprite, cheaper than a line. <kbd>D</kbd> adds a
  dotted blue drop line from the ship to the cross, for comparison.
* The camera keeps the cross in view: as clearance grows it pulls back a
  little (0.35R plus 0.4 × clearance) and pitches down just enough to keep
  the point beneath the ship within 80% of the way down the screen. It is
  never less steep than the base oblique view, and it is smoothed over
  0.4 s.
* The camera's yaw is locked to the ship's heading, so the laser always runs
  straight up the screen and the ship shows its bank as roll (5 rotations ×
  3 pitches = 15 ship sprites). An earlier lagged camera let the heading
  swing ahead of the view, and because the camera looks almost along the
  beam, even small yaw differences threw it far sideways on screen (74°
  median in turns at 0.6 s lag, still 28° at 0.1 s), which no leaning
  sprite could match.
* Apparent size is a depth cue. A raider at the same depth as your ship is
  exactly as wide as it (11 MODE 2 pixels; the ship is 11 wide at every
  pitch), and raider width scales as 1/depth from there. Larger size steps
  (15 and 19 pixels wide) cover raiders nearer the camera than the ship.
* The view also pitches with your vertical speed: up to about 15° up at
  the full climb rate and about 11° down at the full descent rate, smoothed
  over 0.3 s. Climbing lets you look up at raiders and motherships; in
  level flight the view returns to normal (`CAM.pitchPerClimb`).
* Shoot a carrier and its human drifts down slowly, at up to 0.06R/s: about
  4 s from 0.2R up, about 11 s from 0.65R. Catch it (250), then fly low to
  set it down (500). A human dropped from more than 0.12R above the ground
  dies on landing unless caught (`HUMAN` in `game.js`).
* Tractor beam: a falling human inside a cone under the ship (0.15R deep,
  30° half-angle, 0.02R base radius) is locked on irrevocably. It is held in
  the ship's frame, so it moves, turns and climbs with you, and is reeled
  in at 0.2R/s, shown as a dotted cyan beam, then caught on contact. Only
  your ship's destruction releases it. The test is one subtraction, two dot products and a compare
  per falling human (`TRACTOR` in `game.js`).
* Terrain or a raider costs a life. Raider 150, mothership 1000.

Testing hooks:

* `?steps=N` simulates N ticks synchronously and reports the state.
* `?demo` synthesises input.
* `?selftest` prints the terrain radius at 500 fixed directions; the JS
  matches Python to 4×10⁻¹⁶.
