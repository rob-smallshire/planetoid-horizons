# Hidden lines by selection only (for the ARM)

Status: first measurements, 22 November 2026, made with `phgeom hlr`
(labs/geometry/src/phgeom/hlr.py).

The game has no depth buffer. The ARM must decide which pieces of which
edges to send to the 6502. The plains between pyramids (core facets) are
never drawn, but they must still hide what is behind them; otherwise the
player would see through the gaps into the hollow planetoid. This note
measures selection-only algorithms against the exact answer, which is
ray-cast visibility as in `line-budget.md`.

## The two parts of the problem

1. **The far side of the planet, "through the gaps".** This is solved by
   back-face culling alone. The surface is closed and every core facet is
   part of it, so everything on the far side faces away from the camera:
   no edge whose faces both face away is ever drawn. It costs one plane test
   per face per frame (`n·eye > h`, with the planes precomputed; three
   multiplies, or table-driven on the ARM2).
2. **Near-side occlusion.** Mountains hide mountains, and the planet's
   bulge hides the lower parts of pyramids beyond the horizon. Here the
   plains matter as *occluders*: core facets must raise the skyline even
   though their edges are not drawn.

## Candidates

* **backface**: back-face culling only.
* **horizon-face**: back-face culling plus a floating horizon (a per-column
  skyline). Faces are processed front to back; each face's edges are drawn
  where they lie above the skyline, and then the skyline is raised to the
  face's top outline. Core facets raise the skyline but are never drawn.
* **horizon-solid**: the same, with faces grouped by convex source solid
  (each pyramid, and each core facet). Front faces of a convex solid never
  occlude each other, so a whole group is tested before the skyline is
  raised with it.
* **horizon-best**: horizon-solid, with pyramids ordered by apex distance,
  core facets by their *far* edge (a plain only occludes what is beyond
  it), and half a pixel of tolerance.

## Results

planetoid-1, oblique camera, 180 frames, 320×256. Percentages are of the
exactly visible pixels:

| algorithm | wrongly drawn | wrongly hidden | worst frame: wrongly drawn px | worst frame: wrongly hidden px | skyline samples/frame |
|---|---|---|---|---|---|
| backface | 58.7% | 0.0% | 1684 | 0 | 0 |
| horizon-face | 1.2% | 8.6% | 135 | 530 | 15274 |
| horizon-solid | 1.2% | 6.5% | 143 | 406 | 14273 |
| horizon-best | 2.9% | 2.6% | 177 | 289 | 14273 |

Ordering keys tried: nearest vertex, centroid, apex, lowest point on
screen, and core facets by their far edge. Tolerances tried: −0.5, 0, +0.5,
+1.0 and +1.5 px. Apex ordering with core facets by their far edge, at
+0.5 px, balances the two error kinds best. A larger tolerance trades
wrongly hidden pixels for wrongly drawn ones.

Videos: `uv run phgeom hlr ../out/planetoid-1.brep.json --video ../out`
writes `*-hlr-player.mp4`, which shows what the algorithm draws, and
`*-hlr-diagnostic.mp4`, which shows correct pixels in orange, wrongly drawn
in red and wrongly hidden in cyan.

## Where the errors come from

* **Vertices shared with a skyline.** An edge leaving a vertex that sits
  exactly on an earlier group's outline loses a few pixels. Tolerance fixes
  most of these.
* **Ordering between interpenetrating pyramids.** When two pyramids
  intersect, no single per-solid key orders them correctly from every
  viewpoint, so occasionally a whole edge is hidden, or drawn, wrongly.
  This is the painter's-algorithm limit, and it is the main residual.

## Cost on the ARM

About 14k skyline operations per frame (tests plus updates, at 2× sampling
along each edge at 320 wide; half that at 160 wide, or with exact
per-column stepping). At roughly 10 ARM2 cycles each, that is about 140k
cycles, or about 18 ms at 8 MHz, against a 100 ms frame at 10 fps. Add the
transform of visible vertices, back-face tests and a sort of about 20–40
groups. The method uses only additions and comparisons in its inner loop.

## Conservative ordering: no missing segments

Judged in motion, wrongly drawn pixels are unobtrusive, but missing
segments look glitchy. Nearly all missing segments come from ordering: a
surface that is actually behind an edge has already raised the skyline.
The conservative variant removes that possibility. An occluder raises the
skyline for an edge only once it is *entirely nearer* than the edge, that
is, when the occluder's farthest point is nearer than the edge's nearest
point, so it cannot be behind it. Occluders whose distance ranges overlap
the edge's simply do not occlude it, and the edge is drawn.

On the ARM this is a merge of two sorted lists: edges by nearest distance,
occluders by farthest distance, with one pointer. The skyline work is
unchanged.

* **conservative-face**: occluders are the B-rep faces.
* **conservative-tri**: occluders are the render triangles. They are
  smaller, so their distance ranges are tighter and more of them qualify.

| model | algorithm | wrongly drawn | wrongly hidden | skyline samples/frame |
|---|---|---|---|---|
| planetoid-1 | horizon-best | 3.2% | 3.0% | 14501 |
| planetoid-1 | conservative-face | 11.1% | 0.0% | 15144 |
| planetoid-1 | conservative-tri | 9.2% | 0.0% | 14919 |
| planetoid-2 | horizon-best | 3.7% | 2.7% | 14832 |
| planetoid-2 | conservative-tri | 9.8% | 0.0% | 14768 |
| planetoid-1-steep | horizon-best | 1.4% | 1.4% | 15589 |
| planetoid-1-steep | conservative-tri | 8.8% | 0.0% | 16977 |

(2 orbits, 60 frames, oblique camera.) Missing segments are eliminated at
no extra cost; the price is about three times as many wrongly drawn pixels.
Ways to claw that back, all offline and so free at runtime:

* Subdivide the large occluders (core facets and big pyramid faces) into
  smaller pieces whose distance ranges separate better; only their outlines
  feed the skyline.
* Use a per-occluder bound tighter than distance from the eye, such as a
  plane test (an edge entirely behind an occluder's plane, as seen from the
  eye, may be occluded by it).

**Verdict (in motion): rejected.** The extra wrongly drawn lines are much
more noticeable than the missing segments they replace.

## Skyline owner check: fewer missing segments, nearly no extra red

**horizon-owner** keeps horizon-best's ordering, and records for each
skyline column which face set it. A piece of edge that falls below the
skyline is hidden only if it also lies *behind that face's plane* as seen
from the eye. A face cannot hide a point on the eye's side of its plane, so
if the point is there the skyline was set by something behind it: an
ordering error, and the piece is drawn.

| model | algorithm | wrongly drawn | wrongly hidden |
|---|---|---|---|
| planetoid-1 | horizon-best | 3.2% | 3.0% |
| planetoid-1 | horizon-owner | 3.9% | 1.1% |
| planetoid-2 | horizon-best | 3.7% | 2.7% |
| planetoid-2 | horizon-owner | 4.4% | 1.0% |
| planetoid-1-steep | horizon-best | 1.4% | 1.4% |
| planetoid-1-steep | horizon-owner | 2.4% | 0.2% |

Missing segments fall by 60–85%, and wrongly drawn pixels rise by under one
percentage point. On the ARM this costs one byte per column (the owner face
number), set during skyline updates. It adds one plane test only for edge
pieces that would otherwise be hidden; the test is linear along an edge, so
it can be evaluated at the endpoints and the zero crossing found by
interpolation.

A **two-level skyline** was also tried and rejected. It stored the owner's
lower outline per column and fell back to the previous skyline below it,
which lets far too much through (27% wrongly drawn on planetoid-1-steep).

## Options if the residual errors are visible in motion

1. Split interpenetrating pyramids into pieces that can be ordered (offline,
   with the B-rep's exact geometry), so that the ordering becomes reliable.
2. A coarse occlusion buffer on the ARM, such as 80×64 depth cells from the
   front faces, used only to resolve ties between groups.
3. Precompute view-independent ordering constraints between adjacent
   pyramids where one is provably in front for all viewpoints above the
   terrain.
