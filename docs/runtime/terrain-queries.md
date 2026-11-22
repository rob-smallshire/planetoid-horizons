# Terrain queries: altimeter, collision and clearance

Status: prototype, 22 November 2026 (`labs/geometry/src/phgeom/radial_index.py`).

## Exact radius from the construction, not a raster

The planetoid is star-shaped, and it is the union of a convex core and
convex pyramid cones (`docs/geometry/construction.md` §2). So the terrain
radius along a unit direction d is given exactly by

    r(d) = 1 / g(d)
    g(d) = min( g_core(d), min over pyramids p whose footprint contains d of g_p(d) )
    g_s(d) = max over planes of solid s of  m · d,   with m = n / h precomputed

where n is the outward unit normal and h the plane offset. g is the
*gauge*, 1/r, of each convex piece. A query is therefore dot products,
maxima and minima, and one divide at the end. A pyramid's footprint test is
four more dot products with its wall normals cₖ × cₖ₊₁.

A gnomonic cube map (N × N cells per face) lists, for each cell, the core
facets and pyramids whose radial footprints may overlap it, using a
conservative spherical-cap test. A query finds the cube face from the
largest coordinate of d, computes (u, v) as the other two coordinates
divided by it (one divide, no trigonometry), and tests only that cell's
candidates.

Measured on planetoid-1, over 20,000 random directions:

| cells per face | max error vs. analytic | dot products / query | index | plane vectors |
|---|---|---|---|---|
| 16 | 4×10⁻¹⁶ | 23 | 43 KB | 15 KB |
| 32 | 4×10⁻¹⁶ | 19 | 138 KB | 15 KB |
| 64 | 4×10⁻¹⁶ | 18 | 488 KB | 15 KB |

The recommendation is **32 cells per face: about 150 KB, and about 57
multiplies plus 2 divides per query**. The ARM in the Evaluation System
has no multiply instruction. With a quarter-squares table (a·b = ((a+b)² −
(a−b)²)/4; trivial in 4 MB) a 16×16 multiply costs about 10 cycles, so a
query is roughly 1–2k cycles. Dozens per frame are affordable: the ship, a
look-ahead, and each raider's terrain clearance.

### Why not a HEALPix or QSC raster?

A sampled elevation map is approximate exactly where it matters: at ridges
and peaks, which is where the ship hits things. Holding the planetoid's
ridges to about 0.003R would need cells of about 0.2°, roughly 3 MB at
2 bytes per sample, and it would still need interpolation. The exact index
is about 20 times smaller and exact. A raster remains an option as a cheap
coarse layer, for example for AI path planning, but it is not needed for
the altimeter or for collisions.

## Uses

* **Altimeter:** r(d) at the ship's radial direction (one query).
* **Collision:** the ship at radius a in direction d is inside the terrain
  if a < r(d) (plus a clearance for its size). Because rays from the
  centre cross the surface exactly once, this test is complete.
* **Look-ahead:** the maximum of r over a few points along the current
  heading. The HUD uses 5 points over the next second.
* **Humans:** placement at r(d). Raider clearance: a − r(d).
* **Laser occlusion and ray tests:** not radial, so they need a different
  structure, such as walking the same cube cells along the ray's projection.
  This is not done yet.

## Altimeter HUD

A vertical scale to the right of the scanner, from 0.95R to 1.45R, with
the datum R marked by a long tick and minor ticks every 0.1R:

* **red bar:** the terrain height under the ship;
* **white chevron:** the ship's altitude, constant in level flight;
* **red tick on the left:** the highest terrain over the next second along
  the heading;
* **warning:** the chevron flashes red when clearance is under 0.02R (a
  flashing logical colour on the BBC, at no cost).

The figure-of-eight route at a constant 1.12R passes *through* terrain in
2.7% of frames, up to 0.2R deep, through the tall peaks (terrain under the
route reaches 1.32R). The game will need either an altitude at which flight
is safe or a pilot who climbs. The altimeter makes either visible.

## Altitude control and terrain-following autopilot

`labs/geometry/src/phgeom/flight.py` gives the ship an altitude state with
an eased vertical speed (lag 0.3 s), limited to a climb of 0.25R/s and a
descent of 0.12R/s. The autopilot holds the cruise altitude (1.12R) but
climbs to clear, by 0.04R, the highest terrain on the ship's *predicted*
path over the next 1.5 s. The prediction uses 10 terrain queries per frame,
following the current turn rate.

* Looking straight ahead along the heading is not enough. In a tight turn
  it looks outside the curve and misses the peak the ship is turning into:
  the first version clipped a peak by 0.003R mid-loop. Following the
  predicted arc fixed it, with no extra cost.
* On the figure-of-eight route, minimum clearance is **0.035R** (none
  inside terrain, against 2.7% of frames inside at constant altitude). The
  altitude ranges from 1.11R to 1.38R.
* The ship sprite shows three pitches, chosen from the vertical speed: nose
  up (taller, magenta belly showing) above 25% of the climb limit, nose
  down (flatter, canopy showing) below 25% of the descent limit, and level
  otherwise. Each pitch combines with the five bank leans, giving 15
  pre-rendered variants.
* The chase camera follows a lagged altitude (0.5 s), so a climb shows as
  the ship rising on screen before the camera catches up.
