# Whole-game frame budget

Status: measured 22 November 2026 with `phgeom game-budget` (labs/geometry,
`src/phgeom/objects.py`). planetoid-1, oblique camera, 120 frames per
scenario.

## Answer

Terrain plus everything else fits:

* **MODE 5** (4 colours): **12.5 fps** if the ship, raiders, motherships and
  humans are sprites, and 10 fps if they are wireframe.
* **MODE 2** (8 colours): **8.3 fps**, limited by clearing a 20 KB screen,
  not by drawing.
* **Measured on the emulated target (22 November 2026), terrain only:**
  13.0 fps in MODE 2. That is one recorded orbit, drawn by the adapted NJ
  routine, with a row-limited clear and shadow-RAM double buffering. See
  `toolchain.md`, "Terrain frames on the target".

Drawing objects as sprites is also what the original Planetoid did, with
its wireframe landscape and sprite ship and enemies. Sprites are cheaper
because small wireframe objects are dominated by per-line setup: a raider
about 7 pixels across costs about 8 line calls (about 2,400 cycles) as
wireframe, against about 250 as a masked sprite.

![Attack scenario in MODE 5 colours, objects as wireframe: red terrain, white ship and mothership, yellow raiders and humans](../images/attack-mode5-wireframe-objects.png)

## Scene

* **Ship:** a flattened arrowhead 0.022R long, always ahead of the camera.
* **Raiders:** octahedra, 0.012R across, flying at 1.10–1.30R.
* **Motherships:** an inverted Thargoid-style octagonal frustum, 0.07R
  across, above the atmosphere at 1.6–1.7R, so they appear in the reserved
  sky area.
* **Humans:** an inverted L 0.01R tall, standing on the surface.

There are two scenarios:

* **patrol:** 16 raiders, 4 motherships and 20 humans scattered over the
  whole planet;
* **attack:** in addition, a cluster of 6 raiders, a mothership and 4 humans
  just ahead of the ship throughout the orbit (a stress case).

Convex objects are back-face culled. Terrain hides objects, exactly. Objects
do not hide terrain or each other, which is the usual wireframe overlap.

## Costs

* **Lines:** the structural model from NJ's routines (`line-budget.md`).
  MODE 4 and MODE 5 are measured from NJ's code. MODE 1 (4 pixels per byte)
  and MODE 2 (2 pixels per byte) are *derived* from the same inner-loop
  structure, with more frequent byte crossings.
* **Sprites:** a pre-shifted, masked sprite the size of the object's
  projected bounding box, at about 20 cycles per byte plus 15 per row and
  150 setup. This is an estimate, not a measurement.
* **Erase:** double-buffered, with a 192-row playfield clear at 5 cycles per
  byte: 38k cycles in 10 KB modes, 77k in 20 KB modes.
* **Share:** 75% of the 6502 is available for drawing (the ARM runs the
  game), quantised to whole vsyncs.

## Results

| scenario | lines/frame p95: terrain | ship | raiders | motherships | humans | total |
|---|---|---|---|---|---|---|
| patrol | 66 | 10 | 26 | 21 | 4 | 112 |
| attack | 66 | 10 | 49 | 10 | 8 | 138 |

| scenario | mode | colours | kcycles p95: objects as wireframe (terrain + objects) | fps p95 | kcycles p95: raiders and humans as sprites | fps p95 | kcycles p95: all objects as sprites | fps p95 | cost model |
|---|---|---|---|---|---|---|---|---|---|
| patrol | MODE 5 | 4 colours, 160x256 | 86 (65 + 21) | 10.0 | 77 | 12.5 | 69 | 12.5 | NJ routine |
| patrol | MODE 4 | 2 colours, 320x256 | 92 (71 + 21) | 10.0 | 84 | 10.0 | 75 | 12.5 | NJ routine |
| patrol | MODE 1 | 4 colours, 320x256 | 101 (80 + 22) | 8.3 | 93 | 8.3 | 85 | 8.3 | derived |
| patrol | MODE 2 | 8 colours (+8 flashing), 160x256 | 90 (69 + 22) | 8.3 | 82 | 8.3 | 75 | 8.3 | derived |
| attack | MODE 5 | 4 colours, 160x256 | 98 (65 + 33) | 10.0 | 80 | 12.5 | 75 | 12.5 | NJ routine |
| attack | MODE 4 | 2 colours, 320x256 | 104 (71 + 33) | 10.0 | 87 | 10.0 | 81 | 12.5 | NJ routine |
| attack | MODE 1 | 4 colours, 320x256 | 114 (80 + 34) | 7.1 | 97 | 8.3 | 93 | 8.3 | derived |
| attack | MODE 2 | 8 colours (+8 flashing), 160x256 | 102 (69 + 33) | 8.3 | 86 | 8.3 | 82 | 8.3 | derived |

Frame rates: double-buffered (shadow RAM for 20 KB modes) with a 192-row playfield clear; 75% of the 6502 for drawing; quantised to whole vsyncs.

## Notes

* **Shadow RAM is required for MODE 1 and MODE 2** (decided: a B+, a Master,
  or a Model B with a shadow RAM board such as the Integra-B). The 2 × 20 KB
  double buffer does not fit a plain Model B.
* **In 20 KB modes the clear dominates.** At 77k cycles it is about as much
  as all the drawing. Clearing only the rows the terrain occupies (it fills
  about the lower 55% of the playfield; the sky holds only sprites, which
  can be erased individually) would cut it to about 45k, and might lift
  MODE 2 to 10 fps.
* **Sprites in 3D need sizes.** Objects change apparent size with distance.
  A handful of pre-scaled sprite sizes per object (and a few headings for
  the ship) keeps the classic sprite look. The memory for them sits in the
  host, alongside the double buffer.
* **Sprite rotation.** Sprites should stand normal to the planetoid's
  gravity, that is, along the local radial direction. Measured over 360
  frames of the oblique camera, for every visible raider, mothership and
  human: the local radial direction tilts from screen vertical by 8–10°
  typically (median), about 30° at p95 and at most 39°. It depends mainly
  on where the object is across the screen, since radial lines lean inwards
  towards the planet centre on either side. Pre-rotated versions spread
  evenly over ±34°:

  | versions | worst-case error p95 | max |
  |---|---|---|
  | 1 | 30° | 39° |
  | 3 | 16° | 17° |
  | 5 | 8° | 9° |
  | 7 | 5° | 6° |

  **5 versions** keep the error under 9°. That is under one pixel of lean
  across a sprite 7 pixels tall, and about 2 pixels on a 15-pixel
  mothership. **3** may do for the smallest sprites (raiders, humans). The
  ARM picks the version from the angle of the projected radial vector, which
  it has anyway from projecting the object.
* **Sprite occlusion.** Sprites are sorted into the same front-to-back
  order as the terrain solids. When a sprite's turn comes, the skyline holds
  exactly the terrain nearer than it, and the owner-plane check of
  `hidden-lines.md` guards against ordering errors. Sprites do not occlude
  terrain: they are drawn last, masked, on top of the lines.

  Measured over 360 oblique frames, using exact ray casts to each object's
  vertices, edge midpoints and centre, for objects inside the view frustum:

  | object | fully visible | partly hidden | fully hidden by terrain |
  |---|---|---|---|
  | raider | 55.9% | 1.7% | 42.4% |
  | mothership | 58.5% | 3.8% | 37.7% (mostly behind the limb) |
  | human | 25.8% | 6.0% | 68.1% |

  Occlusion is essential: without it, 40–70% of in-view objects would show
  through the terrain. Partial occlusion is rare, so start with a
  whole-sprite test (base and top points against the skyline, with the
  owner check), which is right for 94–98% of objects. If popping shows in
  motion, add per-column clipping: the ARM sends the number of visible rows
  per byte-column with the sprite command, and the 6502 stops each column
  early, which makes the draw cheaper rather than dearer.
* **Not yet costed:** lasers (one line each), explosions (points), the
  scanner (points in a static frame) and the HUD (mostly static).
