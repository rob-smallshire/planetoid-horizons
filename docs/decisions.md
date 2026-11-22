# Design decisions

A log of decisions taken, newest first, with the evidence behind them.

## 2026-11-22: oblique chase camera; no secondary pyramids; sky for HUD

* **Camera: oblique, above and behind** (behind 0.35R, above 0.20R, looking
  0.30R ahead and 0.12R below the ship's altitude; `CAMERAS["oblique"]` in
  `labs/geometry/src/phgeom/budget.py`). It reads best: layered ridges and a
  clear view of the terrain ahead, at 36–52 lines per frame (about 10 fps
  with NJ's routines). The low camera shows too little; the high one piles
  ridges into clutter at twice the cost. See `docs/images/camera-views.png`
  and `docs/runtime/line-budget.md`.
* **No secondary pyramids.** At 160 pixels across they add crowded detail on
  the skyline (64–101 lines against 36 in the same frame) for little visual
  gain, and their many short edges are the expensive kind, since per-line
  setup is about half the drawing cost. They are also the case in which
  small-feature refinement does not yet converge. The generator keeps
  support for them, and the pierce, graze and ridge scenes still test it,
  but the gallery and game use primaries only.
* **The upper screen is reserved.** About 40–50% of the oblique view is sky.
  It is kept for the scanner and HUD, and for seeing motherships above the
  atmosphere, rather than being reclaimed by pitching the camera down.

## 2026-11-21: low slopes; core facets hidden but opaque

* Primary aspect U(0.18, 0.38), with a 10% chance of a 2.6× steep peak
  (`DEFAULT_PLANETOID_PARAMS`). In the game view, core facets are drawn as
  opaque black plains, with no core-to-core edges; only pyramid edges,
  including where pyramids meet the core, are drawn. See
  `docs/geometry/construction.md` §6.0.
