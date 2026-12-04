# Level progression: a plan

How Planetoid Horizons goes from level to level, keeping Acornsoft Planetoid's character
([planetoid-rules.md](planetoid-rules.md)) at a pace a 3D game can be played at, and what
we need to make for it. The user's direction, 2026-11-23: all the character of the original;
our numbers may differ; about 3-minute levels; more enemy types as the levels go on; no end
(it just gets too hard to survive); one planetoid geometry, its colour changing every four
levels.

## Principles

* **The motherships explain Planetoid's landers.** In the original the landers appear from
  nowhere above; ours are launched from motherships, which arrive at the start of a level
  and depart at its end.
* **Planetoid's character, gentler.** The same cast (raiders, bombers, pods, swarmers,
  baiters; but no mutants: the battle against the motherships takes their place), the same scoring, the same end-of-wave tally and colour cycling, the
  same "too long here and it gets nasty"; but fewer at once, and fair in 3D: nothing shoots
  you that you cannot see.
* **No end.** Levels go on, each a little harder, until the player can no longer survive.
* **About 3 minutes a level**, set by the motherships' complement and their launch rate.

## A level

1. **Arrival.** The level's motherships warp in at their stations above the planetoid
   (level 1: one).
2. **Attack.** Each mothership carries a complement of raiders and launches them steadily
   from its lowest point, so that a level's raiders are out over about 2.5 minutes. Raiders
   seek humans and carry them up, as now. A raider that docks with its captive takes it
   into the mothership (the human is lost). Other enemy types join from later levels (the
   table below).
3. **Lingering.** After about 3 minutes, **baiters** start to arrive (Planetoid: from 46-51 s
   in, then every 10 s), one at a time and then more often, until the level ends: the
   pressure that keeps the player from hanging back.
4. **The end.** When a mothership has launched its whole complement and every enemy it
   released is gone, it **departs** (warps out). When the last has gone, the level is won.
5. **The tally** (Planetoid's, almost exactly: below), then the next level. Between levels,
   a clean slate: everything in flight (raiders, foes, bullets, mines, bombs, lasers,
   particles, wreckage, debris) cleared, and any human falling, carried, in the tractor beam
   or aboard set down where it is, counted in the tally as safe.

### Planetoid's tally screen

`done_level` (planet2.asm 3818-3867) clears the screen and prints, in the flashing colour
(`PAL_FLASH`, in custom characters 224-238, letters 4 pixels wide, two to a character):

```
ATTACK WAVE 3 COMPLETED
     BONUS X 300
 [man] [man] [man] ...
```

The wave's number goes between "WAVE" and "COMPLETED"; the bonus is the level times 100 (500
from level 5), two zeros printed after its digits. Then the surviving humans are drawn one
at a time in a row, each adding the bonus to the score as it appears (4 frames apart, 0.08
s), and a pause of 70 frames (1.4 s). We draw it the same: the same words in the same font
(as line glyphs, like the HUD's, or sprites), in our flashing colour (logical 12), the
humans as their sprite, the score counting up with each.

## The progression

| Level | Motherships | New | The planetoid's colour |
|---|---|---|---|
| 1 | 1 | Raiders that seek and abduct; they **do not shoot**. A level to learn the game. | red |
| 2 | 2 | Raiders **shoot** (when they can be seen: below). | red |
| 3 | 2 | **Bombers**, laying mines. | red |
| 4 | 2 | **Pods**, bursting into **swarmers** when hit. | red |
| 5 | 3 | Humans **restored**; raiders faster. | green |
| 6-8 | 3 | More of each; bullets faster. | green |
| 9 | 4 | Humans restored; a fourth mothership, more raiders and foes at once; from here a bomber more a level (to 10). | yellow |
| ... | ... | ... every 4th level: a new colour, the humans restored. | cyan, magenta, ... |

Planetoid restores its humans every 5th level and turns the surface green; here the
restoration comes with the change of colour, every 4th. What grows with the level, as in
Planetoid: the raiders' speed (from about half the prototype's at level 1, capped), the bullets' speed (uncapped), the numbers of
bombers and pods (capped), the motherships' complements; and how soon baiters come.

## The enemies

* **Raiders** (Planetoid's landers). Seek a walking human, descend, carry it up; dock at the
  mothership. **Slow in the first levels** (the user): Planetoid's landers start at less
  than half their top speed (dX min 10, rising by 2 a level to 22 at level 7); ours start at
  about half the prototype's speeds (seeking 0.08 rad/s, carrying 0.06, patrolling 0.04)
  and reach them by about level 6, a little faster after, capped. Slower raiders also take
  longer to carry a human up, giving the player time to learn the rescue. **Shoot only when visible** to the player: on the screen and not hidden by the
  terrain (the test the sprites already make), so that nothing out of sight can hit you.
  Planetoid's odds: 10/256 an AI tick, within a screen's width of the ship.
* **Their bullets**, as Planetoid's (`shoot`, `target_ship`, `ai_object`): aimed at where
  the ship is when fired (its velocity included), flying straight at a constant speed, at
  least `_shootspeed` (rising with the level); at most two at once; **they decay**: each
  lives 160 frames (3.2 s at 50 Hz) or until it leaves the screen. Drawn as Planetoid's 2 x 2
  `imgKugel`. Being hit: death (Planetoid scores the bullet, +25, first).
* **No mutants** (the user: too hard). Planetoid turns a lander into a mutant the moment its
  captive is taken, and every lander when the planet is lost; here the battle against the
  motherships, when the planet is lost, takes their place.
* **Bombers** (from level 3). Planetoid's sprite, colours and all: its body in the rotating
  colours (Planetoid's 1-3, red, yellow, blue: our 9-11, which the host already cycles for
  the score popups), its outline magenta. They fly on a slow vertical sine about a height,
  and lay mines (60/256 a tick, while in view): mines hang where laid, in the air, until
  they leave the view. They don't shoot.
* **Pods and swarmers** (from level 4). A pod drifts and never shoots; however it dies (shot
  or rammed), it releases 5-12 swarmers, which swing through and past the ship and back,
  shooting as they come (30/256).
* **Baiters** (lingering). Planetoid's re-aim at the ship every 10-17 ticks; flown straight
  at it in 3D they appear from nowhere and ram (the user: too crude). Ours harry instead:
  launched from the nearest mothership (seen coming on the scanner), they take a station off
  one of the ship's forward flanks (about 55 degrees off the heading, 0.2 rad away, at the
  height of the ship's dipping beam at that distance), keep pace however fast it flies but
  settle back slowly (1.5 s) when it turns, so it can be turned on; and every 4-7 s sweep
  slowly across in front of its nose to the other flank, the chance to hit them; never closer
  than 0.12 rad. They shoot (15/256
  on station, 40/256 sweeping), and don't count towards the level's end.

## Planet lost: the battle in space

When the last human is lost:

1. **The planetoid is destroyed.** The motherships close in (warping to stations ahead of
   the ship, the view easing out to a vantage that shows them all, their beams and the
   surface: 2.8 R up, 0.15 rad back past the ship from their middle, looking at 1.4 R above
   it; back to the ship's view as the battle starts) and fire their great beams (Death Star style) from
   their lowest points: four parallel lines each, turning, in the colour complementary to
   the landscape's (cyan on red, magenta on green, ...). The landscape flashes white; then
   it breaks up: a quarter of its edges, each tumbling from its place on the planetoid out
   to a precomputed slot (seeded, a table for the ARM) in a **debris ring**, a torus in the
   planetoid's equatorial plane, its centre line at 3.0 R (well beyond the motherships'
   1.9 and the shell the ship flies in), 0.3 R thick; settled (4-7 s), the segments tumble slowly
   and the ring turns about its axis: something to see motion against.
2. **A battle in free space.** No terrain; the flight band becomes a **shell** about the
   motherships' height, 1.5 of their diameters above and below it (1.54-2.26 R: the user,
   2026-11-24), so that height is never a search: the targets are always near the middle of
   the view, and the dipping beam reaches their weak spots from just above. The ship is
   dragged up into the shell as the planetoid breaks (0.2 R/s); the escorts are confined to
   it too. The shell's edges are the motherships' **tractor field** ("TRACTOR FIELD"
   flashing). The ring lies beyond it, a backdrop. The flight model is unchanged (height
   above a centre); only the band and the absence of terrain differ. The altimeter shows
   the shell (ticks every 0.1 R, its edges long, the motherships' height magenta).
3. **The motherships become targets**: their lowest points, the beams' emitters, their weak
   spots, needing many hits (the prototype: 12, 2000 points each). Discoverable by ear: a hit on the
   hull elsewhere (the octahedron) stops the beam with a dull clunk, like a cowbell, and a
   small spark, and does no harm; a hit on the weak spot sounds Planetoid's explosion, throws
   a burst of particles and flashes the
   mothership white once (0.16 s); with 3 hits left (from the antepenultimate) it flashes
   frantically, white every other frame. Their remaining raiders
   launch quickly and fight as escorts: swarming, not ramming, each circling the ship at its
   own distance (0.15-0.25 rad), direction and rate, at the height of its beam there, never
   nearer than 0.1 rad, shooting while seen (8/256 a tick, whatever the level). The first
   comes after 12 s of calm (time to take in the ring), then one every 7 s, at most 4 at once.
   A mothership destroyed **breaks up**: its octahedron's 12 edges (yellow and green, as
   drawn) fly out from its centre (0.03-0.08 R/s), each tumbling about its own axis (1-3
   rad/s), gone after 3.5 s. When the last is destroyed the escorts blow up and their
   bullets vanish, and the wreck is watched for 3 s before the tally.
4. **Winning** (every mothership destroyed) earns a new planetoid for the next level: the
   same geometry, the next colour, its humans arriving after the tally (which has none to
   count). The ship **hyperspaces** back to where a game starts (a cut behind the tally, not
   a flight), at rest, briefly invulnerable. **Losing** costs lives as ever; the
   game ends when they run out.

Without terrain to draw, the frame has time for more enemies on screen.

## Scoring and lives

As Planetoid: raiders, baiters 150; bombers, swarmers 250; pods 1000; humans 500
caught, 500 set down, 250 landing safely; the tally's bonus (100 a human at level 1, + 100 a
level to 500). Three lives; an extra life every 10,000 points. (Planetoid's smart bomb, an
extra with each life, and its hyperspace: candidates for later.)

## What we need to make

Roughly in the order to build them; each first in the prototype where the pacing is to be
felt, then in the game, bit for bit on the ARM. **On the BBC** marks what the game has
(2026-11-24: items 1-6, 8-11 and the extra lives; decisions.md, "levels in the game", "raider fire in the
game", "the other enemies in the game" and "the planet lost in the game").

1. **Levels.** *On the BBC: game_ref.level_plans / start_level / level_frame, game.s.* A level state (number, phase: arriving, attacking, departing, tally) and the
   level's parameters from a table (motherships, complements, launch interval, which types,
   speeds); the end-of-level test; the game going on without end.
2. **Motherships arriving and departing**: a warp-in and warp-out (Planetoid's warp
   animation, or the octahedra growing from and shrinking to a point), and from one to three
   or four of them, at stations chosen per level. *On the BBC: one to three of the fixed
   stations, each present or not, a burst of particles and the warp sound as each appears
   (the arrival's end) and goes (the departure's start).*
3. **Complements and launching**: each mothership's raiders, launched at an interval, the
   level paced to about 3 minutes. *On the BBC, with the raiders' speeds by level (a table).*
4. **The tally screen**: Planetoid's words in its 4-pixel font (decoded from its custom
   characters: the loader's DATA lines), the bonus counted up human by human, in the
   flashing colour. *On the BBC, as sprites (objects_ref.tally_sprites, hud.s).*
5. **The planetoid's colour**: the terrain in its own logical colour, set by the palette for
   the level (no drawing cost); the humans restored every 4th level. *On the BBC: logical
   colour 13.*
6. **Raider fire**: the visibility test (as the sprites'), Planetoid's bullets (two at most,
   aimed, straight, decaying), their sprite, the ship's death by them; `_shootspeed` by level.
   *On the BBC: game_ref.maybe_shoot / shots_frame, game.s; a raider shoots only if it was
   drawn the frame before (objects_ref.frame_sprites, humans.s: G_SEEN); the bullet sprite
   103; the hit swept over the frame.*
8. **Bombers and mines**: the sprite (decoded from `imgBomber`, in our rotating colours), the
   sine flight, mines in the air (their sprite, collision). *On the BBC: game_ref.foes_frame,
   lay_mine, mines_frame, game.s; sprites 104-106 (three size steps), mines as bullets.*
9. **Pods and swarmers**: pods' drift, their burst into swarmers, the swarmers' swing. *On the
   BBC: kill_foe's burst (into free slots: 16 foes at most, 24 from level 9), the swing; sprites 107-112.*
10. **Baiters**: the lingering timer, their re-aiming chase. *On the BBC: the prototype's
    harrying baiters (launch_baiter, baiter_moves: a flank station, sweeps across the nose,
    at the beam's height); sprites 113-115.*
11. **Planet lost**: the motherships' beams, the planetoid's destruction (its lines as
    debris), the battle in space (the open band, the tractor field, motherships as targets
    with weak points and hit counts, escorts), and the new planetoid after. *On the BBC:
    game_ref's BEAMS, SHATTER and SPACE (planet_lost, planet_lost_frame, escort_moves,
    hit_mothership, victory), debris_ref (the beams' and the debris' lines), game.s and
    debris.s; the motherships' stations in the game's block, their octahedra rebuilt where
    they warp to; the debris every other of the prototype's 374 edges; the battle's words as
    sprites (116-118). The quick disc's Z X H loses every human, for testing. The shell
    (flight_ref's SPACE_FLOOR, SPACE_TOP, SPACE_PULL; the escorts confined to it; hud_ref's
    space scale), the hit flashes (game_ref's MS_FLASH, FRANTIC, Game.white: the mothership's
    lines white) and the hyperspace home (game_ref.hyperspace) as the prototype's of
    2026-11-24. A mothership destroyed breaks up (game_ref.wreck_mothership, wreck_frame;
    debris_ref.wreck_lines), the last's victory watched for 3 s (WON), and a clean slate between
    levels (game_ref.level_reset), as the prototype's of 2026-11-24 (decisions.md, "the
    motherships' wrecks, the wreck watched, a clean slate"). The destruction watched from a
    vantage (flight_ref.vantage_pose, game_ref.vantage_frame: 2.4 R, not the prototype's 2.8;
    decisions.md, "the vantage").*
12. **Lives and extras**: an extra life every 10,000 points (*on the BBC, with Planetoid's
    reward sound*); later, perhaps, the smart bomb and hyperspace.

Along the way: more sprites (the bullet, mine, mutant, bomber, pod, swarmer, baiter, in
their size steps; sideways RAM banks 6 and 7 are free), the ARM's object slots and lists
grown for the new types, and the frame's cost watched (each new type's AI and drawing).

## Open questions

* The complements and launch interval that make 3 minutes feel right, level by level.
* How the space battle's motherships take damage and show it.
* Whether a level's departing motherships can be chased and shot for a bonus.
* Sound (there is none yet).
