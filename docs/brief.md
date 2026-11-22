# Planetoid Horizons — Project Brief

*The original project brief, kept verbatim for reference. Analysis of it, and
decisions taken in response, are in [geometry/construction.md](geometry/construction.md).
For gameplay, the browser prototype supersedes it: see [gameplay.md](gameplay.md).*

## Overview

**Planetoid Horizons** is a three-dimensional reinterpretation of *Planetoid*, Acornsoft's BBC Micro adaptation of the arcade game *Defender*.

The game takes place around a small, spherical planetoid whose surface consists entirely of intersecting pyramidal landforms. The player flies a spacecraft over this world, defending humans on its surface from alien raiders that descend from motherships above the atmosphere.

The central idea is to preserve the immediacy, visual character and rescue mechanics of Defender while replacing its endlessly wrapping two-dimensional landscape with a genuinely three-dimensional, closed planetary world.

The planetoid is deliberately small. Its curvature is readily apparent, its horizon is relatively close, and the player can circumnavigate it quickly. Later levels may feature larger planetoids.

The geometry of the world is fundamental to both its appearance and gameplay. The landscape is not intended to look naturalistic. It should resemble the angular, pyramidal mountains of the original Planetoid, transformed into a complete polyhedral world.

An eventual objective is to run the game's geometry and gameplay on the original Acorn ARM Evaluation System, with the BBC Micro's 6502 responsible for rasterising wireframes and sprites. However, **the immediate objective is to develop and validate the geometry, rendering and eventually gameplay on a modern computer**.

Do not prematurely constrain the implementation to the original hardware.

## 1. Visual identity

The visual aesthetic is inspired by early-1980s arcade games:

- Black space background.
- Brightly coloured wireframe terrain.
- Simple, recognisable spacecraft and alien sprites.
- Strong silhouettes and crisp geometric edges.
- Minimal visual clutter.
- An oblique, above-and-behind camera following the player's spacecraft.

The planetoid should have a distinctive irregular, jagged silhouette. Its surface should resemble a crystalline landscape of intersecting pyramids.

The final surface must be entirely polyhedral. There should be no curved spherical surface in the rendered geometry.

The underlying sphere is a geometric construction device, not a visible object.

Hidden-surface removal is essential. Wireframe rendering must show the visible structural edges of the landscape, not the internal edges of arbitrary triangulations.

## 2. Planetoid geometry

### 2.1 Reference sphere

Begin with a sphere of radius R, centred at the origin.

This sphere establishes the planet's centre, nominal radius, radial directions and the distribution of terrain features.

It is not part of the final rendered surface.

The finished planetoid must be a closed polyhedral solid with no holes.

The surface should be sufficiently covered by pyramidal features that large, visually uninteresting plains are avoided.

### 2.2 Primary pyramids

Distribute N primary pyramid centres approximately uniformly over the sphere.

The distribution should be more even than independent uniform random sampling, which tends to produce undesirable clusters and gaps. Possible approaches include spherical Poisson-disc sampling or Fibonacci distributions with perturbations.

Each primary pyramid has:

- A square base.
- Four triangular side faces.
- An apex directed radially away from the planetoid's centre.
- A random rotation about its radial axis.
- A base width and height drawn from configurable distributions.

The square base lies in a plane perpendicular to the radial direction through its centre.

Its four corners should lie on the reference sphere, making the base edges chords lying inside the sphere.

The apex lies farther from the origin than the base plane.

Pyramids should overlap significantly. The final surface is the exposed outer boundary of their combined solid geometry, not a collection of individually rendered pyramids.

The intersections are intentional and visually important.

Where pyramids overlap, their faces cut one another, creating new polygonal faces, intersection edges and ridges.

The primary pyramids should have a range of sizes, with occasional taller peaks.

An earlier visual experiment suggested that relatively numerous, narrow pyramids produced a more interesting landscape than a small number of very broad ones. A useful starting point might be approximately 80 primary pyramids, although this is a tunable parameter rather than a requirement.

### 2.3 Secondary pyramids

Optionally introduce a second generation of smaller pyramids.

These should be distributed over the first-order terrain surface rather than simply over the original reference sphere.

**Their axes must still point radially away from the centre of the planetoid**, not perpendicular to the local terrain face.

This is important.

A secondary pyramid may emerge obliquely through the triangular face of a much larger primary pyramid.

Its exposed geometry may consist of only part of its original faces, bounded by irregular intersection polygons.

Some secondary pyramids may be almost entirely buried. Others may intersect the ridges of primary pyramids or one another.

This is desirable: the aim is a geometrically coherent, crystalline landscape rather than a regular hierarchy of smaller pyramids sitting neatly on larger ones.

Secondary pyramids should generally be substantially smaller than primary pyramids.

Their distribution, dimensions and frequency should be configurable.

### 2.4 The underlying solid

A crucial requirement is that the completed planetoid has a closed, valid surface.

The original sphere is not rendered, so an appropriate solid polyhedral core must be constructed or otherwise incorporated into the final geometry.

The precise construction is left open.

A particularly useful property would be for the finished planetoid to be star-shaped with respect to its centre: every ray from the origin intersects the exterior surface at exactly one point.

This would make terrain elevation unambiguous and simplify collision detection.

However, this property should be established and validated by the construction, not merely assumed.

The geometric design may be adjusted to guarantee it.

## 3. Geometric correctness

**This is the most important part of the initial development effort.**

The planetoid geometry is generated offline, potentially using substantial computation on a modern computer.

Generation speed is not presently a priority.

We can afford sophisticated computational geometry algorithms, robust predicates, exact arithmetic where appropriate, and expensive validation passes.

The objective is a compact, correct, consistent geometric representation that can subsequently be used for rendering, collision detection, surface queries and gameplay.

The desired properties include:

- A closed, watertight polyhedral surface.
- No self-intersections.
- No duplicate or overlapping surface faces.
- Consistent outward-facing polygon orientation.
- Shared vertices and edges represented consistently.
- No cracks or T-junctions.
- Every edge in the closed manifold belonging to exactly two incident faces.
- Coplanar subdivisions eliminated wherever possible.
- Meaningful structural edges preserved.
- Robust handling of intersecting and nearly coincident planes.
- Deterministic, reproducible generation from a seed.

The authoritative representation should preserve polygonal faces and their adjacency.

Triangulation may be necessary for rendering or collision acceleration, but **triangles should not define the visible wireframe aesthetic**.

The structural edges of the terrain are those where genuinely distinct surface planes meet.

Artificial edges introduced by triangulation must not appear.

### 3.1 Intersections

The intersection between two pyramids is not generally another pyramid or a simple collection of triangles.

The exposed surface may contain polygons with arbitrary numbers of sides, including disconnected regions derived from an original pyramid face.

The implementation must handle these cases correctly.

A small pyramid piercing a large triangular face is a particularly important test case.

The exposed small pyramid should have correctly clipped faces, and its intersection boundary with the large face should form a clean, continuous polygonal edge network.

### 3.2 Computational approach

The choice of geometric algorithms and libraries is deliberately open.

Possible directions include robust polyhedral Boolean unions, boundary representations, arrangements of planar faces, or exploitation of the radial structure of the problem.

Do not assume that general-purpose mesh triangulation followed by edge cleanup is the best approach.

Previous exploratory implementations attempted to approximate the surface by sampling a radial height envelope, and later attempted polygon clipping followed by coplanar merging.

These produced attractive silhouettes but suffered from excessive fragmentation, unwanted wireframe edges, numerical inconsistencies and poor scaling.

**Do not treat those implementations as an architecture to preserve.**

In particular, avoid:

- Recovering structural geometry from a densely sampled triangular mesh.
- Treating a visually plausible rendering as proof of geometric correctness.
- Accumulating tolerance-based patches to compensate for an unsuitable geometric representation.
- Carrying internal clipping subdivisions into the final wireframe.
- Optimising generation speed before establishing correctness.

Feel free to rethink the construction from first principles.

## 4. Geometry outputs

The offline generator should ultimately produce several representations derived from one authoritative geometric model.

### Surface representation

A compact polygonal boundary representation containing:

- Unique vertices.
- Polygonal faces.
- Shared edges.
- Face normals.
- Edge-to-face adjacency.
- Consistent orientation.

### Rendering representation

A set of structural edges suitable for wireframe rendering, together with sufficient information for hidden-surface removal.

The renderer must be able to distinguish genuine landscape ridges from triangulation edges.

Silhouette edges should emerge naturally from the geometry and camera position.

### Collision representation

An efficient representation supporting:

- Surface elevation queries.
- Ship-to-terrain collision detection.
- Ray-to-terrain intersection.
- Laser occlusion.
- Placement of humans on the surface.
- Terrain clearance queries for alien spacecraft.

A spatial acceleration structure will probably be appropriate.

If the surface is star-shaped, a radial query structure may be especially useful.

### Export

Use an inspectable, documented intermediate format initially.

A compact binary format suitable for the original ARM hardware can be developed later.

The initial emphasis is correctness, validation and ease of inspection.

## 5. Player spacecraft movement

The player flies over the planetoid rather than through unrestricted six-degree-of-freedom space.

There are no privileged global directions, poles or meridians.

The ship's orientation is defined relative to the planet's centre and its local tangent plane.

The controls are deliberately simple.

**Up / Down**

Increase or decrease radial altitude relative to the planetoid's centre.

In the absence of vertical input, altitude remains constant.

Altitude is measured relative to the nominal planetary radius, although terrain clearance is determined by the actual polyhedral surface.

**Bank left / Bank right**

Progressively change the ship's heading within its local tangent plane.

In level flight, the ship follows a great circle around the planet at constant radial distance.

Banking changes the great-circle plane, rotating the heading around the radial axis through the ship and planet centre.

When banking stops, the ship continues along its newly selected great circle.

**Thrust**

Accelerates the ship forward along its tangent heading.

When released, forward speed decays towards zero, allowing the ship to hover.

The precise acceleration and damping characteristics should be tuned for responsive arcade gameplay.

**Reverse**

The mechanism remains undecided.

Instantaneous reversal, as in Defender, may be visually disorienting with a chase camera.

Possibilities include reversing thrust without changing orientation or performing a rapid controlled turn.

Do not commit to a particular reverse mechanic prematurely.

**Fire laser**

Fires a range-limited laser along a straight line in three-dimensional space.

The beam does not follow the curvature of the planet.

Terrain can obstruct it.

**Release bomb**

Releases a bomb that follows a ballistic trajectory under gravity directed towards the planetoid's centre.

Bombs may be used to attack targets above the ship's permitted flight ceiling.

The flight model should remain arcade-oriented rather than attempting realistic aerodynamics.

## 6. Camera

The preferred camera is oblique, above and behind the player's spacecraft.

It follows the ship's local orientation and the curvature of the planet.

The camera should provide a useful view of the terrain ahead, with sufficient context to recognise approaching enemies and humans on the surface.

It should preserve a sense of speed and curvature without introducing unnecessary disorientation.

A locally defined coordinate frame based on the ship's radial, forward and lateral vectors is likely to be useful.

The camera should not depend on a global north direction.

## 7. Scanner and limited visibility

A defining gameplay feature is the scanner.

Unlike Defender's scanner, which effectively represents the entire horizontally wrapping landscape, the Planetoid Horizons scanner shows only the hemisphere centred on the player's position.

It uses a **player-centred stereographic projection of the upper surface hemisphere**.

The player is fixed at the centre of the circular display, with the ship's forward direction upwards.

The outer circumference represents points 90 degrees away around the planetoid.

Contacts on the opposite hemisphere are not shown.

The scanner is therefore deliberately incomplete.

Enemies and humans disappear from scanner coverage as they pass beyond the hemispherical boundary. They may reappear as the player travels around the world.

This limited awareness is fundamental to the gameplay.

The scanner is a sensor rather than a literal representation of the camera's visual horizon. Its coverage need not vary with ship altitude.

Targets at different altitudes may share the same scanner position when they lie along the same radial direction.

There are no privileged planetary directions.

## 8. Gameplay

The core gameplay follows Defender.

Humans are distributed over the planetoid's surface.

Alien raiders descend towards the surface, attempt to abduct humans, and carry them upwards.

The player must intercept the raiders, rescue falling humans, and prevent the depletion of the human population.

The player can fly freely around the planet, choosing routes along arbitrary great circles.

The small world encourages rapid circumnavigation and makes its curvature immediately relevant.

### Motherships

Alien raiders originate from motherships positioned above the atmosphere.

These motherships are beyond the normal altitude ceiling of the player's spacecraft.

They may be persistent strategic threats, releasing waves of raiders.

Although the player cannot fly up to them, they may be vulnerable to lofted bombs.

This creates a distinction between tactical interception near the surface and attacks against the source of the threat.

### Terrain interaction

Unlike the original Planetoid, terrain is a genuine three-dimensional obstacle.

The player's ship can collide with mountains.

Aliens must account for terrain when descending, approaching humans and escaping.

Laser beams may be blocked by terrain.

Humans must be placed on actual surface geometry, preferably in suitable locations rather than on arbitrarily steep faces.

### Difficulty progression

Later levels may feature:

- Larger planetoids.
- More complex terrain.
- More humans to defend.
- More simultaneous raiders.
- More motherships.
- More demanding tactical situations.

Increasing the planet's size naturally increases travel distances and the challenge of defending widely separated locations.

## 9. Rendering and visualisation

The immediate implementation should provide an interactive modern-computer visualiser for inspecting generated planetoids.

It should support:

- Free camera movement around the planetoid.
- Perspective projection.
- Hidden-surface-removed wireframe rendering.
- Optional solid-face rendering.
- Display of face normals and polygon boundaries for debugging.
- Inspection of pyramid intersections.
- Statistics about vertices, edges, faces and polygon complexity.
- Geometric validation reports.

The ability to distinguish structural edges from triangulation edges is particularly important.

Ideally, the visualiser should allow the user to inspect individual source pyramids and the exposed portions of their faces.

It should be possible to reproduce any generated world using a fixed random seed.

Eventually, the same environment can evolve into a gameplay prototype.

## 10. Eventual retro-computing target

The eventual target is the original Acorn ARM Evaluation System used as a second processor for the BBC Micro.

The original ARM processor has no hardware multiplication instruction.

The intended division of labour is:

**ARM processor**

- Gameplay simulation.
- Ship and alien movement.
- Geometry transformations.
- Perspective projection.
- Visibility determination.
- Collision detection.
- Generation of screen-space drawing commands.

**BBC Micro 6502**

- Wireframe rasterisation using efficient 6502 line-drawing routines.
- Sprite rendering.
- HUD and scanner.
- Explosions and visual effects.
- Sound and input handling.

The terrain will be precomputed and stored on disc.

The eventual representation should therefore be compact, deterministic and amenable to fixed-point calculations.

However, these constraints should not dictate the initial geometry algorithms.

We want to solve the geometric problem rigorously first, then derive an efficient runtime representation.

## 11. Suggested development priorities

The immediate priority is the offline geometry generator and visualiser, not the complete game.

A sensible sequence would be:

1. Construct a valid, closed polyhedral core.
2. Generate a single square-based radial pyramid.
3. Validate the union of two intersecting pyramids.
4. Validate a small pyramid piercing a larger pyramid's face.
5. Construct a complete first-order planetoid.
6. Add second-order pyramids.
7. Establish rigorous mesh validation.
8. Extract clean structural edges.
9. Implement hidden-surface-removed wireframe rendering.
10. Scale up the number of pyramids and tune the visual appearance.
11. Add surface queries, collision detection and ray intersection.
12. Begin prototyping spacecraft movement, camera and scanner.

At every stage, prefer correct geometry and understandable representations over performance.

Automated tests should cover simple analytical cases, degeneracies, manifold consistency, deterministic generation and surface-query correctness.

## 12. Guiding principles

**Geometry first.** The distinctive polyhedral landscape is central to the game's identity.

**Correctness before optimisation.** Offline generation can be computationally expensive.

**Polygons before triangles.** Preserve meaningful planar faces and structural edges.

**No artificial directions.** The spherical world should have no privileged poles, meridians or orientations.

**Preserve the arcade feel.** The goal is a three-dimensional Defender-like game, not a flight simulator.

**Visibility creates gameplay.** The small planet, curved horizon and hemispherical scanner should make incomplete situational awareness an essential part of the experience.

**Separate generation from runtime.** Sophisticated offline algorithms should produce a compact, validated model suitable for eventual execution on modest hardware.
