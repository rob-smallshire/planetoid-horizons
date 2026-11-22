# Line budget on the BBC Micro

Status: measured 22 November 2026 with `phgeom budget` (labs/geometry). The
question was whether the terrain is too complex for a 2 MHz 6502 to draw in
wireframe, with the ARM doing everything else.

## Answer

**It fits, at about 8–12 fps for the chosen look (planetoid-1).** This is
the frame-rate range of the BBC's 3D classics. The terrain is not the
problem it might have looked: planetoid-1 has 1,435 drawable edges, but a
chase camera over a small, curved, self-occluding world sees only 30–110 of
them, and only 20–90 visible line runs, depending on the camera. The camera
matters more than the terrain detail. Secondaries and higher views cost real
frame rate.

![What the 6502 draws in one frame: planetoid-1, oblique camera. Bright: visible runs; faint: hidden pieces removed by HSR](../images/budget-planetoid-1-oblique.png)

## Method

For a ship flying three seeded great circles (180 frames per run), with a
chase camera at a fixed altitude, each frame:

1. Take the structural edges the game view draws: every edge except
   core-to-core, because core facets are drawn as opaque black plains.
2. Clip them to the near plane and the screen.
3. Sample each edge at sub-pixel spacing and cast a ray from the eye to
   every sample against the front-facing surface triangles. A sample is
   visible if nothing is hit before it. This is exactly what hidden-line
   removal must produce.
4. Count the visible *runs*, which are maximal visible pieces of an edge and
   each cost one line-draw call, together with each run's dx and dy in
   pixels.

Cameras, in units of R (the ship flies at 1.12R, or 1.35R for *high*):

| camera | behind | above | looks at |
|---|---|---|---|
| low | 0.22 | 0.08 | 0.30 ahead, 0.04 below |
| oblique | 0.35 | 0.20 | 0.30 ahead, 0.12 below |
| high | 0.45 | 0.30 | 0.25 ahead, 0.30 below |

Horizontal field of view is 60°, with a 5:4 screen.

### 6502 cost model

The counts come from Nick Jameson's unrolled line routines (1994, recovered
and ported by Simon M: https://github.com/simondotm/bbc-micro-3d, cloned at
`~/Code/bbc-micro-3d`). They are read off `source/linedraw4.asm` and
`source/linedraw5f.asm`:

| | shallow (dx ≥ dy) | steep (dy > dx) |
|---|---|---|
| MODE 4, 320×256, 1 bpp | 9·dx + 37·dy | 28·dy + 13·dx |
| MODE 5, 160×256, 2 bpp | 13·dx + 39·dy | 30·dy + 15·dx |

The trick in the shallow case is that a horizontal step within a byte is
only `SBC #dy : BCS` (5 cycles), with the run's pixel mask accumulating in
X. The run is written to screen memory once per y step, or per byte
boundary. Setup is about 200 cycles, patching 16 operands of the
self-modifying code. I added about 100 cycles to receive the four
coordinates from the ARM over the Tube; that figure is an estimate, not a
measurement. The model ignores branch page-crossing penalties.

Erasing the back buffer costs 5 cycles per byte for an unrolled
`STA abs,X`, as in NJ's `wipe`:

* full 10 KB screen: 51k cycles;
* full-width playfield of 192 rows: 38k cycles;
* erase by redraw (redraw last frame's lines in black or with XOR): twice
  the line cost.

NJ double-buffers by switching the CRTC screen start (R12) between two 10 KB
screens, and clears only a 192×184 window.

Frame rate assumes 60% of the 6502 is available for terrain lines, with the
rest going to sprites, scanner, sound and input, and is quantised to whole
vsyncs: 50, 25, 16.7, 12.5, 10, 8.3 … fps.

## Results

95th-percentile frames, so that sustained frame rate is not set by the
average frame:

| model | camera | visible edges (mean / p95) | line runs (mean / p95) | line kcycles p95, MODE 5 | fps p95, playfield clear | fps p95, erase by redraw |
|---|---|---|---|---|---|---|
| planetoid-1 | low | 29 / 45 | 22 / 35 | 39 | 12.5 | 12.5 |
| planetoid-1 | oblique | 53 / 77 | 43 / 65 | 64 | 10.0 | 8.3 |
| planetoid-1 | high | 107 / 147 | 91 / 129 | 110 | 7.1 | 5.0 |
| planetoid-1-steep | oblique | 38 / 53 | 30 / 43 | 59 | 10.0 | 10.0 |
| planetoid-1-s80 | oblique | 88 / 118 | 70 / 97 | 85 | 8.3 | 6.2 |
| planetoid-3-s160 | oblique | 119 / 162 | 94 / 128 | 108 | 7.1 | 5.6 |
| planetoid-3-s160 | high | 264 / 328 | 215 / 269 | 189 | 5.0 | 3.1 |

The full table, including MODE 4 and every camera, can be regenerated with:

```sh
cd labs/geometry
uv run phgeom budget ../out/planetoid-1.brep.json ../out/planetoid-1-steep.brep.json \
  ../out/planetoid-1-s80.brep.json ../out/planetoid-3-s160.brep.json
```

### Observations

* **Per-line setup is about half the cost.** At about 300 cycles per run and
  about 20–35 pixels per run, setup and pixels cost about the same. Fewer,
  longer lines are cheaper than many short ones, which favours the
  low-slope look (big faces, long edges) and penalises secondaries (many
  short edges).
* **MODE 5 and MODE 4 cost about the same**, and MODE 5 gives 3 colours
  plus black. MODE 1 or 2 (20 KB screens, 4 or 8 colours) would double the
  clear cost (about 77–102k cycles), which only erase-by-redraw or a
  windowed clear could afford.
* **The camera is the biggest lever.** Going from low to high roughly
  triples the line count, because the curvature of a small planet limits
  what is visible only for low cameras.
* **About 40–50% of the screen is sky**, which is free.
* **Erase-by-redraw beats clearing only when frames are light.** Clearing
  the playfield (38k) is better once line cost exceeds about 38k cycles,
  which is most frames.

## What this does not measure (next risks)

1. **The ARM side.** Hidden-line removal at this quality (exact per-edge
   visible runs) is not free on an 8 MHz ARM2 without hardware multiply. The
   reference here is exact ray casting; the game needs a cheap
   approximation, such as back-face culling plus a coarse radial horizon or
   occlusion buffer. The star-shaped construction helps: a radial elevation
   map gives a fast horizon test. This is now the larger unknown.
2. **Sprites, scanner and HUD.** These share the remaining 40% of the 6502.
3. **Tube bandwidth.** 4 bytes per line × about 65 lines × 10 fps is only
   about 2.6 KB/s, which is negligible.
4. **Distance culling.** There is none yet. A view distance or level of
   detail would cut the high camera's cost substantially.

## MODE 2, measured (22 November 2026)

`game/host/line2.asm` adapts NJ's `linedraw4` to MODE 2:
* 2 pixels a byte;
* 640-byte character rows;
* OR plotting, with the colour patched into the plot masks.

`game/tests/test_line2.py` runs it in py65 (65C02 timings). It checks every
pixel of edge cases and 300 random lines:
* one pixel per major-axis step, endpoints included;
* each within half a pixel of the ideal line;
* 8-connected;
* the right colour, and nothing set elsewhere.

Fitted over 400 random lines, in host cycles (JSR and RTS included):

| | setup | per major step | per minor step |
|---|---|---|---|
| shallow (dx ≥ dy) | 233 | 23.3 per dx | 25.0 per dy |
| steep | 249 | 28.6 per dy | 15.7 per dx |

On the same lines the total is 0.93 times the derived model the game
budget used for MODE 2 (shallow 20.5·dx + 39·dy, steep 30·dy + 15·dx,
setup 300). So the budget's MODE 2 drawing figures hold. A y step is
cheaper than the model assumed and a pixel slightly dearer, because a run
is written once per byte and a MODE 2 byte holds only 2 pixels.
