# Gameplay: the target

The browser prototype (`labs/prototype/`, `game.js`) is the specification for
the game on the target machine. Where it and the [original brief](brief.md)
differ, the prototype wins. This document records what the prototype does,
with its numbers, so the ARM and 6502 implementation can follow it without
reading JavaScript. The prototype's commit history records why each choice
was made; the reasons are summarised here.

Run it from `labs/`: `python3 -m http.server 8000`, then open
`http://localhost:8000/prototype/`. It needs the data file from
`uv run phgeom proto-data ../out/planetoid-1.brep.json` (in `labs/geometry`).

Units: lengths in R (the planetoid's nominal radius), angles in radians,
times in seconds. The prototype ticks at 25 Hz; the target will run at
12.5 fps, so per-tick rates must be expressed per second (as here) and
integrated with the target's step.

## Screen

* MODE 2: 160×256, 8 colours, pixels about 2.13 times as wide as tall.
* Rows 0–31: the scanner and HUD, above a blue line on row 31 (the
  prototype: rows 0–63; decisions.md, "a HUD half as tall").
* Rows 32–255: the playfield. Terrain, sprites and effects are clipped to it.
* Colours: terrain red; raiders green (yellow detail); humans green, yellow
  and magenta; the ship white and magenta; motherships magenta, blue and
  cyan, with lights that blink; score yellow.

## Camera

An oblique chase camera, above and behind the ship
([decision of 2026-11-22](decisions.md)).

* Horizontal field of view 60°; near plane 0.01 R.
* Base placement, from a reference point at the ship's lagged altitude
  (`camAlt`, lag 0.5 s): back 0.35 R along the heading, up 0.20 R; looking
  at a point 0.30 R ahead and 0.12 R below.
* **Yaw is locked to the heading** (no lag). With a lagged camera the
  heading swings ahead of the view, and because the camera looks almost
  along the laser, the beam was thrown far sideways on screen (74° median at
  0.6 s lag). Locked, the laser always runs straight up the screen and the
  ship shows bank as roll.
* **Keeping the ground cross in view.** With smoothed clearance h (ship
  altitude above the terrain below it, lag 0.4 s), the camera pulls back by
  a further 0.4 h and pitches down just enough that the point beneath the
  ship stays within 80% of the screen height. The pitch is never shallower
  than the base view's.
* **Pitch follows climb.** The view pitches up with the smoothed rate of
  climb (lag 0.3 s): 15° at full climb (0.25 R/s), about 11° down at full
  descent. Climbing brings raiders and motherships above into view. It is
  the altitude's actual rate, not the command (which, at the ceiling or on
  the ground, goes on holding the nose up or down).
* **The low camera** (`?cam=classic` turns it off; decisions.md, "a camera
  that levels with the ship"). From 1.2 R to the ceiling the camera blends,
  by k (0 to 1, smoothstep in the camera's altitude), from the view above to
  one 0.06 R above the ship and 0.35 R behind it (from 0.20 R and
  0.35 + 0.4 h), its pitch linearly to the one that frames the ship at row
  150 from there. The camera stays above the ship's level (a level beam runs
  up the screen) and below the motherships (at most about 1.745 R). The
  horizon sinks out of view above about 1.5 R: up there the view is sky.
* The camera's up vector is the radial direction at the ship.

## Flight

The ship flies over the planetoid on a sphere of radius `alt`, along great
circles. There are no global directions.

* State: radial unit vector u, tangent heading h, altitude, forward speed
  (angular, rad/s), bank in [-1, 1], climb rate.
* **Bank** (Z left, X right): bank eases towards ±1 (lag 0.4 s). The heading
  turns about u at bank × 40°/s.
* **Thrust** (Space forward, C reverse): speed changes at 0.5 rad/s² up to
  ±0.35 rad/s. Both or neither held: speed decays as e^(-1.2 t), to a hover.
  Reverse is the same behaviour backwards: the ship keeps facing forwards,
  with the camera behind it, so raiders that slip between the camera and the
  ship can be brought back into the line of fire.
* **Climb** (K up, M down): the climb rate eases (lag 0.25 s) towards
  +0.25 R/s or -0.18 R/s, else 0. Altitude is clamped to [1.0, 1.65] R
  (1.65 is the ceiling; `?cam=classic`: 1.45).
* Each tick: turn h about u, then advance along the great circle by
  speed × dt, re-orthonormalising u and h.
* **Terrain assist** (A toggles): looks along the predicted path (direction of
  travel, the turn included) for max(0.05, |speed| × 1.5) R in 10 steps,
  and climbs to stay 0.04 R above the highest terrain found (gain 3, within
  the climb limits).
* **Soft landing**: touching the terrain at under 0.05 rad/s over it, the
  ship is set down on it (and shown level) rather than destroyed, at any rate
  of descent; K lifts off.
* **Collision**: below the terrain at u (the exact radial height), faster,
  the ship is destroyed, unless invulnerable. (The game: flown into a mothership's hull too,
  within about 0.03 R of its octahedron, it bursts as it does in the terrain: issue #3.)
* **Death**: an explosion; 2 s later the ship reappears at
  max(1.25, terrain + 0.1) R, stopped, invulnerable for 2 s (it blinks).
  Three lives. (The game has Planetoid's death instead, with the world
  running on: the screen white for a frame, the ship flashing red and white
  for 1 s, 32 chunky blocks of shrapnel bursting mostly up and down for
  1.2 s, white then red, then 2 s more: [planetoid-death-and-laser.md](planetoid-death-and-laser.md).
  Flown into the terrain, it bursts at once: no white frame, no flashing. On its return,
  as Planetoid's `cont_level` (issue #1), the ship is stopped (speed, bank,
  climb, aim); the bullets, mines and baiters are gone; on the planetoid each
  raider's captive is set down where the raider was and every raider and foe
  is scattered at least 0.8 rad from the ship (a swarmer to its far side,
  Planetoid's half a world away), seeking afresh; the humans falling or in the
  tractor beam are set down where they are. Those on the ground stay put
  (Planetoid scatters them too).)

## Weapons

* **Laser** (L; at most one shot every 0.2 s): a straight beam 0.5 R long
  from the nose, 12° below the heading (the weapon's built-in bias, calibrated
  for a small, curved planetoid: about the chord to a point at your own
  height 0.5 R ahead, low down), tilted up to 12° further up or down by the
  aim, which eases (0.4 s) towards the rate of climb's share of its maximum,
  so the aim stays steady while the flight stays agile. The game marks where
  it would end with a small reticle, and brackets the raiders in the middle
  of a 3 x 3 division of the view, raised to the aim (issues #7, #9: across,
  the middle third; up and down, a third of the height about the reticle's row
  flying level, rows 51-136, since the aim runs from row 62 climbing to 124
  diving; bombers too, not swarmers: issue #8): green within its reach, yellow dotted behind the ship, none beyond
  it (the red brackets dropped). The brackets frame the raider's sprite, so
  they grow as it nears. The beam
  stops at terrain (marched in steps of 0.008 R through the radial index) or
  at the first raider within 0.03 R of it. It is drawn for 0.12 s,
  alternating white and yellow. (`?cam=classic`: 0.8 R along the chord to the
  point at the ship's own altitude, about 20° below level at cruise.) The
  game's travels as Planetoid's: up to four beams, each fixed where it was
  fired, its head running out 0.125 R a frame and its tail a quarter of that;
  the raider its head reaches is hit; it is drawn in Planetoid's flashing
  colour, broken by Planetoid's stipple for 32 pixels from where it was fired.
* **Bomb** (semicolon; at most one every 0.6 s): released with the ship's velocity
  plus 0.6 R/s straight up, then falls under gravity of 0.45 R/s² towards
  the centre. It hits a mothership within 0.09 R (3 hits destroy one), a
  raider within 0.035 R, or terrain, where it also destroys raiders within
  0.07 R. It expires after 8 s. Lofted bombs are the way to reach
  motherships above the ceiling.
* **Smart bomb** (Shift, a press: held, one; Planetoid's TAB, `smartbomb`): 3 at
  the start, one more with each extra life (every 10,000). Each destroys every
  raider and foe within 0.75 R of the ship (Planetoid's: those on the screen),
  scored as if shot, a raider's captive let fall; twice, as Planetoid's two
  passes, so the swarmers a pod releases go too; and the mines there. The
  humans and the motherships are spared. The background flashes white for
  0.16 s (Planetoid's 2 frames). Only while the ship flies; none left, nothing.

## Humans

* 24 on the ground at the start, at random places on low ground
  (terrain below 1.03 R).
* States: on the ground, carried, falling, held by the tractor beam, cargo,
  lost.
* Released from a destroyed raider, a human drifts down slowly rather than
  falling under the bombs' gravity: it accelerates at 0.1 R/s² to a terminal
  0.06 R/s (about 4 s from 0.2 R up, 11 s from 0.65 R). It survives landing
  if dropped from less than 0.12 R above the ground (+250); otherwise it dies
  unless caught.
* **Tractor beam**: a cone under the ship, 0.15 R deep, 30° half-angle, 0.02 R
  radius at its top. A falling human inside it is locked irrevocably: it is
  held in the ship's frame (forward, side and up offsets) and reeled in at
  0.2 R/s whatever the ship does; only the ship's destruction releases it.
  (In world space the ship at full speed outran the pull.) It is drawn as a
  dotted cyan beam. On contact (within 0.03 R) the human becomes cargo: +500.
* **Delivery**: fly with cargo to within 0.06 R of the ground: the human is
  set down there. +500.
* **Between levels** (the tally's start), a clean slate: a human falling, carried, in the
  tractor beam or aboard is set down on the ground where it is (carried: beneath its raider;
  aboard: beneath the ship), counted in the tally as safe; everything in flight is cleared
  (raiders, foes, bullets, mines, the laser's beams, particles, popups, debris, wrecks) and the
  laser's cooldown (the game: and a death in progress cut to its last frame, the ship returning
  as the next level begins; decisions.md, "a clean slate").

## Raiders

Raiders pursue their mission and do not hunt the player; from level 2 they
shoot at it when it can see them.

* Launched from the level's motherships (progression.md): each carries its
  share of the level's raiders (8 at level 1, 2 more a level, to 38 at level 16) and
  launches them over about 150 s (the first 3 s after it arrives, then one
  an interval, staggered), with at most 6 alive (8 from level 9). Spawned near the
  mothership, just below it. Their speeds below are level 6's: level 1's
  are half of them, 0.1 more a level, to 1.2 of them from level 8.
* **Seek**: choose the nearest human on the ground that no other raider has
  claimed; fly over the surface towards it at 0.08 rad/s, cruising at
  max(terrain + 0.08, 1.15) R and climbing or descending at up to 0.08 R/s;
  near it (within 0.08 rad), descend to 0.02 R above it. Within 0.012 rad and
  0.02 R height: abduct.
* **Abduct**: carry the human to the nearest living mothership at 0.06 rad/s,
  climbing at 0.035 R/s, about 19 s from the ground: the window for a
  rescue. Within 0.06 R of the mothership (the game: within 0.02 R of its lower
  apex, so it is seen to reach it) the human is lost and the raider docks (it leaves play). With no mothership left, a carrier climbs to
  1.55 R and the human is lost there.
* **Patrol**: with no humans left to take, drift slowly over the surface at
  cruise height.
* Each raider costs at most one human, so a level's complement sets the
  most it can cost: undefended, level 1 (8 raiders) ends after about 3.5
  minutes with 8 humans lost.
* **Shoot** from level 2 (Planetoid's `shootchance`, `shoot`): a raider that
  can be seen (on the screen below the scanner, not hidden by the terrain,
  within 1.0 R of the living ship: nothing shoots you that you cannot see)
  fires with Planetoid's odds, 10/256 an AI tick of its 50/6 a second (about
  a third a second). At most two bullets at once. Each is aimed not at the
  ship but beside it, 0.01-0.035 R off in one of 16 directions across its side
  and up (so it comes in off the line of sight, seen; held steady, about 60%
  still hit), the ship's velocity added, at the larger of the distance over 1.28 s
  (Planetoid's 64 frames) and the level's least speed (0.12 R/s at level 2,
  0.03 more a level, to 0.54 at level 16: Planetoid's `_shootspeed`, uncapped); straight, at a
  constant speed; gone after 3.2 s or in the terrain. Drawn as Planetoid's
  `imgKugel`: 2 x 2 pixels, white (hidden by the terrain as the raiders
  are). A hit (within 0.025 R; not while invulnerable) scores 25, then the
  ship is destroyed. The game's hit is swept over its 12.5 Hz frame; the
  game's bullets also go when 2 R from the centre. The tally clears them.
* Shot or bombed: +150; a carried human is released (and falls). Flying into
  a raider destroys both.
* Raiders bob slightly (±0.006 R).

## Planetoid's other enemies

Planetoid's bombers, pods, swarmers and baiters (progression.md), at
Planetoid's size, each a 3D reading of its rule. Nothing shoots or lays a
mine unless it can be seen (as the raiders). Their speeds below are level
6's, scaled by the level as the raiders'.

* **Launched** at the attack's start from the motherships in turn: bombers
  from level 3 (min(5, n - 1); one more a level from 9, to 10 at 13), pods from level 4 (min(3, n - 3)), at
  1.15-1.35 R (pods 1.35-1.5 R), each heading a random way. The level does
  not end while a bomber, pod or swarmer is about; baiters don't hold it.
* **Bombers** fly a great circle at 0.05 rad/s, on a slow sine about their
  launch height (±0.08 R at 0.8 rad/s), and lay **mines** where they are
  (Planetoid's 60/256 a tick: 15.6% a 12.5 Hz frame) while seen within 1 R
  of the ship; at most 64; a mine hangs still for 12 s at level 3, 6 s longer
  each level (48 s at level 9, 90 s from level 16). (The prototype: a quarter
  as often, at most three, 8 s.)
  Touching one (within 0.025 R; the game's test swept over the frame) scores
  25, then the ship is destroyed. Drawn as bullets.
* **Pods** drift on a great circle at 0.03 rad/s. However one dies (shot or
  rammed) it releases 5-12 **swarmers** where it was (the game: into free
  slots, at most 16 foes at once, 24 from level 9; the rest lost, as Planetoid's).
* **Swarmers** rush the ship (0.22 rad/s), past it, on to 0.25 rad, and swing
  back, about its height (±0.03 R at 3 rad/s, climbing at most 0.15 R/s),
  shooting as they come (Planetoid's 30/256 a tick). They may ram: both are
  destroyed. Planetoid's swarmer sound now and then (15/256 a tick) while
  any are about.
* **Baiters** harry, not ram: from 3 minutes into a level (attacking), one
  every 10 s, at most three, launched from the nearest mothership present
  (0.1 R below its centre; none present: 0.8 rad behind the ship). Each takes
  a station off one of the ship's forward flanks (0.95 rad off the heading,
  0.2 rad away, ±0.02 rad), keeping pace however fast the ship flies (at
  most its speed + 0.2 rad/s), settling with a time constant of 1.5 s, so it
  can be turned on; every 4-7 s on station it sweeps across in front of the
  nose to the other flank at 0.5 rad/s, the chance to hit it; never nearer
  than 0.12 rad; at the height of the ship's beam at its distance (±0.012
  R), so that the beam can reach it. It shoots 15/256 a tick on station,
  40/256 sweeping.
* Kept 0.03 R above the ground. The laser hits them as raiders (the nearest
  along the beam). Explosions: pods red, magenta and white; the others
  green, yellow and white. The tally clears them and the mines.
* **Drawn** as Planetoid's own sprites (its rotating colours: our 9-11; its
  flashing one: 12), upright, centred, in three size steps (half, Planetoid's,
  double) by k, the raider's width at their depth over 8 pixels: half under
  1/√2, double from √2, none under 1/4; hidden by the terrain as the others.
  In the game (not the prototype) the bomber at Planetoid's size and double
  leans as the raiders do (the five rotations, from its radial's tip),
  RotSprite's leans (`sim.foe_set`) about its plain-scaled upright; at half
  size it stays upright.
* **Scanner**: bombers magenta, pods and swarmers red, baiters green.

## Motherships

* One to four a level (1 at level 1, 2 to level 4, 3 to level 8, then 4), warping in
  as it begins and out as it ends; above the atmosphere at 1.9 R, beyond
  the ship's ceiling (1.65 R); a raider's captive is lost on reaching 1.78 R, the bottom of the game's
  mothership (`?cam=classic`: at 1.65 R, ceiling 1.45 R, lost at 1.55 R).
* Each drifts slowly about its own axis (0.015 rad/s).
* Three bomb hits destroy one: +1000. They can only be reached with lofted
  bombs.
* Lights blink: on, on, off, 2.5 times a second.

## The planet lost

When the last human is lost (progression.md, "Planet lost: the battle in space"; the
prototype's SPACE, planetLost, updatePlanetLost; the game: game_ref's BEAMS, SHATTER and SPACE,
debris_ref):

* **The beams (6.8 s).** The foes, mines and bullets vanish; the level's motherships warp to
  stations ahead of the ship (0.7 rad along its heading, 0.35 rad apart across it, four in the width of three) and hold
  there while the music fades out (about 1 s) and 2 s of silence (the game, issue #18: the
  prototype held 1.2 s); then, from 3 s, the battle's music begins and they fire their great beams: four parallel lines each from the lower apex to the terrain
  beneath, 0.012 R about the radial, turning at 2 rad/s, in the land's complementary colour
  (red: cyan; green: magenta; yellow: blue; cyan: red; magenta: green; blue: yellow; white:
  magenta). While they fire the landscape flashes white (the game: on alternate frames); the camera eases out
  (time constant 0.6 s, through a smoothstep) to a **vantage** to watch the destruction, every
  mothership, its beam and the surface in view: above the motherships' height (the prototype
  2.8 R, the game 2.4 R), on the great circle from their middle through the ship, 0.15 rad back
  past the ship, looking at their middle at 1.4 R, up its own radial; the eye, the forward and
  the up blended; back to the ship's camera as the battle begins (the game: no scanner or HUD
  while the camera is mostly the vantage's); Planetoid's mutant sound (the game: every 0.64 s while
  they fire).
* **The break-up (3 s).** The terrain is gone: nothing to hit or hide behind (the ground 0.5 R).
  A quarter of its drawable edges (the game: every other of those, 187) fly out to a ring, a
  torus in its equatorial plane, 3.0 R about its axis, 0.3 R thick: each from its place to its
  slot (seeded: the same every time), turning about its own axis, settling in 4-7 s; then
  tumbling at 0.3 rad/s while the ring turns at 0.01 rad/s. White for 0.3 s, then the land's
  colour. The ring is a backdrop, beyond where the ship flies. The flight band becomes a
  **shell** about the motherships' height, 1.5 of their diameters above and below it
  (1.54-2.26 R; the game: from the motherships' 1.9 R and 0.12 R apex); a ship below it is
  dragged up into it at 0.2 R/s (its least height rising); the camera's clearance is from 1.0 R.
* **The battle in space.** The altimeter reads the shell, 0.02 R beyond it each way (ticks
  every 0.1 R, the shell's floor and top long, the motherships' height magenta; no terrain);
  DESTROY THE MOTHERSHIPS for 4 s; TRACTOR FIELD blinking within 0.005 R of the shell's edges.
  The motherships are targets: 12 hits each at the lower apex (within 0.05 R of the beam),
  2000 points each, a great burst when destroyed. Their weak spots are found by ear: a hit
  there sounds Planetoid's explosion, throws a burst of 20 particles (white, yellow, magenta,
  red) and flashes the mothership white for 0.16 s (the game: 2 frames); a hit on its hull
  elsewhere (the beam's nearest approach to its centre inside the octahedron, |a| + |b| + |c|
  within 0.12 R in its own axes) stops the beam there with a dull clunk, like a cowbell (the
  game: sound 20), and a spark of 4 (blue and white), and does no harm; with 3 hits or fewer left it is white every other frame
  (frantic). Their raiders
  still to launch come as escorts after 12 s of calm, one every 7 s, at most 4 about: each
  circling the ship's place (its bearing from the ship, not from the ship's heading, so turning
  to one faces it) 0.12-0.25 rad away at 0.25-0.7 rad/s either way, a new rate and range about
  every 1.6 s, keeping pace (the ship's speed + 0.25 rad/s, settling in 0.8 s, but never above
  0.18 rad/s: the ship catches them), never nearer than 0.1 rad, at the height of the
  ship's beam there (± 0.02 R), within the shell, shooting while seen (8/256 a tick, at any
  level).
* **A mothership destroyed breaks up**: its octahedron's 12 edges, in their colours (8 yellow, 4
  green), each flying out from its centre at its own speed (0.03-0.08 R/s) and tumbling about
  its own axis (1-3 rad/s, either way), unhidden, gone after 3.5 s (the game: 43 frames); several
  may break up at once.
* **Won** (the last destroyed): every escort blows up (no score) and every bullet goes; the wreck
  is watched for 3 s, the ship still flying in the shell, the ring turning (no PLANET LOST, no
  battle words).
* **Victory** (every mothership destroyed, the wreck watched): the ship **hyperspaces** home, a
  cut behind the tally: where a game starts (its place, heading and height, the camera as at a new game), at
  rest, invulnerable for 2 s; the tally (no humans to count), then the next level on a new
  planetoid: the terrain back, the next colour, its humans restored.
* Losing the last life: the game is over, as ever.

## Drawing

* **Terrain**: back-face culling, then the floating horizon with the owner
  check, nearest convex group first (the method in
  [decisions.md](decisions.md), and `game/src/phgame/render_ref.py` on the
  target).
* **Sprites**, pre-rendered (`phgeom proto-data`, from `sim.sprite`) at
  several size steps and 5 rotations (-30°, -15°, 0°, 15°, 30°), so each is
  drawn nearly upright relative to the local radial direction:

  | Sprite | Size steps (pixel heights) |
  |---|---|
  | raider (Planetoid's lander: ½, ¾, 1, 1½, 2, 2½ times) | 4, 6, 8, 12, 16, 20 |
  | mothership (lights on and off) | 8, 12, 17, 24 (drawn 1.6 times its nominal size) |
  | human (anchored at its feet) | 4, 6, 8 |
  | ship, ship-up, ship-down | 10, 12, 12 |

* **Size**: humans and motherships are sized from their world size and depth
  (nearest step; under half the smallest step, not drawn). Raiders are sized
  relative to the ship as a depth cue: a raider at the ship's depth is the
  step nearest the ship's width, scaling as 1/depth.
* **The raider** is Acornsoft Planetoid's lander (7 x 8 MODE 2 pixels, green
  and yellow), its steps and rotations made by RotSprite (`sim.rotsprite`):
  each pixel two square cells, Scale2x three times (diagonals kept, no new
  colours), rotated, sampled back, each pixel its most common colour where
  enough of it is covered. Upright at 1 it is Planetoid's, pixel for pixel.
* **Rotation**: the nearest of the 5 to the on-screen direction of the
  object's radial. The ship adds -30° × bank (bank shown as roll), and uses
  ship-up or ship-down while climbing or descending faster than a quarter of
  the maximum rate. Its own sprite is always the same size. (The game draws
  the ship from a 3D model instead, rolled truly with its bank, pitched 12°,
  and seen from one of three camera elevations.)
* **Occlusion** (the game tests it exactly instead: [decisions](decisions.md)):
  whole sprites, by marching the line of sight from the eye
  to the object through the exact radial terrain index (steps of 0.012 R).
  Humans are tested at a point 0.006 R above their feet.
* **Order**: far to near by camera depth; the ship last.
* **Ground cross**: a small cyan cross on the terrain directly beneath the
  ship, the main height cue. Its visibility is a line-of-sight march too:
  the finished skyline cannot be used, because farther mountains have raised
  it and taken ownership of its columns. D toggles an optional dotted blue
  drop line from the ship to the cross.
* **Effects**: explosions as particles (single pixels, 0.6–1.1 s, coloured by
  what exploded); bombs as two pixels (white over yellow).

## Scanner and HUD (rows 0–31)

* **Scanner**: a stereographic disc of the ship's hemisphere, viewed
  obliquely (an ellipse with half-axes of 26 and 13 pixels, centred at
  column 80, row 15; the prototype row 47), with height sticks. The ship is at the centre, its
  forward direction upwards. A contact's position is tan(θ/2) along its
  bearing (θ its angle from the ship's radial); its stick's height is its
  altitude above 1 R, 16 pixels per R (the prototype 32), cut at row 0. Contacts are drawn far to near.
  Motherships magenta, raiders green (blinking yellow while carrying),
  bombers magenta, pods and swarmers red, baiters green, humans yellow; the ship a white stick of its own altitude. Coverage does
  not depend on altitude.
* The HUD's left is the game's state, its right the ship's.
* **Level** (the game, issue #10): ATTACK WAVE and its number just below the HUD for a
  level's first 4 s (the tally's words), and L with two digits (cyan) beside the humans left.
  A blank line beneath the banner, the level's name (issue #17), centred on it, in the HUD's 3 x 5 font and the
  flashing colour: LEARNING TO FLY, THE VISITORS, DISTANT EARLY WARNING, STRATOSFEAR, PROTECT AND
  SURVIVE, FLYING NIGHTMARE, GAMES WITHOUT FRONTIERS, TWO TRIBES, CATCH ME NOW I'M FALLING, LAND
  OF CONFUSION, ALL FALL DOWN, DON'T GIVE UP, INTO THE VOID, ASHES TO ASHES, NO MORE HEROES, THE
  FINAL COUNTDOWN; then again with Roman numerals (LEARNING TO FLY II), to level 99. Drawn as
  lines after the HUD's, only if the frame has room for them all, and not once the game is over.
* **Score** (left): six yellow digits, top left. Below: lives (white marks), humans
  remaining (H and two digits, green), and ASSIST when the assist is on.
* **Altimeter** (right): a vertical blue scale at column 152, rows 4–28 (the prototype 4–57), covering
  0.95–1.70 R, ticks every 0.1 R (wider at 1.0). A red bar shows the terrain
  height beneath the ship; a white marker the ship's altitude, blinking red
  when clearance is under 0.02 R.
* **Speed and smart bombs** (right, between the scanner and the altimeter, from
  column 124): the smart bombs left (a magenta mark each, 1 x 3 pixels, 3 apart,
  rows 21–23, eight at most) and the speed bar (row 28; cyan, magenta in reverse).
* Messages: PAUSED, GAME OVER (the prototype: Enter restarts; the game: the Hall of Fame
  after 2 s, see "Between games"), PLANET LOST (no humans
  left, until the battle in space); in space DESTROY THE MOTHERSHIPS and
  TRACTOR FIELD (the game: as sprites, no lines).

## Keys

| Key | Action |
|---|---|
| Z / X | bank left / right |
| K / M | climb / descend |
| Space / C | thrust / reverse thrust |
| L | fire laser |
| Shift | smart bomb (a press; Planetoid's TAB) |
| ; | release bomb (the game: not yet; see decisions.md) |
| H | the game: show or hide the scanner and HUD (the prototype: one human left, for testing) |
| Z X H | the game's quick disc, for testing: H pressed while Z and X are held loses every human |
| Z X L | the game's quick disc, for testing: one human left, the one nearest a mothership (the prototype's H); the planet lost when it goes |
| Z X C | the game's quick disc, for testing: the level skipped (the motherships warp out at once, then the tally and the next level) |
| S | the prototype, for testing: straight to space |
| A | terrain assist on/off |
| D | drop line on/off |
| P | pause (the prototype; the game too, issue #15: a press pauses, another plays on; the frame held, the sounds flushed, the music silent and its place kept) |
| Escape | the game: abandon the game, at once, the score nothing (Planetoid's), to the Hall of Fame |
| 1 | the game: sound on or off, all of it (\*FX210; a press, at any time but naming) |
| 2 | the game: the Music 5000 score on or off (heard only while the sound is on; docs/music-5000.md: the title's piece while loading and between games, flight's in flight, from its own bank, the battle's in space) |
| Enter | restart (the prototype; the game has its screens between games instead) |

The game's keys screen lists only the game's own keys (Z X K M Space C L H, the host's
`key_codes`, Shift, P, Escape, 1 and 2): not the prototype's, nor the quick disc's Z X H, Z X L and Z X C.

## Between games (the game only)

Acornsoft Planetoid's MODE 7 screens (host/session.asm; decisions.md, "Planetoid's screens
between games"). The browser prototype has none.

* **Loaded**: the title gives way to the **keys screen**, laid out as Planetoid's own: the
  banner (Planetoid's: yellow, double height, on red) "Planetoid Horizons"; "KEYS:"; each key,
  yellow, right-aligned to column 16, " - " and its action in capitals, in groups (K UP, M
  DOWN; Z BANK LEFT, X BANK RIGHT; SPACE FORWARD THRUST, C REVERSE THRUST; L FIRE, SHIFT SMART BOMB; H SCANNER ON/OFF, P PAUSE ON/OFF, ESCAPE ABANDON GAME; 1 SOUND ON/OFF, 2 MUSIC ON/OFF); "Press SPACE BAR to continue", flashing.
* **Attract**: the keys screen and the **Hall of Fame** in turn, 16 s each, until SPACE (a
  press: SPACE held over from before counts only once let go).
* **SPACE** starts a game (MODE 2): level 1, three lives, no score. Held on, it is not
  thrust until let go; keys typed meanwhile are forgotten.
* **Game over**: GAME OVER for 2 s (the world running on), then the Hall of Fame: eight
  entries, at first ranks: Defender 50000 (for Williams' Defender), Guardian 40000, Protector 30000,
  Warden 20000, Sentinel 15000, Ranger 10000, Patrol 5000, Rookie 2000. A score beating an entry
  (strictly) goes in above it, the last falling off: "Congratulations", "Please enter your
  name" (up to 20 characters, Return to finish); then "Today's Greatest" and "Press the SPACE
  BAR to play again" (before the first game, "... to play"), flashing; then the attract again.
* The Hall of Fame is kept in memory only: it lasts until Break, not on the disc.

## Scoring

Acornsoft Planetoid's (the user: "we really are making Planetoid in 3D";
[planetoid-score-popups.md](planetoid-score-popups.md)); `?cam=classic`: the
prototype's first, 250 for a catch and nothing for a safe landing.

| Event | Points |
|---|---|
| Raider destroyed | 150 |
| Falling human caught | 500 |
| Human delivered | 500 |
| Human lands safely by itself | 250 |
| Hit by a bullet or a mine (then destroyed) | 25 |
| Baiter destroyed | 150 |
| Bomber, swarmer destroyed | 250 |
| Pod destroyed | 1000 |
| Mothership destroyed (bombed; the game: no bombs) | 1000 |
| Mothership destroyed in space (12 laser hits at its apex) | 2000 |

In the game each of the humans' three shows Planetoid's own floating "500" or
"250" (10 x 8 pixels, the digits' colours rotating through red, yellow and
blue each frame), fixed where it appeared, for 3.2 s (at most three at once).

## Differences from the brief

* Reverse is decided: reverse thrust (C), the ship still facing forwards.
* Raiders don't hunt the player, and docking takes them out of play.
* Released humans drift down slowly instead of falling ballistically, and
  are caught by an irrevocable tractor beam.
* The laser fires 12° below the heading, its aim eased with the climb; a
  reticle and range brackets help aiming.
* The camera's yaw is locked to the heading; its pitch follows altitude
  clearance and climb rate; high up it drops to the ship's level.
* A ground cross (and optional drop line) and the altimeter give height cues.

## Not yet in the prototype

Larger planetoids, sound, and the game's screens between games (levels: progression.md).
