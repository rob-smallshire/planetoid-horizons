"""The game's state and its frame, in integers, exactly as the ARM runs it (arm/game.s): the
levels; the raiders and what they do to the humans; the ship's collisions, deaths and lives; falling
humans; explosions.

As the prototype (docs/gameplay.md), at the frame rate (12.5 Hz: the prototype's 25 Hz
rates doubled a step), with these differences:

* Levels (docs/progression.md, the prototype's levelPlan and startLevel): each level's
  motherships (the first ``ships`` of the world's fixed stations) warp in (ARRIVE, WARP_FRAMES:
  appearing at its end, a burst of particles and Planetoid's warp sound at each), launch the
  raiders they carry (ATTACK: each its complement, the first FIRST_LAUNCH after arriving, then
  one an interval, staggered, at most MAX_RAIDERS about), and warp out (DEPART) when every one
  is launched and none is left; then Planetoid's tally (TALLY: the world frozen, the surviving
  humans counted one a frame, each adding the bonus, then TALLY_PAUSE), and the next level. No
  end. The plan of a level (level_plans: motherships, complements, launch interval, the
  raiders' speeds scaled from about half the prototype's) is a table; from level NPLANS on, the
  last. Every 4th level (5, 9, ...) the humans are restored and the planetoid changes colour
  (LAND_COLOURS; the terrain's logical colour TERRAIN, set by the palette).
* An extra life every EXTRA_LIFE points (Planetoid's: with its reward sound).
* Raider fire (the prototype's SHOT, maybeShoot, updateShots; Planetoid's shoot): from level
  2 (a plan's ``shoot``), a raider seen (drawn: Game.seen, which the frame's drawing sets,
  objects_ref.frame_sprites, so the previous frame's) within SHOT_RANGE of the flying ship
  fires with Planetoid's odds (SHOT_ODDS a frame); at most MAX_SHOTS bullets; each aimed at
  the ship plus its velocity, at max(the distance over 1.28 s, the level's ``shot_speed``),
  straight, for SHOT_LIFE frames or until inside the terrain (or SHOT_FAR out); a hit
  scores SCORE_SHOT, then the ship dies. The hit is swept (the bullet's step against the
  ship's over the frame, within SHOT_HIT): at 12.5 Hz a bullet steps up to 0.1 R a frame,
  past the prototype's point test's reach.
* Planetoid's other enemies (the prototype's FOE, MINE, BAITER, launchFoe, updateFoes,
  killFoe): from level 3 bombers (a great circle, a slow sine about their height, laying
  mines while seen: at most MAX_MINES, each hanging longer each level (Plan.mine_life), a touch scoring
  SCORE_SHOT and killing the ship, the touch swept as the bullets'), from level 4 pods (a
  slow great circle; however they die, 5-12 swarmers), swarmers (rushing the ship,
  overshooting to SWARM_TURN and swinging back, shooting as they come), launched at the
  attack's start from the motherships in turn; and from BAIT_FROM frames into a level,
  baiters (one every BAIT_EVERY, at most MAX_BAITERS: from the nearest mothership, to a
  station off a forward flank, sweeping across the nose now and then, never nearer than
  BAIT_KEEP, at the height of the ship's beam at their distance, shooting while seen). In
  at most MAX_FOES slots (Planetoid's: a burst's swarmers without a free slot are lost).
  Each a foe's ground is looked up every GROUND_EVERY frames, as the raiders'. Their phases
  are 16-bit turns on a 1024-step sine table (SINES); a baiter's flank angle too; its gap
  to its station the chord (the arc's within half a percent where it matters). The level
  ends with no bomber, pod or swarmer about (baiters do not hold it open).
* The planet lost (the prototype's SPACE, planetLost, updatePlanetLost, ESCORT; docs/progression.md):
  every human lost while attacking, the foes, mines and bullets go and the motherships present
  warp to stations ahead of the ship (planet_lost: their octahedra rebuilt there in integers,
  motherships_ref.build_int; the stations kept in the game's block, Game.ms_*) and fire their
  great beams (BEAMS: from CLOSE_IN, the landscape flashing, Planetoid's mutant sound, the camera
  eased out to a vantage: vantage_frame, the ship's vantage); then the planetoid breaks up (SHATTER: gone,
  nothing to hit or hide behind, terrain_at GONE_GROUND; its debris flying out to the ring,
  debris_ref, counted by Game.debris; the ship's band the shell about the motherships' height,
  flight_ref's space, it and the escorts confined to it), and
  the battle in space (SPACE: each mothership SPACE_HP laser hits at its lower apex from
  destruction, hit_mothership; their raiders still to launch as escorts, ESC_FIRST after the
  calm, one every ESC_EVERY, at most MAX_ESCORTS, swarming about the ship, escort_moves, and
  shooting while seen at ESC_ODDS); a mothership hit there white for MS_FLASH frames, and on odd
  frames from FRANTIC hits left (Game.white). Every mothership destroyed: victory, the ship
  hyperspaced home behind the tally (hyperspace), then a new planetoid (the next colour,
  Game.shift; its humans, Game.new_planet). For testing, on the
  quick disc (World.quick), Z X H loses every human at once (lose_planet_now), Z X L leaves one
  (one_left_now), Z X C skips the level (skip_level_now).
* Raiders spawn from a mothership's lowest point (its green apex, motherships_ref), not
  jittered about its centre; and dock at the nearest present one.
* The motherships drift slowly over the planetoid while attacking (issue #11; the prototype's
  0.015 rad/s), each northwards along a great circle from its station (World.ms_heads), its
  octahedron rebuilt every GROUND_EVERY frames (one a frame: drift); back at their stations each
  level. They cannot be destroyed before the planet is lost (no bombs yet), so a carrier always
  has one to make for.
* Randomness is a xorshift generator (no multiply on the ARM).
* A raider's ground is looked up every third frame (the terrain radius is 0.4 ms on the ARM).
* At most MAX_PARTICLES explosion particles at once.
* Scoring is Acornsoft Planetoid's (the user: "we really are making Planetoid in 3D";
  docs/planetoid-score-popups.md): 500 for a human caught in flight, 500 for one set down,
  250 for one landing safely by itself; each with Planetoid's floating "500" or "250"
  (popups, at most MAX_POPUPS, fixed where they appear, POPUP_FRAMES long).
* The laser stops at terrain found by LASER_SAMPLES exact inside tests along it, then
  LASER_REFINE halvings (the prototype marches in 0.008 R steps); it fires every
  LASER_COOL frames at most (0.24 s, the prototype 0.2 s).

The ship's flight is flight_ref's; the game reads where it is and the ground beneath it,
kills it (the live program then stops flying it), and respawns it; and sets its space (the band
open, the planetoid gone) and its camera's vantage.

Units: directions 1.14; heights in sixteenths of a world unit (A16 a radius, as the
ship's); points and velocities of particles in sixteenths of world units; the generator's
state a 32-bit word.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .render_ref import idiv, m16

S = 8192
A16 = S * 16                     # heights: sixteenths of world units
FRAME_DT = 0.08                  # s: two of the prototype's 25 Hz ticks

MAX_RAIDERS = 8                  # slots: before BUSY_FROM, at most EARLY_RAIDERS about
BUSY_FROM = 9                    # the level from which raiders and foes fill every slot
EARLY_RAIDERS = 6
SEEK_STEP = 0.08 * FRAME_DT      # rad a frame over the surface towards a human (the prototype's
CARRY_STEP = 0.06 * FRAME_DT     # speeds: a level's plan scales them); towards the mothership
PATROL_STEP = 0.04 * FRAME_DT    # while carrying; patrolling
CLIMB = round(0.08 * FRAME_DT * A16)        # A16 a frame, patrolling (unscaled, as the prototype)
CRUISE = round(1.15 * A16)
CLEAR = round(0.08 * A16)        # cruising height above the ground
HOVER = round(0.02 * A16)        # above a human, to take it; a carried human hangs this far below
NEAR_COS28 = round(math.cos(0.08) * (1 << 28))      # within 0.08 rad of its human: descend to it
TAKE_COS28 = round(math.cos(0.012) * (1 << 28))     # within 0.012 rad and HOVER of the height: take it
DOCK2 = round(0.02 * S) ** 2     # world units squared from the dock (the mothership's lowest point): near enough
                                 # to be seen to reach it (0.06 vanished short of it), past a frame's step (0.011)
WANDER_CHANCE = 1 << 32 - 6      # a patrolling raider picks a new heading with chance 1 in 64 a frame
GROUND_EVERY = 3                 # frames between a raider's ground lookups
BOB = [round(0.006 * A16 * math.sin(0.24 * k)) for k in range(26)]  # 3 rad/s, a frame: 0.24 rad

LIVES = 3
EXTRA_LIFE = 10000               # Planetoid's: a life every 10,000 points

# levels (the prototype's levelPlan): phases, in frames
ARRIVE, ATTACK, DEPART, TALLY = 0, 1, 2, 3
BEAMS, SHATTER, SPACE = 4, 5, 6  # the planet lost (the prototype's planetLost, updatePlanetLost)
WON = 7                          # every mothership destroyed: the wreck watched (the prototype's 'won')
WARP_FRAMES = round(2.0 / FRAME_DT)          # warping in or out: 2 s
LAUNCHING = 150.0                # s: over which a level's raiders are launched
FIRST_LAUNCH = 3.0               # s after arriving: the first mothership's first raider
EMPTY_LAUNCH = round(FIRST_LAUNCH / FRAME_DT)   # none about: the soonest due at most this soon (issue #16)
TALLY_PAUSE = round(1.4 / FRAME_DT + 0.5)    # the tally's 1.4 s after its last human (18 frames)
NPLANS = 16                      # levels with their own plan; from the last on, all the same
# The ship's death, as Planetoid's (docs/planetoid-death-and-laser.md): the screen white for
# a frame; the ship, stopped, flashing red and white (FLASH_FRAMES: 1 s); 32 chunky blocks of
# shrapnel bursting from it, mostly up and down, white then red (SHRAP_FRAMES: 1.2 s, red
# from SHRAP_RED: 0.84 s); a pause (2 s); then its return. G_DEAD counts down from DEAD_FRAMES.
# Flown into the terrain, it bursts at once (crash_ship: G_DEAD from SHRAP_START).
FLASH_FRAMES, SHRAP_FRAMES, SHRAP_RED, PAUSE_FRAMES = 12, 15, 10, 25
DEAD_FRAMES = FLASH_FRAMES + SHRAP_FRAMES + PAUSE_FRAMES
SHRAP_START = DEAD_FRAMES - FLASH_FRAMES    # dead at the shrapnel's first frame (its age 0)
NSHRAP = 32
INVULN_FRAMES = 25               # 2 s invulnerable at the start and on its return
RESPAWN_ALT = round(1.25 * A16)  # it returns at max(this, the ground + RESPAWN_CLEAR)
RESPAWN_CLEAR = round(0.1 * A16)
SCATTER_NEAR28 = round(math.cos(0.8) * (1 << 28))   # its return: no raider or foe within 0.8 rad of it
SHIP_HIT2 = round(0.035 * S) ** 2  # a raider this near (world units squared): both destroyed
FALL_ACCEL = round(0.1 * FRAME_DT * FRAME_DT * A16)   # A16 a frame, a frame
FALL_TERMINAL = round(0.06 * FRAME_DT * A16)
SAFE_DROP = round(0.12 * A16)    # a human dropped from higher dies on landing
SCORE_RAIDER = 150
SCORE_CAUGHT = 500             # Planetoid's (the prototype 250)
SCORE_LANDED = 250             # a human landing safely by itself (Planetoid's; the prototype none)
SCORE_DELIVERED = 500
TRACTOR_RANGE = round(0.15 * S)  # the tractor beam: a cone under the ship this deep (world units),
TRACTOR_TAN = round(math.tan(math.radians(30)) * (1 << 14))  # this wide (1.14),
TRACTOR_BASE = round(0.02 * S)   # this wide at its top;
TRACTOR_PULL = round(0.2 * FRAME_DT * S)  # reeling in a frame;
TRACTOR_CAPTURE = round(0.03 * S)  # caught (cargo) this near
CARGO_BELOW = round(0.025 * A16)  # cargo hangs this far below the ship
DELIVER = round(0.06 * A16)      # flown this low with cargo: delivered

KEY_FIRE, KEY_HUD = 64, 128     # the host's keys byte: L, H (after flight_ref's six)
KEY_BOMB = 256                  # a smart bomb (Shift pressed: the host's BOMB, live.s sets it a frame)
KEY_BOTH = 3                    # Z and X held together (flight_ref's left and right): on the quick
                                # disc (World.quick), with H the planet lost, with L one human left,
                                # with C the level skipped
KEY_REVERSE = 32                # C (flight_ref's KEY_REVERSE)
LASER_RANGE = 0.5                # R: the beam's length, straight along the nose
LASER_TILT = math.radians(12)    # the nose's pitch: the beam's, up climbing, down diving (flight_ref.ship_pitch)
LASER_LEN = round(LASER_RANGE * S)
LASER_BIAS = round(math.sin(math.radians(12)) * (1 << 14))   # the beam's downward bias (sine, 1.14)
LASER_COS, LASER_SIN = round(math.cos(LASER_TILT) * (1 << 14)), round(math.sin(LASER_TILT) * (1 << 14))
LASER_COOL = 3                   # frames between shots (0.24 s; the prototype's 0.2 s)
MAX_BEAMS = 4                    # Planetoid's: four beams in flight at once
BEAM_WORDS = 10                  # origin (3, world units), direction (3, 1.14), length, head, tail, live
HEAD_STEP = round(0.125 * S)     # a beam's head races out (Planetoid's 8 pixels a frame at 50 Hz)
TAIL_STEP = HEAD_STEP // 4       # its tail follows at a quarter of that (Planetoid's 2)
LASER_SAMPLES = 12               # points along it tested for terrain; then
LASER_REFINE = 3                 # halvings towards the first inside
LASER_HIT2 = round(0.03 * S) ** 2

MAX_PARTICLES = 48
# Planetoid's sounds (its playsound numbers; the host plays them from Planetoid's tables, with
# its four envelopes: docs/planetoid-sounds.md): each a bit of Game.sounds, set by the frame's
# events, sent as pseudo-lines (objects_ref.sound_lines)
SND_START, SND_HIT, SND_LASER, SND_WARP, SND_FIRE, SND_EXPLODE, SND_SHIP = 0, 3, 4, 6, 8, 10, 12
SND_CAUGHT, SND_LANDED, SND_MUTANT, SND_REWARD, SND_SWARMER = 14, 15, 16, 18, 19
SND_CLUNK = 20                   # not Planetoid's: a mothership's hull hit (host/sound.asm, envelope 5)
# raider fire (the prototype's SHOT, shotOdds; Planetoid's shoot, target_ship)
MAX_SHOTS = 2                    # Planetoid's: two bullets at once
SHOT_WORDS = 7                   # x, y, z, vx, vy, vz (sixteenths of world units; a frame), frames left
SHOT_LIFE = round(3.2 / FRAME_DT)            # 40 frames (Planetoid's 160 at 50 Hz)
SHOT_ARRIVE = round(1.28 / FRAME_DT)         # 16 frames: aimed to arrive in 1.28 s (Planetoid's 64)
assert SHOT_ARRIVE == 16                     # so the distance (world) is the speed in sixteenths a frame
SHOT_ODDS = round(10 / 256 * 50 / 6 * FRAME_DT * (1 << 32))   # Planetoid's 10/256 an AI tick, a frame
SHOT_RANGE = S                   # the ship within 1.0 R (each coordinate, then the distance)
SHOT_RANGE2 = SHOT_RANGE * SHOT_RANGE
SHOT_HIT2 = round(0.025 * S) ** 2
SMART_BOMBS = 3                  # Planetoid's smart bombs: 3 at the start, one more each extra life,
SMART_RANGE = round(0.75 * S)    # each destroying the raiders, foes and mines within 0.75 R of the ship: all
                                 # the range brackets show green (0.5 R along the beam) within 0.5 R above or below
SMART_RANGE2 = SMART_RANGE * SMART_RANGE
BLAST_FRAMES = 2                 # the background white (Planetoid's 2 frames)
MUSIC_FLIGHT, MUSIC_BATTLE = 1, 2       # the music's piece, a byte a frame: none in flight (the user's)
MUSIC_HUSH = 3                          # (the music faded out to silence: the planet lost, issue #18)
NEAR_FAR, NEAR_CLOSE = round(1.5 * S), round(0.5 * S)   # the motherships' throb: from silent to overhead
NEAR_K = round(63 * 65536 / (NEAR_FAR - NEAR_CLOSE))    # (the span to 0-63, 16.16)
NEAR_SMOOTH = [round(63 * q * q * (189 - 2 * q) / 250047) for q in range(64)]   # 63 smoothstep(q / 63)
WHINE_FAR, WHINE_CLOSE = round(1.0 * S), round(0.25 * S)   # a carrier's whine: from silent to beside
WHINE_K = round(63 * 65536 / (WHINE_FAR - WHINE_CLOSE))
WHINE_TOP = round(1.9 * S) - round(0.12 * S)    # a carrier's height's top: a mothership's dock (world units)
WHINE_ALT_K = round(63 * 65536 / (WHINE_TOP - S))
MISS_MIN, MISS_SPAN = round(0.01 * S), round(0.025 * S)    # a bullet's aim: 0.01-0.035 R off the ship
MISS_DIRS = [(round(math.cos(k * math.pi / 8) * (1 << 14)), round(math.sin(k * math.pi / 8) * (1 << 14)))
             for k in range(16)]      # ... in one of 16 directions across its side and up (1.14)
SHOT_NEAR = S // 4               # a step's ends this far from the ship's (a coordinate): no hit
SHOT_FAR = 2 * S                 # a bullet this far out (a coordinate) is gone
SCORE_SHOT = 25                  # Planetoid's: the bullet scores, then the ship dies
SHIP_V_K = round(16 * FRAME_DT * (1 << 14))  # the ship's speed (2^-16 rad/s) x height (world) >> 16, x this
                                 # >> 14: its velocity, sixteenths of world units a frame
# Planetoid's other enemies (the prototype's FOE, MINE, BAITER; docs/progression.md)
MAX_FOES = 24                    # bombers, pods, swarmers and baiters (the cap: docs/decisions.md);
EARLY_FOES = 16                  # before BUSY_FROM, the first 16 slots only
NSEEN = MAX_RAIDERS + MAX_FOES   # Game.seen: the raiders', then the foes'
FREE_FOE, BOMBER, POD, SWARMER, BAITER = 0, 1, 2, 3, 4
FOE_WORDS = 15                   # kind, d (3), h (3), alt, base, ph, ph2, ground, a, b, c
FOE_AT = dict(KIND=0, D=1, H=4, ALT=7, BASE=8, PH=9, PH2=10, GROUND=11, A=12, B=13, C=14)
# (a, b, c: a swarmer's coming; a baiter's flank angle, its sweep (-1, 0, 1), frames to its
# next sweep; and its near flag in base, which a baiter does not use)
FOE_SCORES = {BOMBER: 250, POD: 1000, SWARMER: 250, BAITER: 150}   # Planetoid's
FOE_SPEEDS = {BOMBER: 0.05, POD: 0.03, SWARMER: 0.22}              # rad/s, scaled by the level's
TURN16 = 65536                   # angles: 16-bit turns
SINES = [round(math.sin(2 * math.pi * k / 1024) * (1 << 14)) for k in range(1024)]
FOE_CLEAR = round(0.03 * A16)    # a foe stays this far above the ground
FOE_LOW, FOE_SPAN = round(1.15 * A16), round(0.2 * A16)      # a bomber's (swarmer's, baiter's) height
POD_LOW, POD_SPAN = round(1.35 * A16), round(0.15 * A16)     # a pod's
BOMB_AMP = round(0.08 * A16)     # a bomber's sine: 0.08 R at 0.8 rad/s
BOMB_PH = round(0.8 * FRAME_DT * TURN16 / (2 * math.pi))
SWARM_AMP = round(0.03 * A16)    # a swarmer's: about the ship's height, 0.03 R at 3 rad/s,
SWARM_PH = round(3.0 * FRAME_DT * TURN16 / (2 * math.pi))
SWARM_CLIMB = round(0.15 * FRAME_DT * A16)   # climbing at most 0.15 R/s
SWARM_NEAR28 = round(math.cos(0.03) * (1 << 28))   # rushing until 0.03 rad from the ship,
SWARM_TURN28 = round(math.cos(0.25) * (1 << 28))   # then on to 0.25 rad before turning back
POD_SWARM_MIN, POD_SWARM_MASK = 5, 7               # a pod's swarmers: 5 + 0-7 (Planetoid's)
SWARM_CONE = round(math.radians(40) / (2 * math.pi) * 65536)   # sprayed away from the ship, within 40 degrees
                                                   # either way of straight away (issue #6)
MAX_MINES = 64
MINE_WORDS = 4                   # x, y, z (world units), frames left
MINE_LIFE = round(12 / FRAME_DT)             # a mine's life at level 3 (its first), and
MINE_LIFE_MORE = round(6 / FRAME_DT)         # this much longer each level after (Plan.mine_life)
MINE_ODDS = round(60 / 256 * 50 / 6 * FRAME_DT * (1 << 32))   # Planetoid's: 60/256 a tick
SWARM_ODDS = round(30 / 256 * 50 / 6 * FRAME_DT * (1 << 32))      # Planetoid's: 30/256 a tick
BAIT_ODDS = round(15 / 256 * 50 / 6 * FRAME_DT * (1 << 32))       # on station
SWEEP_ODDS = round(40 / 256 * 50 / 6 * FRAME_DT * (1 << 32))      # sweeping
SWARM_SND_ODDS = round(15 / 256 * 50 / 6 * FRAME_DT * (1 << 32))  # Planetoid's swarmer sound
MAX_BAITERS = 3
BAIT_FROM = round(180 / FRAME_DT)            # frames into a level (2250: 3 minutes)
BAIT_EVERY = round(10 / FRAME_DT)            # one every 10 s
BAIT_ALT = round((1.9 - 0.1) * A16)          # launched from below a mothership's centre
BAIT_BEHIND = (round(math.cos(0.8) * (1 << 14)), round(math.sin(0.8) * (1 << 14)))  # (none: 0.8 rad behind)
BAIT_FLANK = round(0.95 * TURN16 / (2 * math.pi))           # its station: this far off the heading,
BAIT_RANGE = round(0.2 * TURN16 / (2 * math.pi))            # this far from the ship,
BAIT_WOB = round(0.02 * TURN16 / (2 * math.pi))             # give or take this, at 1.3 rad/s
BAIT_WOB_PH = round(1.3 * FRAME_DT * TURN16 / (2 * math.pi))
BAIT_DZ = round(0.012 * A16)                                # the beam's height, give or take this,
BAIT_DZ_PH = round(2.0 * FRAME_DT * TURN16 / (2 * math.pi))  # at 2 rad/s
BAIT_CLIMB = round(0.2 * FRAME_DT * A16)                    # climbing at most 0.2 R/s
BAIT_SWEEP = round(0.5 * FRAME_DT * TURN16 / (2 * math.pi))  # sweeping at 0.5 rad/s
BAIT_HOLD = (round(4 / FRAME_DT), round(7 / FRAME_DT))      # 4-7 s between sweeps
BAIT_NEAR = round(0.05 * (1 << 14))                         # on station: within 0.05 rad (1.14)
BAIT_CATCH = round(0.2 * FRAME_DT * (1 << 14))              # its most a frame: the ship's speed + 0.2 rad/s
BAIT_SETTLE = round((1 - math.exp(-FRAME_DT / 1.5)) * 32768)  # settling, time constant 1.5 s (0.15)
SPEED_K14 = round(FRAME_DT * (1 << 14) / 65536 * (1 << 14))  # the ship's speed (2^-16 rad/s) -> 1.14 rad a frame
BAIT_KEEP28 = round(math.cos(0.12) * (1 << 28))             # never nearer than 0.12 rad
BAIT_KEEP = (round(math.cos(0.12) * (1 << 14)), round(math.sin(0.12) * (1 << 14)))
BAIT_REACH = S                   # the beam's height looked up at most 1 R along it
MAX_POPUPS = 3                   # Planetoid's: three slots (shared there with bullets)
POPUP_WORDS = 5                  # x, y, z (world units), kind, frames left
POPUP_FRAMES = 40                # 3.2 s: Planetoid's 160 frames at 50 Hz
POPUP_UP = round(0.03 * S)       # above the human (Planetoid's: 8 units)
P250, P500 = 0, 1
RED, GREEN_C, YELLOW, BLUE, MAGENTA, CYAN, WHITE = 1, 2, 3, 4, 5, 6, 7
BLACK = 0
SHIP_COLOUR, METAL = 14, 15      # logical colours the host sets each frame (palette_lines):
                                 # the ship's hull, and the shrapnel (Planetoid's PALX_METAL)
TERRAIN = 13                     # the terrain's logical colour: the level's land colour
LAND_COLOURS = (RED, GREEN_C, YELLOW, CYAN, MAGENTA, BLUE, WHITE)   # every 4 levels the next
FLASH = 12                       # the laser's: the host steps it through Planetoid's FlashPal
SHIP_BURST = ((WHITE, YELLOW, MAGENTA, RED), 30, round(0.2 * FRAME_DT * A16))
RAIDER_BURST = ((GREEN_C, YELLOW, WHITE), 16, round(0.12 * FRAME_DT * A16))
HUMAN_BURST = ((YELLOW, MAGENTA), 6, round(0.04 * FRAME_DT * A16))
DELIVERY_BURST = ((YELLOW, GREEN_C), 8, round(0.05 * FRAME_DT * A16))
WARP_BURST = ((YELLOW, GREEN_C, WHITE), 16, round(0.25 * FRAME_DT * A16))   # a mothership warping
POD_BURST = ((RED, MAGENTA, WHITE), 16, round(0.12 * FRAME_DT * A16))      # the prototype's killFoe
FOE_BURST = ((GREEN_C, YELLOW, WHITE), 16, round(0.12 * FRAME_DT * A16))
MS_HIT_BURST = ((WHITE, YELLOW, MAGENTA, RED), 20, round(0.12 * FRAME_DT * A16))  # a mothership hit at its apex,
MS_DEATH_BURST = ((MAGENTA, CYAN, WHITE, YELLOW), MAX_PARTICLES, round(0.3 * FRAME_DT * A16))  # destroyed
# (the prototype's six colours, MAGENTA, BLUE, CYAN, RED, WHITE, YELLOW, and 80 particles: a burst holds
# four here, and the frame MAX_PARTICLES)
HULL_BURST = ((BLUE, WHITE), 4, round(0.03 * FRAME_DT * A16))      # its hull hit elsewhere: a spark
HULL2 = round(0.12 * S) ** 2     # inside the octahedron: |q . a| summed over its axes (MS_HALF long) <= this
SHIP_HULL = round(0.12 * S) * round(0.15 * S)   # the ship flown into one: within 0.03 R of its hull (issue #3)
HULL_NEAR = round(0.2 * S)       # (each coordinate of the ship's offset from its centre within this first)

# The planet lost (docs/progression.md, the prototype's SPACE, planetLost, updatePlanetLost, drawBeams,
# hitMothership, ESCORT): the beams (BEAM_FRAMES: the motherships warped to stations ahead of the ship,
# firing from CLOSE_IN, the landscape flashing, the camera tilting up to them), the break-up (SHATTER:
# the terrain gone, its debris flying out to the ring: debris_ref), then the battle in space (SPACE)
CLOSE_IN = round(3.0 / FRAME_DT)             # 38 frames, the motherships holding at their stations
                                             # while the music fades (about 1 s) and 2 s of silence
                                             # (issue #18: MUSIC_HUSH); then the beams fire
BEAM_FRAMES = CLOSE_IN + 48                  # firing 3.8 s (48 frames), then the break-up
SHATTER_FRAMES = 38                          # 3 s (37.5), then the battle in space
STATION_C, STATION_S = round(math.cos(0.7) * (1 << 14)), round(math.sin(0.7) * (1 << 14))  # 0.7 rad ahead,
# (0.35 apart; four across the three's width)
STATION_SPREAD = [[round((i - (n - 1) / 2) * min(0.35, 0.7 / max(n - 1, 1)) * (1 << 14)) for i in range(4)] for n in range(5)]
VANTAGE_EASE = round((1 - math.exp(-FRAME_DT / 0.6)) * 65536)   # the vantage's weight eased, time constant 0.6 s
MUTANT_EVERY = 8                             # Planetoid's mutant sound (16) for the beams, every 0.64 s
BEAM_SPIN = round(2.0 * FRAME_DT * 65536 / (2 * math.pi))   # the beams' four lines turn at 2 rad/s
BEAM_OFF = round(0.012 / 0.12 * (1 << 14))   # 0.012 R about the radial: of the middle's half-diagonal
GONE_GROUND = S // 2                         # the terrain's radius once gone (the prototype's 0.5 R)
SHOT_FAR_SPACE = 4 * S - 1                   # in space a bullet is gone this far out (16-bit products)
SPACE_HP = 12                                # hits a mothership takes, at its lower apex,
APEX_HIT2 = round(0.05 * S) ** 2             # within 0.05 R of the beam
SCORE_MOTHERSHIP = 2000
# The motherships fight back (issue #5): in space, every 8-10 s each present one sweeps its four
# equatorial apexes' beams round, a menacing quarter turn about its axis: a warning (SWEEP_WARN:
# white on odd frames, the beams' mutant sound), then the turn (SWEEP_TURN frames), its beams lit,
# one opposite pair tilted SWEEP_TILT below its middle and the other above, SWEEP_LEN long; the
# ship within SWEEP_HIT of one (tested SWEEP_SUB times a frame along the turn) destroyed
SWEEP_FIRST, SWEEP_STAGGER = round(8 / FRAME_DT), round(3 / FRAME_DT)   # the first 8 s into the battle, by turn
SWEEP_EVERY = (round(8 / FRAME_DT), round(10 / FRAME_DT))               # then every 8-10 s
SWEEP_WARN, SWEEP_TURN = 12, 13                                          # about 1 s each
SWEEP_SPAN = SWEEP_WARN + SWEEP_TURN
SWEEP_SUB = 4                                                            # (a power of 2: the ARM shifts)
assert MUTANT_EVERY == 8 and SWEEP_SUB == 4                              # (the ARM's tst and asr)
QUARTER = 16384                                                          # a quarter turn, 16-bit turns
SWEEP_LEN = round(0.6 * S)
SWEEP_TILT = math.radians(6)
SWEEP_A10 = round(math.cos(SWEEP_TILT) * (1 << 24) / round(0.12 * S))  # an apex's offset (MS_HALF long) -> 1.14,
SWEEP_U = round(math.sin(SWEEP_TILT) * (1 << 14))                       # >> 10, cos tilt; and its axis's part
SWEEP_HIT2 = round(0.03 * S) ** 2
SWEEP_NEAR = 2 * SWEEP_LEN                                               # (each coordinate within this first)
SWEEP_WORDS = 7                                                          # frames left, the apexes' offsets (2 x 3)
FACE_W = round(round((1 << 14) / math.sqrt(3)) * (1 << 11) / round(0.12 * S))   # offsets summed -> a face's
                                                                         # normal (1.14), >> 11 (FACE_K's, unit axes)
MS_DRIFT = (round(math.cos(0.015 * FRAME_DT * GROUND_EVERY) * (1 << 14)),   # (cos, sin 1.14): a drift's step,
            round(math.sin(0.015 * FRAME_DT * GROUND_EVERY) * (1 << 14)))   # GROUND_EVERY frames at 0.015 rad/s
ESC_CALM = round(12 / FRAME_DT)              # 150 frames of calm before the first escort,
ESC_EVERY = 88                               # one every 7 s (87.5 frames),
MAX_ESCORTS = 4                              # at most four about
ESC_OMEGA = (round(0.25 * FRAME_DT * 65536 / (2 * math.pi)), round(0.7 * FRAME_DT * 65536 / (2 * math.pi)))
ESC_RANGE = (round(0.12 * 65536 / (2 * math.pi)), round(0.25 * 65536 / (2 * math.pi)))   # circling the ship
ESC_DZ = round(0.02 * A16)                   # at the height of its beam there, give or take this
ESC_CATCH = round(0.25 * FRAME_DT * (1 << 14))              # its most a frame: the ship's speed + 0.25 rad/s,
ESC_TOP = round(0.18 * FRAME_DT * (1 << 14))                # but never above 0.18 rad/s: the ship (0.35) catches
                                                            # it easily (issue #4)
ESC_TURN_ODDS = round(1 / 20 * (1 << 32))                   # a new rate (either way) and range, a frame's odds
                                                            # (about every 1.6 s: erratic, issue #4)
ESC_SETTLE = round((1 - math.exp(-FRAME_DT / 0.8)) * 32768)  # settling, time constant 0.8 s
ESC_KEEP28 = round(math.cos(0.1) * (1 << 28))               # never nearer than 0.1 rad
ESC_KEEP = (round(math.cos(0.1) * (1 << 14)), round(math.sin(0.1) * (1 << 14)))
ESC_CLIMB = round(0.2 * FRAME_DT * A16)      # climbing at most 0.2 R/s
ESC_ODDS = round(8 / 256 * 50 / 6 * FRAME_DT * (1 << 32))    # shooting while seen, at any level
DESTROY_FRAMES = round(4 / FRAME_DT)         # "DESTROY THE MOTHERSHIPS" for the first 4 s of the battle
TRACTOR_EDGE = round(0.005 * A16)            # "TRACTOR FIELD" within this of the shell's edges
MS_FLASH = round(0.16 / FRAME_DT)            # a mothership white for 2 frames when hit at its apex
FRANTIC = 3                                  # and on odd frames from this many hits left
WON_FRAMES = 38                              # the wreck watched 3 s (37.5 frames), then the tally
ESCORT_BURST = RAIDER_BURST                  # the escorts blown up as the last mothership goes (no score)
# A destroyed mothership's wreck (the prototype's WRECK, wreckMothership): its octahedron's 12 edges
# (motherships_ref.EDGES: 8 yellow, then 4 green), each flying out from its centre at its own speed
# and tumbling about its own axis at its own rate, gone after WRECK_FRAMES
WRECK_FRAMES = 44                            # 3.5 s (43.75 frames): Game.wreck, its age + 1, at most this
WRECK_SPEED = (round(0.03 * FRAME_DT * A16), round(0.08 * FRAME_DT * A16))      # sixteenths a frame
WRECK_SPIN = (round(1.0 * FRAME_DT * 65536 / (2 * math.pi)), round(3.0 * FRAME_DT * 65536 / (2 * math.pi)))
WRECK_WORDS = 16                             # a segment: its middle (3, sixteenths of world units), its
                                             # velocity (3, sixteenths a frame), its half about its axis
                                             # a + p cos + q sin (9, world units), its spin (16-bit turns
                                             # a frame, signed)
WRECK_EDGES = 12
WRECK_OUT = round((1 << 25) / (math.sqrt(2) * round(0.12 * S)))   # an edge's way out, the sum of its ends'
                                             # offsets from the centre (sqrt 2 MS_HALF long): x this >> 11, unit
WRECK_AXES = [tuple(round(c * (1 << 14)) for c in (math.sqrt(1 - z * z) * math.cos(2.399963 * k),
                                                   math.sqrt(1 - z * z) * math.sin(2.399963 * k), z))
              for k, z in ((k, 1 - (2 * k + 1) / 64) for k in range(64))]   # 64 axes over the sphere (Fibonacci's)

# raider states
FREE, SEEK, ABDUCT, PATROL, ESCORT = 0, 1, 2, 3, 4
# (an escort's wander is 0, its rate omega about the ship (16-bit turns, a frame) and its range (turns); its
# target its height's offset, dz)
# human states: on the ground where they started (drawn from humans_ref's fixed tables),
# carried, lost, falling, on the ground somewhere else, held by the tractor beam, the ship's
# cargo (all but the first drawn as moving objects)
GROUND, CARRIED, LOST, FALLING, MOVED, TRACTOR, CARGO = 0, 1, 2, 3, 4, 5, 6


def step_consts(step: float) -> tuple[int, int, int]:
    """(cos 1.14, sin 1.14, cos 2.28) of a step angle."""
    return round(math.cos(step) * (1 << 14)), round(math.sin(step) * (1 << 14)), round(math.cos(step) * (1 << 28))


@dataclass
class Raider:
    state: int = FREE
    d: tuple = (0, 0, 0)        # 1.14 unit
    alt: int = 0                # A16
    target: int = -1            # the human it seeks
    carrying: int = -1          # the human it carries
    phase: int = 0              # frames, for the bob
    ground: int = 0             # A16, the terrain beneath it (looked up every GROUND_EVERY frames)
    wander: tuple = (0, 0, 0)   # patrolling: where it drifts towards (0: none yet); an escort's 0,
                                # omega, range


@dataclass
class Game:
    rng: int
    frame: int = 0
    frame3: int = 0             # the frame, modulo GROUND_EVERY
    lost: int = 0
    score: int = 0
    dead: int = 0               # frames until the ship returns (0: alive, or no lives left)
    invuln: int = INVULN_FRAMES
    lives: int = LIVES
    shown: int = 1              # the ship drawn this frame (it blinks while invulnerable)
    cool: int = 0               # frames until the laser may fire again
    spawn: list = field(default_factory=list)       # frames to each mothership's next raider
    humans: list = field(default_factory=list)      # each human's state
    hd: list = field(default_factory=list)          # each human's direction (1.14)
    hr: list = field(default_factory=list)          # its height (A16)
    hv: list = field(default_factory=list)          # falling: its speed (A16 a frame)
    hdrop: list = field(default_factory=list)       # falling: the height it fell from
    hk: list = field(default_factory=list)          # in the tractor beam: its offset in the ship's
                                                    # frame (forward, side, up; world units)
    cargo: int = -1                                 # the human the ship carries
    saved: int = 0
    hud: int = 1                                    # the scanner and HUD shown (H toggles)
    prev_keys: int = 0
    raiders: list = field(default_factory=list)
    particles: list = field(default_factory=list)   # [x, y, z, vx, vy, vz, life, colour]
    popups: list = field(default_factory=list)      # [x, y, z, kind, frames left]
    sounds: int = 0                                 # the frame's sounds (a bit each: SND_*)
    shrap_at: tuple = (0, 0, 0)                     # where the ship died (world units)
    shrap: list = field(default_factory=list)       # each block's [vx, vy]: 1/64 px a frame
    beams: list = field(default_factory=list)       # the laser's, in flight (BEAM_WORDS each)
    level: int = 0
    phase: int = ARRIVE
    phase_t: int = 0                                # frames into the phase
    next_life: int = EXTRA_LIFE                     # the score that earns the next life
    bombs: int = SMART_BOMBS                        # smart bombs left
    blast: int = 0                                  # a smart bomb's flash: frames left
    near: int = 0                                   # the nearest mothership's closeness (0-63)
    whine: int = 0                                  # the nearest carrier's closeness (0-63),
    whine_alt: int = 0                              # its height (0 at 1 R, 63 at a dock),
    whine_pan: int = 0                              # its side (0 left, 3 ahead or behind, 6 right)
    men: int = 0                                    # the tally: the humans to count,
    tallied: int = 0                                # those counted,
    bonus: int = 0                                  # the bonus each
    left: list = field(default_factory=list)        # each mothership's raiders still to launch
    present: list = field(default_factory=list)     # each mothership here (1) or not (0)
    seen: list = field(default_factory=list)        # each raider, then foe, drawn last frame (1) or not (0)
    shots: list = field(default_factory=list)       # [x, y, z, vx, vy, vz, frames left] (SHOT_WORDS)
    ship_at: tuple = (0, 0, 0)                      # where the ship was last frame (world units)
    foes: list = field(default_factory=list)        # FOE_WORDS each (FOE_AT)
    mines: list = field(default_factory=list)       # [x, y, z, frames left] (MINE_WORDS)
    level_t: int = 0                                # frames into the level
    bait_t: int = 0                                 # frames to the next baiter
    gone: int = 0                                   # the planetoid gone (the break-up on): 1
    shift: int = 0                                  # the colours shifted on (a planetoid won back)
    new_planet: int = 0                             # a new planetoid (its humans) at the next level
    debris: int = 0                                 # frames since the break-up + 1 (0: no debris)
    ms_d: list = field(default_factory=list)        # each mothership's direction (1.14),
    ms_dock: list = field(default_factory=list)     # its dock (its lower apex, world units),
    ms_dockh: list = field(default_factory=list)    # the dock's height (A16),
    ms_centre: list = field(default_factory=list)   # its centre (world units),
    ms_geom: list = field(default_factory=list)     # its octahedron (motherships_ref.geom_words),
    ms_h: list = field(default_factory=list)        # its drift's heading (1.14, across ms_d),
    hp: list = field(default_factory=list)          # its hits left (in space),
    foot: list = field(default_factory=list)        # the terrain's radius beneath it (its beam's foot),
    flash: list = field(default_factory=list)       # frames it stays white, hit (counting down in space),
    white: list = field(default_factory=list)       # drawn white this frame (1) or not (0)
    wreck: list = field(default_factory=list)       # its wreck's age + 1 (0: none), destroyed,
    sweep: list = field(default_factory=list)       # its sweep (SWEEP_WORDS: frames left, the apexes' offsets),
    wsegs: list = field(default_factory=list)       # and the wreck's segments (WRECK_EDGES each, in
                                                    # turn: WRECK_WORDS each)


def xorshift(x: int) -> int:
    x ^= (x << 13) & 0xFFFFFFFF
    x ^= x >> 17
    x ^= (x << 5) & 0xFFFFFFFF
    return x


def rand(g: Game) -> int:
    g.rng = xorshift(g.rng)
    return g.rng


def rand_range(g: Game, lo: int, hi: int) -> int:
    """lo + (the next number's top 15 bits) * (hi - lo) >> 15."""
    return lo + (m16(rand(g) >> 17, hi - lo) >> 15)


def dot28(a, b) -> int:
    return m16(a[0], b[0]) + m16(a[1], b[1]) + m16(a[2], b[2])


def renormalise(v) -> tuple:
    """One Newton step towards unit length: v (3 - |v|^2) / 2, for a vector already near it."""
    f = (3 * (1 << 28) - dot28(v, v)) >> 15
    return tuple(m16(c, f) >> 14 for c in v)


def towards(d, t, step: tuple) -> tuple:
    """d moved towards t along their great circle by the step (step_consts), or to t if
    nearer than that: their cosine above the step's, or t's part across d (w) no longer than
    the step's sine (which the cosine misses for small steps: the directions are a little
    short of unit length, and a step past t would be followed by one back, for ever)."""
    cos14, sin14, cos28 = step
    c28 = dot28(d, t)
    if c28 >= cos28:
        return tuple(t)
    c = c28 >> 14
    w = [tk - (m16(c, dk) >> 14) for tk, dk in zip(t, d)]
    n = isqrt(dot28(w, w))
    if n == 0:
        return tuple(d)
    if n <= sin14:
        return tuple(t)
    wu = [idiv(wk << 14, n, 15) for wk in w]
    return renormalise([(m16(dk, cos14) + m16(wk, sin14)) >> 14 for dk, wk in zip(d, wu)])


def isqrt(n: int) -> int:
    return math.isqrt(max(0, n))


@dataclass
class Plan:
    """A level's plan (the prototype's levelPlan), in frames and step constants."""
    ships: int                  # motherships
    interval: int               # frames between a mothership's launches
    left: list                  # each mothership's complement (0: not in this level)
    first: list                 # frames from arriving to each one's first launch
    seek: tuple                 # step_consts: seeking,
    carry: tuple                # carrying,
    patrol: tuple               # patrolling
    climb: int                  # A16 a frame, seeking (patrolling: CLIMB, as the prototype)
    carry_climb: int
    shoot: int = 0              # its raiders shoot (1) or not
    shot_speed: int = 0         # the bullets' least speed, sixteenths of world units a frame
    bombers: int = 0            # launched at the attack's start, from the motherships in turn
    pods: int = 0
    bomb_step: tuple = (1 << 14, 0)     # (cos, sin) 1.14 of a frame's step along: bombers',
    pod_step: tuple = (1 << 14, 0)      # pods',
    swarm_step: tuple = (1 << 14, 0)    # swarmers'
    mine_life: int = MINE_LIFE          # frames a mine hangs


QUICK_LAUNCHING = 30.0           # s: the quick levels' (a raider a mothership)


def level_plan(n: int, nships: int, quick: bool = False) -> Plan:
    """Level n's plan: motherships min(nships, 1 at level 1, 2 to level 4, 3 to level 8, then 4);
    raiders 8 + 2 (n - 1) shared among them, launched over LAUNCHING (each mothership's
    first FIRST_LAUNCH after arriving, staggered by an interval over the motherships); the
    raiders' speeds min(1.2, 0.5 + 0.1 (n - 1)) of the prototype's (the bombers', pods' and
    swarmers' too); from level 2 they shoot, the bullets (any foe's too) at least 0.12 +
    0.03 (n - 2) R/s; bombers min(5, n - 1) from level 3, one more a level from 9 to 10, pods min(3, n - 3) from level 4.
    quick (for trying the levels out): a raider a mothership, launched over QUICK_LAUNCHING."""
    ships = min(nships, 1 if n == 1 else 2 if n <= 4 else 3 if n <= 8 else 4)
    raiders = ships if quick else 8 + 2 * (n - 1)
    per_ship = -(-raiders // ships)
    interval = (QUICK_LAUNCHING if quick else LAUNCHING) / per_ship
    speed = min(1.2, 0.5 + 0.1 * (n - 1))
    left = [raiders // ships + (1 if i < raiders % ships else 0) if i < ships else 0 for i in range(nships)]
    first = [round((FIRST_LAUNCH + i * interval / ships) / FRAME_DT) if i < ships else 0 for i in range(nships)]
    return Plan(ships, round(interval / FRAME_DT), left, first, step_consts(SEEK_STEP * speed),
                step_consts(CARRY_STEP * speed), step_consts(PATROL_STEP * speed),
                round(0.08 * speed * FRAME_DT * A16), round(0.035 * speed * FRAME_DT * A16),
                int(n >= 2), round((0.12 + 0.03 * (n - 2)) * S * FRAME_DT * 16),
                (min(5, n - 1) if n <= 8 else min(10, n - 3)) if n >= 3 else 0, min(3, n - 3) if n >= 4 else 0,
                *(along_consts(FOE_SPEEDS[k] * speed * FRAME_DT) for k in (BOMBER, POD, SWARMER)),
                MINE_LIFE + MINE_LIFE_MORE * max(0, n - 3))


def along_consts(step: float) -> tuple[int, int]:
    """(cos 1.14, sin 1.14) of a step angle."""
    return round(math.cos(step) * (1 << 14)), round(math.sin(step) * (1 << 14))


def level_plans(nships: int, quick: bool = False) -> list[Plan]:
    """Levels 1 to NPLANS' plans (from NPLANS on, the last)."""
    return [level_plan(n, nships, quick) for n in range(1, NPLANS + 1)]


def plan_of(world: "World", level: int) -> Plan:
    return world.plans[min(max(level, 1), NPLANS) - 1]


def land_colour(level: int, shift: int = 0) -> int:
    """The planetoid's colour at a level: the next of LAND_COLOURS every 4 levels, and one on for
    each planetoid won back (shift: Game.shift, the prototype's colourShift)."""
    return LAND_COLOURS[(((level - 1) >> 2) + shift) % len(LAND_COLOURS)]


COMPLEMENT = {RED: CYAN, GREEN_C: MAGENTA, YELLOW: BLUE, CYAN: RED, MAGENTA: GREEN_C, BLUE: YELLOW,
              WHITE: MAGENTA}           # the beams' colour on each land colour (the prototype's)


@dataclass
class World:
    """What the game's frame needs and does not change: the humans, the motherships' directions
    (1.14), docks (their lowest points, world) and centres (world), the terrain radius (a
    function of a 1.14 direction, world units), the levels' plans."""
    humans: list                # humans_ref.Human
    ms_dirs: list
    ms_docks: list
    radius: object
    rad: object = None          # the radial index (radial_ref), for inside_terrain
    ms_centres: list = None
    plans: list = None          # level_plans
    ms_geom: list = None        # each mothership's octahedron (motherships_ref.geom_words)
    quick: bool = False         # the quick levels (play-quick-aes.adl): and the planet-lost key
    ms_heads: list = None       # each mothership's drift's first heading (1.14): north across its direction

    def __post_init__(self):
        if self.ms_centres is None:
            from .motherships_ref import MS_RADIUS
            self.ms_centres = [tuple(m16(c, MS_RADIUS) >> 14 for c in d) for d in self.ms_dirs]
        if self.plans is None:
            self.plans = level_plans(len(self.ms_dirs))
        if self.ms_geom is None:
            from . import motherships_ref as MS
            self.ms_geom = [MS.geom_words(MS.build_int(d)) for d in self.ms_dirs]
        if self.ms_heads is None:
            self.ms_heads = [drift_head(d) for d in self.ms_dirs]


def drift_head(d) -> tuple:
    """A mothership's drift's first heading at d (1.14): north (z) across d, unit, 1.14 (the
    prototype's: about d x z); x across d at a pole."""
    v = [c / (1 << 14) for c in d]
    n = math.sqrt(sum(c * c for c in v))
    v = [c / n for c in v]
    up = [0.0, 0.0, 1.0] if abs(v[2]) < 0.99 else [1.0, 0.0, 0.0]
    k = sum(a * b for a, b in zip(up, v))
    h = [a - k * b for a, b in zip(up, v)]
    m = math.sqrt(sum(c * c for c in h))
    return tuple(round(c / m * (1 << 14)) for c in h)


def new_game(world: World, seed: int = 0x2545F491) -> Game:
    n = len(world.humans)
    g = Game(rng=seed, humans=[GROUND] * n, hd=[tuple(h.d) for h in world.humans],
             hr=[h.r * 16 for h in world.humans], hv=[0] * n, hdrop=[0] * n, hk=[(0, 0, 0)] * n,
             raiders=[Raider() for _ in range(MAX_RAIDERS)],
             particles=[[0] * 8 for _ in range(MAX_PARTICLES)],
             popups=[[0] * POPUP_WORDS for _ in range(MAX_POPUPS)],
             shrap=[[0, 0] for _ in range(NSHRAP)], beams=[[0] * BEAM_WORDS for _ in range(MAX_BEAMS)],
             spawn=[0] * len(world.ms_dirs), left=[0] * len(world.ms_dirs), present=[0] * len(world.ms_dirs),
             seen=[0] * NSEEN, shots=[[0] * SHOT_WORDS for _ in range(MAX_SHOTS)],
             foes=[[0] * FOE_WORDS for _ in range(MAX_FOES)], mines=[[0] * MINE_WORDS for _ in range(MAX_MINES)],
             hp=[0] * len(world.ms_dirs), foot=[0] * len(world.ms_dirs), flash=[0] * len(world.ms_dirs),
             white=[0] * len(world.ms_dirs), wreck=[0] * len(world.ms_dirs),
             sweep=[[0] * SWEEP_WORDS for _ in world.ms_dirs],
             wsegs=[[0] * WRECK_WORDS for _ in range(WRECK_EDGES * len(world.ms_dirs))])
    start_level(g, world, 1)
    return g


def stations_home(g: Game, world: World) -> None:
    """The motherships at the world's fixed stations (each level's start)."""
    g.ms_d = [tuple(d) for d in world.ms_dirs]
    g.ms_dock = [tuple(k) for k in world.ms_docks]
    g.ms_dockh = [isqrt(dot28(k, k)) * 16 for k in world.ms_docks]
    g.ms_centre = [tuple(c) for c in world.ms_centres]
    g.ms_geom = [list(w) for w in world.ms_geom]
    g.ms_h = [tuple(h) for h in world.ms_heads]


def terrain_at(g: Game, world: World, d) -> int:
    """The terrain's radius in direction d (1.14), world units: GONE_GROUND once it is gone (the
    prototype's terrainR)."""
    return GONE_GROUND if g.gone else world.radius(d)


def inside(g: Game, world: World, x) -> bool:
    """inside_terrain, but nothing is inside a planetoid gone."""
    return not g.gone and inside_terrain(world, x)


def start_level(g: Game, world: World, n: int) -> None:
    """Level n begins (the prototype's startLevel): its plan's motherships arriving, their
    complements and first launches; every 4th level (5, 9, ...) the humans restored, all on
    the ground where they started (the ship's cargo too)."""
    g.level = n
    plan = plan_of(world, n)
    stations_home(g, world)
    if g.new_planet or n > 1 and (n - 1) % 4 == 0:
        g.new_planet = 0
        for i, h in enumerate(world.humans):
            g.humans[i], g.hd[i], g.hr[i] = GROUND, tuple(h.d), h.r * 16
            g.hv[i] = g.hdrop[i] = 0
            g.hk[i] = (0, 0, 0)
        g.cargo = -1
    for m in range(len(world.ms_dirs)):
        g.left[m], g.spawn[m], g.present[m] = plan.left[m], plan.first[m], 0
    g.phase, g.phase_t, g.level_t = ARRIVE, 0, 0


def drift(g: Game, m: int) -> None:
    """Mothership m a step along its drift's great circle (MS_DRIFT: GROUND_EVERY frames' at
    0.015 rad/s, issue #11; along, as a foe's), rebuilt there (place_ship)."""
    rec = [0, *g.ms_d[m], *g.ms_h[m]]
    along(rec, MS_DRIFT)
    g.ms_h[m] = tuple(rec[4:7])
    place_ship(g, m, tuple(rec[1:4]))


def warp(g: Game, world: World, m: int) -> None:
    """Mothership m warps in or out: a burst at its centre, Planetoid's warp sound."""
    g.sounds |= 1 << SND_WARP
    explode(g, [c * 16 for c in g.ms_centre[m]], *WARP_BURST)


def level_frame(g: Game, world: World, ship=None) -> None:
    """The level's phase (but the tally's): arriving, its motherships appearing at its end;
    attacking (its start: the bombers and pods launched from the motherships in turn), each
    launching its raiders (the prototype's updateMotherships), until all are launched and no
    raider, bomber, pod or swarmer is about; departing, the motherships gone at its start;
    then the tally. The level's frames counted."""
    plan = plan_of(world, g.level)
    g.level_t += 1
    if g.phase == ARRIVE:
        g.phase_t += 1
        if g.phase_t >= WARP_FRAMES:
            g.phase, g.phase_t, g.bait_t = ATTACK, 0, 0
            for m in range(plan.ships):
                g.present[m] = 1
                warp(g, world, m)
            for m in range(plan.ships):
                for _ in range(m, plan.bombers, plan.ships):
                    launch_foe(g, BOMBER, g.ms_d[m])
                for _ in range(m, plan.pods, plan.ships):
                    launch_foe(g, POD, g.ms_d[m])
    elif g.phase == ATTACK:
        for m in range(g.frame3, len(g.present), GROUND_EVERY):
            if g.present[m]:
                drift(g, m)
        due = [m for m in range(len(world.ms_dirs)) if g.left[m] > 0]
        if alive(g) == 0 and due:                   # none about: the soonest due (the first of
            m = min(due, key=lambda k: g.spawn[k])  # them) within EMPTY_LAUNCH (issue #16)
            g.spawn[m] = min(g.spawn[m], EMPTY_LAUNCH)
        for m in range(len(world.ms_dirs)):
            if g.left[m] <= 0:
                continue
            g.spawn[m] -= 1
            if g.spawn[m] <= 0 and alive(g) < (MAX_RAIDERS if g.level >= BUSY_FROM else EARLY_RAIDERS):
                spawn(g, world, m)
                g.left[m] -= 1
                g.spawn[m] = plan.interval
        if not any(g.left) and alive(g) == 0 and not any(BOMBER <= f[0] <= SWARMER for f in g.foes):
            g.phase, g.phase_t = DEPART, 0
            for m in range(len(world.ms_dirs)):
                if g.present[m]:
                    g.present[m] = 0
                    warp(g, world, m)
        elif all(st == LOST for st in g.humans):
            planet_lost(g, world, ship)
    elif g.phase == DEPART:
        g.phase_t += 1
        if g.phase_t >= WARP_FRAMES:
            start_tally(g, world, ship)
    elif g.phase >= BEAMS:
        planet_lost_frame(g, world, ship)


def start_tally(g: Game, world: World | None = None, ship=None) -> None:
    """Planetoid's tally (done_level) begins, on a clean slate (level_reset): the humans not lost to
    count (those just set down among them), the bonus each (100 a level, 500 from level 5)."""
    g.phase, g.phase_t = TALLY, 0
    level_reset(g, world, ship)
    g.men = sum(1 for st in g.humans if st != LOST)
    g.tallied = 0
    g.bonus = min(g.level, 5) * 100


def level_reset(g: Game, world: World | None, ship) -> None:
    """Between levels, a clean slate (the prototype's levelReset; docs/decisions.md, "a clean slate
    between levels"): each human carried, falling, in the tractor beam or aboard set down on the
    ground where it is (carried: beneath its raider; aboard: beneath the ship), on the ground
    elsewhere (MOVED: safe, counted in the tally); no cargo; everything in flight gone (the raiders,
    foes, bullets, mines, the laser's beams, particles, popups, the debris and the wrecks), the
    laser's cooldown, the seen flags, the motherships' hits, flashes and whites; a death in progress
    cut to its last frame (its shrapnel and pause skipped: the ship returns as the next level begins)."""
    for r in g.raiders:
        if r.state != FREE and r.carrying >= 0:
            g.hd[r.carrying] = tuple(r.d)
        r.state, r.target, r.carrying = FREE, -1, -1
    for i, st in enumerate(g.humans):
        if st not in (CARRIED, FALLING, TRACTOR, CARGO):
            continue
        if st == CARGO and ship is not None:
            g.hd[i] = tuple(c >> 14 for c in ship.u)
        g.humans[i] = MOVED
        g.hr[i] = (terrain_at(g, world, g.hd[i]) if world is not None else g.hr[i] >> 4) * 16
        g.hv[i] = g.hdrop[i] = 0
        g.hk[i] = (0, 0, 0)
    g.cargo = -1
    for rows, n in ((g.beams, BEAM_WORDS), (g.particles, PARTICLE_WORDS), (g.popups, POPUP_WORDS),
                    (g.shots, SHOT_WORDS), (g.foes, FOE_WORDS), (g.mines, MINE_WORDS), (g.wsegs, WRECK_WORDS)):
        for row in rows:
            row[:] = [0] * n
    g.debris = g.cool = 0
    g.seen = [0] * len(g.seen)
    for lst in (g.hp, g.flash, g.white, g.wreck):
        lst[:] = [0] * len(lst)
    if g.dead > 1:
        g.dead = 1


def tally_frame(g: Game, world: World) -> None:
    """A frame of the tally: the next human counted (the bonus scored) until all are, then
    TALLY_PAUSE frames (the prototype's 1.4 s after the last), then the next level."""
    g.phase_t += 1
    if g.tallied < g.men:
        g.tallied += 1
        g.score += g.bonus
    if g.tallied == g.men and g.phase_t >= g.men + TALLY_PAUSE:
        start_level(g, world, g.level + 1)


ESC_FIRST = [[round((12 + i * 7 / n) / FRAME_DT) for i in range(4)] if n else [] for n in range(5)]
# (each mothership's first escort: after ESC_CALM, staggered over ESC_EVERY by its turn among those present)


def present_ships(g: Game) -> list:
    return [m for m in range(len(g.present)) if g.present[m]]


def place_ship(g: Game, m: int, d) -> None:
    """Mothership m at a new station, direction d (1.14, unit): its octahedron built there
    (motherships_ref.build_int), its dock, the dock's height and its centre from it."""
    from . import motherships_ref as MS
    ms = MS.build_int(d)
    g.ms_d[m] = tuple(d)
    g.ms_dock[m] = tuple(ms.verts[1])
    g.ms_dockh[m] = isqrt(dot28(ms.verts[1], ms.verts[1])) * 16
    g.ms_geom[m] = MS.geom_words(ms)
    g.ms_centre[m] = tuple(g.ms_geom[m][50:53])


def planet_lost(g: Game, world: World, ship) -> None:
    """The last human lost (the prototype's planetLost): the beams begin; the foes, mines and
    bullets gone; each mothership present warps to a station ahead of the ship (STATION_C, S: 0.7
    rad along its heading, and STATION_SPREAD across it by its turn among those present; with no
    ship, where it is), a burst and the warp sound there; the terrain's radius beneath it, its
    beam's foot."""
    g.phase, g.phase_t = BEAMS, 0
    for f in g.foes:
        f[:] = [0] * FOE_WORDS
    for k in g.mines:
        k[:] = [0] * MINE_WORDS
    for b in g.shots:
        b[:] = [0] * SHOT_WORDS
    ships = present_ships(g)
    for i, m in enumerate(ships):
        if ship is not None:
            h, side, u = ship_axes(ship)
            b = STATION_SPREAD[len(ships)][i]
            v = [(m16(uc, STATION_C) + m16(hc, STATION_S) + m16(sc, b)) >> 14 for uc, hc, sc in zip(u, h, side)]
            n = isqrt(dot28(v, v))
            place_ship(g, m, tuple(idiv(c << 14, n, 15) for c in v))
        g.foot[m] = world.radius(g.ms_d[m])
        warp(g, world, m)


def lose_planet_now(g: Game) -> None:
    """For testing (the quick disc's planet-lost keys, the prototype's S and H): attacking, every
    human lost now (the planet lost next frame), the motherships present holding at least four
    raiders each for escorts."""
    if g.phase != ATTACK:
        return
    for i in range(len(g.humans)):
        g.humans[i] = LOST
    g.cargo = -1
    for r in g.raiders:
        if r.state != FREE:
            r.state, r.target, r.carrying = SEEK, -1, -1
    for m in present_ships(g):
        g.left[m] = max(g.left[m], 4)


def one_left_now(g: Game) -> None:
    """For testing (the quick disc's Z X L, the prototype's H): attacking, one human left, the one
    nearest a mothership present (its direction's dot with theirs, the greatest; the first of
    equals), the rest lost; the ship's cargo, if another, gone; a raider carrying or seeking a lost
    human seeking afresh (one carrying or seeking the one left, as it was)."""
    if g.phase != ATTACK:
        return
    ships = present_ships(g)
    keep, best = -1, 0
    for i, st in enumerate(g.humans):
        if st == LOST:
            continue
        near = max((sum(a * b for a, b in zip(g.hd[i], g.ms_d[m])) for m in ships), default=-(1 << 31))
        if keep < 0 or near > best:
            keep, best = i, near
    if keep < 0:
        return
    for i in range(len(g.humans)):
        if i != keep:
            g.humans[i] = LOST
    if g.cargo >= 0 and g.cargo != keep:
        g.cargo = -1
    for r in g.raiders:
        if r.state == FREE:
            continue
        if (r.carrying >= 0 and r.carrying != keep) or (r.carrying < 0 and r.target >= 0 and r.target != keep):
            r.state, r.target, r.carrying = SEEK, -1, -1


def skip_level_now(g: Game) -> None:
    """For testing (the quick disc's Z X C): attacking, the level over: no raider left to launch,
    none about (a human carried set where its raider is, for level_reset to set down), no foe; the
    motherships warp out this frame, then the tally and the next level as ever."""
    if g.phase != ATTACK:
        return
    g.left[:] = [0] * len(g.left)
    for r in g.raiders:
        if r.state == FREE:
            continue
        if r.carrying >= 0:
            g.hd[r.carrying] = tuple(r.d)
        r.state, r.target, r.carrying = FREE, -1, -1
    for f in g.foes:
        f[:] = [0] * FOE_WORDS


def become_escort(g: Game, r: Raider) -> None:
    """A raider in space becomes an escort (the prototype's, at its first frame there): its own
    rate about the ship (ESC_OMEGA, either way), range (ESC_RANGE) and height's offset (ESC_DZ
    either way)."""
    sign = rand(g) >> 31
    omega = rand_range(g, *ESC_OMEGA)
    rng = rand_range(g, *ESC_RANGE)
    dz = rand_range(g, -ESC_DZ, ESC_DZ)
    r.state, r.wander, r.target, r.carrying = ESCORT, (0, -omega if sign else omega, rng), dz, -1


def planet_lost_frame(g: Game, world: World, ship) -> None:
    """The planet lost, a frame (the prototype's updatePlanetLost): the beams (Planetoid's mutant
    sound every MUTANT_EVERY frames while they fire), then the break-up (the terrain gone, the
    debris on its way, game.debris counting the frames since from 1, Planetoid's ship-destroyed sound; the ship's band open to space), then the
    battle (each mothership present SPACE_HP hits from destruction, its escorts to come; the
    raiders about now escorts); each mothership present with raiders left launching an escort
    when due (at most MAX_ESCORTS about); then won (WON: every mothership destroyed: hit_mothership,
    won), the wreck watched WON_FRAMES, then the victory."""
    g.phase_t += 1
    if g.debris:
        g.debris += 1
    if g.phase == BEAMS:
        if g.phase_t > CLOSE_IN and (g.phase_t - CLOSE_IN - 1) % MUTANT_EVERY == 0:
            g.sounds |= 1 << SND_MUTANT
        if g.phase_t >= BEAM_FRAMES:
            g.phase, g.phase_t = SHATTER, 0
            g.gone, g.debris = 1, 1
            g.sounds |= 1 << SND_SHIP
            if ship is not None:
                ship.space = 1
    elif g.phase == SHATTER:
        if g.phase_t >= SHATTER_FRAMES:
            g.phase, g.phase_t = SPACE, 0
            ships = present_ships(g)
            for i, m in enumerate(ships):
                g.hp[m] = SPACE_HP
                g.spawn[m] = ESC_FIRST[len(ships)][i]
                g.sweep[m][0] = SWEEP_FIRST + i * SWEEP_STAGGER
            for r in g.raiders:
                if r.state != FREE:
                    become_escort(g, r)
    elif g.phase == WON:
        if g.phase_t >= WON_FRAMES:
            victory(g, world, ship)
    else:
        for m in range(len(g.present)):
            if g.flash[m] > 0:
                g.flash[m] -= 1
        sweeps_frame(g, ship)
        for m in range(len(g.present)):
            if not g.present[m] or g.left[m] <= 0:
                continue
            g.spawn[m] -= 1
            if g.spawn[m] <= 0 and alive(g) < MAX_ESCORTS:
                spawn(g, world, m)
                g.left[m] -= 1
                g.spawn[m] = ESC_EVERY
        if not any(g.present):                      # (hit_mothership's last: won already)
            won(g)


def sweeps_frame(g: Game, ship) -> None:
    """The motherships' sweeps (issue #5), each present one's: its frames left counted down (at 0,
    the next in SWEEP_EVERY, at random); at SWEEP_SPAN its middle's offsets kept (from its
    octahedron: vertices 2 and 3 less its centre); from there the beams' mutant sound every
    MUTANT_EVERY frames; turning (the last SWEEP_TURN), the ship (flying, vulnerable) destroyed if
    within SWEEP_HIT of a beam at any of SWEEP_SUB steps along the frame's part of the turn, and the
    octahedron turned (twist_geom) to the frame's end."""
    for m in range(len(g.present)):
        if not g.present[m]:
            continue
        sw = g.sweep[m]
        sw[0] -= 1
        t = sw[0]
        if t <= 0:
            sw[0] = rand_range(g, *SWEEP_EVERY)
            continue
        if t == SWEEP_SPAN:
            w, c = g.ms_geom[m], g.ms_geom[m][50:53]
            sw[1:4] = [w[6 + k] - c[k] for k in range(3)]
            sw[4:7] = [w[9 + k] - c[k] for k in range(3)]
        if t <= SWEEP_SPAN and t % MUTANT_EVERY == 0:
            g.sounds |= 1 << SND_MUTANT
        if t > SWEEP_TURN:
            continue
        k = SWEEP_TURN - t
        a0, a1 = QUARTER * k // SWEEP_TURN, QUARTER * (k + 1) // SWEEP_TURN
        if ship is not None and flying(g) and g.invuln == 0:
            s = ship_point(ship)
            if any(swept(s, p, b) for j in range(1, SWEEP_SUB + 1)
                   for p, b in sweep_beams(g, m, a0 + (a1 - a0) * j // SWEEP_SUB)):
                kill_ship(g, ship)
        twist_geom(g, m, a1)


def sweep_beams(g: Game, m: int, ang: int) -> list:
    """Mothership m's four beams turned ang (16-bit turns) from where its sweep began: each (its
    apex, world units: the centre plus the kept offsets turned ang + k quarter turns; its
    direction, 1.14: the offset's way out, cos SWEEP_TILT, and its axis's sin SWEEP_TILT, down for
    k even, up for k odd)."""
    sw, c, u = g.sweep[m], g.ms_geom[m][50:53], g.ms_d[m]
    out = []
    for k in range(4):
        cs, sn = cos16((ang + k * QUARTER) & 0xFFFF), sin16((ang + k * QUARTER) & 0xFFFF)
        a = [(m16(x, cs) + m16(y, sn)) >> 14 for x, y in zip(sw[1:4], sw[4:7])]
        rise = SWEEP_U if k & 1 else -SWEEP_U
        out.append(([ci + ai for ci, ai in zip(c, a)],
                    [(m16(ai, SWEEP_A10) >> 10) + (m16(ui, rise) >> 14) for ai, ui in zip(a, u)]))
    return out


def swept(s, p, b) -> bool:
    """Is the point s within SWEEP_HIT of the beam from p along b (1.14), SWEEP_LEN long? (Each
    coordinate of s - p within SWEEP_NEAR first.)"""
    q = [a - c for a, c in zip(s, p)]
    if any(abs(x) > SWEEP_NEAR for x in q):
        return False
    t = dot28(q, b) >> 14
    if t < 0 or t > SWEEP_LEN:
        return False
    miss = [x - (m16(c, t) >> 14) for x, c in zip(q, b)]
    return dot28(miss, miss) < SWEEP_HIT2


def twist_geom(g: Game, m: int, ang: int) -> None:
    """Mothership m's octahedron turned ang from where its sweep began: its middle's four vertices
    the centre plus the kept offsets turned ang + k quarter turns; each face's normal its vertices'
    offsets summed, times FACE_W >> 11 (1.14), its offset the normal's value at its first vertex."""
    from . import motherships_ref as MS
    w, sw = g.ms_geom[m], g.sweep[m]
    c = w[50:53]
    for k in range(4):
        cs, sn = cos16((ang + k * QUARTER) & 0xFFFF), sin16((ang + k * QUARTER) & 0xFFFF)
        for i in range(3):
            w[3 * (2 + k) + i] = c[i] + ((m16(sw[1 + i], cs) + m16(sw[4 + i], sn)) >> 14)
    verts = [w[3 * v:3 * v + 3] for v in range(6)]
    for f, (a, b, cc) in enumerate(MS.FACES):
        n = [m16(verts[a][i] + verts[b][i] + verts[cc][i] - 3 * c[i], FACE_W) >> 11 for i in range(3)]
        w[18 + 4 * f:18 + 4 * f + 4] = [*n, MS.plane_value(n, verts[a])]


def won(g: Game) -> None:
    """The last mothership destroyed (the prototype's 'won'): every escort blown up (its burst, no
    score) and gone, every bullet gone, no flashes; the wreck watched WON_FRAMES (the ship still
    flying in the shell, the ring still turning) before the victory."""
    for r in g.raiders:
        if r.state != FREE:
            explode(g, [c * 16 for c in position(r)], *ESCORT_BURST)
            r.state, r.target, r.carrying = FREE, -1, -1
    for b in g.shots:
        b[:] = [0] * SHOT_WORDS
    g.flash = [0] * len(g.flash)
    g.phase, g.phase_t = WON, 0


def victory(g: Game, world: World | None, ship) -> None:
    """The wreck watched: a new planetoid for the next level (the prototype's newPlanet,
    colourShift: the next colour, its humans restored after the tally, which has none to count);
    the tally, on a clean slate; the ship hyperspaced home (hyperspace), a death in progress
    forgotten there, and invulnerable again for its first moments."""
    g.gone, g.new_planet = 0, 1
    g.shift += 1
    start_tally(g, world, ship)
    g.invuln = INVULN_FRAMES
    g.dead = 0
    if ship is not None:
        hyperspace(ship)


def home_ship():
    """Where a game starts (flight_ref.Ship.start at START_ALT): the ship's place, heading,
    height and camera."""
    from . import flight_ref as F
    return F.Ship.start(alt=F.START_ALT)


def hyperspace(ship) -> None:
    """The ship back where a game starts, above the new planetoid (the prototype's hyperspace: a
    cut behind the tally, not a flight): its place, heading and height, its camera's height and
    clearance as at the start; at rest (speed, bank, climb, aim, the camera's climb and the rate
    0), not landed, out of space, the camera the ship's (no vantage)."""
    home = home_ship()
    ship.u, ship.h, ship.alt, ship.cam_alt, ship.cam_clear = home.u, home.h, home.alt, home.cam_alt, home.cam_clear
    ship.speed = ship.bank = ship.climb = ship.cam_climb = ship.rate = ship.aim = 0
    ship.landed = ship.space = ship.vantage = 0
    ship.vm = (0, 0, 0)


def hit_mothership(g: Game, m: int, p) -> None:
    """Mothership m hit at its apex by the laser, at p (world units): white for MS_FLASH frames, a
    hit's burst there (MS_HIT_BURST: 20 particles) and Planetoid's explosion (its hit and destroyed
    sounds); its last: gone, its wreck (wreck_mothership), and,
    the last of all, won (the escorts' bursts before the hit's); its great burst, SCORE_MOTHERSHIP,
    the ship-destroyed sound (the prototype's fireLaser)."""
    g.hp[m] -= 1
    g.flash[m] = MS_FLASH
    g.sounds |= 1 << SND_HIT | 1 << SND_EXPLODE
    if g.hp[m] <= 0:
        g.present[m] = 0
        g.score += SCORE_MOTHERSHIP
        g.sounds |= 1 << SND_SHIP | 1 << SND_EXPLODE
        wreck_mothership(g, m)
        if not any(g.present):                      # (the escorts' bursts first: the bursts after
            won(g)                                  # take every particle left)
    explode(g, [c * 16 for c in p], *MS_HIT_BURST)
    if g.hp[m] <= 0:
        explode(g, [c * 16 for c in g.ms_dock[m]], *MS_DEATH_BURST)


def wreck_mothership(g: Game, m: int) -> None:
    """Mothership m's wreck (the prototype's wreckMothership): each of its octahedron's edges
    (motherships_ref.EDGES) a segment, its middle and half (halved: (b - a) >> 1) where it was;
    flying out from the centre (along the sum of its ends' offsets from it, WRECK_OUT making it
    unit) at WRECK_SPEED (at random); its own axis (one of WRECK_AXES at random) and spin
    (WRECK_SPIN, either way); its half about the axis precomputed for Rodrigues' turn,
    a + p cos + q sin: a = (k . h) k, p = h - a, q = k x h."""
    from .motherships_ref import EDGES
    w = g.ms_geom[m]
    c = w[50:53]
    for e, (a, b, *_) in enumerate(EDGES):
        va, vb = w[3 * a:3 * a + 3], w[3 * b:3 * b + 3]
        h0 = [(y - x) >> 1 for x, y in zip(va, vb)]
        mid = [x + h for x, h in zip(va, h0)]
        unit = [m16(x + y - 2 * z, WRECK_OUT) >> 11 for x, y, z in zip(va, vb, c)]
        spd = rand_range(g, *WRECK_SPEED)
        v16 = [m16(x, spd) >> 14 for x in unit]
        k = WRECK_AXES[rand(g) >> 26]
        spin = rand_range(g, *WRECK_SPIN)
        if rand(g) >> 31:
            spin = -spin
        kh = dot28(k, h0) >> 14
        ax = [m16(kh, x) >> 14 for x in k]
        p = [x - y for x, y in zip(h0, ax)]
        q = [(m16(k[1], h0[2]) - m16(k[2], h0[1])) >> 14, (m16(k[2], h0[0]) - m16(k[0], h0[2])) >> 14,
             (m16(k[0], h0[1]) - m16(k[1], h0[0])) >> 14]
        g.wsegs[WRECK_EDGES * m + e][:] = [*(x * 16 for x in mid), *v16, *ax, *p, *q, spin]
    g.wreck[m] = 1


def wreck_frame(g: Game) -> None:
    """Each wreck a frame on: older (gone past WRECK_FRAMES), its segments' middles a step out."""
    for m in range(len(g.wreck)):
        if not g.wreck[m]:
            continue
        g.wreck[m] += 1
        if g.wreck[m] > WRECK_FRAMES:
            g.wreck[m] = 0
            continue
        for sg in g.wsegs[WRECK_EDGES * m:WRECK_EDGES * (m + 1)]:
            for k in range(3):
                sg[k] += sg[k + 3]


def vantage_frame(g: Game, ship) -> None:
    """The planetoid's destruction watched from a vantage (the prototype's G.vantage, replacing its
    tilt up): the camera's weight on it eased towards 1 through the beams and the break-up, else
    back to 0; the motherships' middle (their directions' unit sum, those present; none: as it
    was), for flight_ref.camera_pose."""
    from . import flight_ref as F
    target = 1 << 14 if g.phase in (BEAMS, SHATTER) else 0
    ship.vantage += (m16(target - ship.vantage, VANTAGE_EASE) + (1 << 15)) >> 16
    ships = present_ships(g)
    if ships:
        v = [sum(g.ms_d[m][k] for m in ships) >> 1 for k in range(3)]   # (halved: 16 bits)
        n = isqrt(sum(m16(c, c) for c in v))
        if n > 0:
            ship.vm = tuple(idiv(c << 14, n, 15) for c in v)


def extra_lives(g: Game) -> None:
    """A life and a smart bomb for each EXTRA_LIFE points the score has passed (while lives are
    left), with Planetoid's reward sound."""
    while g.lives > 0 and g.score >= g.next_life:
        g.lives += 1
        g.bombs += 1
        g.next_life += EXTRA_LIFE
        g.sounds |= 1 << SND_REWARD


def spawn(g: Game, world: World, m: int) -> bool:
    """A raider from mothership m's lowest point, into the first free slot (if any), not yet
    seen."""
    for k, r in enumerate(g.raiders):
        if r.state == FREE:
            g.seen[k] = 0
            r.state, r.d, r.target, r.carrying, r.phase = SEEK, tuple(g.ms_d[m]), -1, -1, 0
            r.alt = g.ms_dockh[m]
            r.ground = terrain_at(g, world, r.d) * 16
            r.wander = (0, 0, 0)
            g.sounds |= 1 << SND_WARP
            if g.phase == SPACE:
                become_escort(g, r)
            return True
    return False


def alive(g: Game) -> int:
    return sum(r.state != FREE for r in g.raiders)


def clamp_step(want: int, alt: int, limit: int) -> int:
    return alt + max(-limit, min(limit, want - alt))


DEBRIS_WHITE = 4                 # the debris white for its first 0.3 s (frames 0-3 of the break-up)


def palette(g: Game) -> list:
    """The logical colours the host sets for this frame, (logical, physical): the background
    (white for the death's first frame and a smart bomb's BLAST_FRAMES), the ship's hull (red and white by turns while it
    flashes), the shrapnel's metal (red from SHRAP_RED) and the terrain (the level's land; white
    on alternate frames while the beams fire, after CLOSE_IN, and the debris white for its first DEBRIS_WHITE
    frames)."""
    return [(BLACK, WHITE if g.dead == DEAD_FRAMES or g.blast > 0 else BLACK),
            (SHIP_COLOUR, RED if g.dead > SHRAP_START and g.dead & 1 else WHITE),
            (METAL, RED if 0 < g.dead <= SHRAP_START - SHRAP_RED else WHITE),
            (TERRAIN, WHITE if g.phase == BEAMS and g.phase_t > CLOSE_IN and g.phase_t & 1 or 0 < g.debris <= DEBRIS_WHITE
             else land_colour(g.level, g.shift))]


def flying(g: Game) -> bool:
    """Is the ship flying (not dead, lives left)? The live program flies it only then."""
    return g.dead == 0 and g.lives > 0


def ship_flies(g: Game) -> bool:
    """Does the live program fly the ship this frame (flying, and not in the tally, when the
    world is frozen)?"""
    return flying(g) and g.phase != TALLY


def ship_point(ship) -> tuple:
    """Where the ship is, world units."""
    a = ship.alt >> 4
    return tuple(m16(c >> 14, a) >> 14 for c in ship.u)


def game_frame(g: Game, world: World, ship=None, ground: int = 0, keys: int = 0) -> None:
    """One frame of the game: the ship (with ship, flight_ref's, the ground beneath it, world
    units, and the keys as its last tick had them), the level (launching), each raider in
    turn (each perhaps shooting), the foes, the mines and the baiters' coming, the laser's
    beams, the bullets, the falling humans, the particles; or, in the tally, only that (the world frozen); then any extra life."""
    g.frame += 1
    g.sounds = 1 << SND_START if g.frame == 1 else 0
    g.frame3 = g.frame3 + 1 if g.frame3 < GROUND_EVERY - 1 else 0
    pressed = keys & ~g.prev_keys
    if world.quick and keys & KEY_BOTH == KEY_BOTH:         # (testing, Z and X held: H the planet
        if pressed & KEY_HUD:                               # lost, L one human left, C the level
            lose_planet_now(g)                              # skipped)
        if pressed & KEY_FIRE:
            one_left_now(g)
        if pressed & KEY_REVERSE:
            skip_level_now(g)
    elif pressed & KEY_HUD:
        g.hud ^= 1
    g.prev_keys = keys
    if g.blast > 0:
        g.blast -= 1
    if g.phase == TALLY:
        tally_frame(g, world)
        extra_lives(g)
        music_frame(g, ship)
        return
    for p in g.popups:
        if p[4] > 0:
            p[4] -= 1
    if ship is not None:
        ship_frame(g, world, ship, ground, keys)
    level_frame(g, world, ship)
    if ship is not None:
        vantage_frame(g, ship)
        if keys & KEY_BOMB and flying(g):
            smart_bomb(g, ship)
    for k, r in enumerate(g.raiders):
        if r.state != FREE:
            raider_frame(g, world, k, r, ship)
            if r.state != FREE:
                maybe_shoot(g, world, k, r, ship)
            if r.state != FREE and ship is not None and flying(g) and g.invuln == 0:
                off = [a - b for a, b in zip(position(r), ship_point(ship))]
                if all(abs(c) < SHOT_NEAR for c in off) and dot28(off, off) < SHIP_HIT2:
                    kill_raider(g, r)
                    kill_ship(g, ship)
    foes_frame(g, world, ship)
    beams_frame(g)
    shots_frame(g, world, ship)
    for i in range(len(g.humans)):
        if g.humans[i] == TRACTOR:
            human_reeled(g, ship, i)
        elif g.humans[i] == FALLING:
            if ship is not None and flying(g) and g.cargo < 0 and in_tractor(ship, i, g):
                g.humans[i] = TRACTOR
                g.hv[i] = 0
                g.hk[i] = ship_frame_offset(ship, human_point(g, i))
                continue
            human_falls(g, world, i)
        elif g.humans[i] == CARGO and ship is not None:
            g.hd[i] = tuple(c >> 14 for c in ship.u)
            g.hr[i] = ship.alt - CARGO_BELOW
    for p in g.particles:
        if p[6] > 0:
            p[0] += p[3]
            p[1] += p[4]
            p[2] += p[5]
            p[6] -= 1
    wreck_frame(g)
    g.shown = int(flying(g) and (g.invuln == 0 or g.frame & 2 == 0) or g.dead > SHRAP_START)
    g.white = [int(g.flash[m] > 0 or g.phase == SPACE and g.frame & 1 == 1 and (
        g.hp[m] <= FRANTIC or SWEEP_TURN < g.sweep[m][0] <= SWEEP_SPAN)) for m in range(len(g.white))]
    extra_lives(g)
    music_frame(g, ship)


def ship_frame(g: Game, world: "World", ship, ground: int, keys: int) -> None:
    if g.cool > 0:
        g.cool -= 1
    if g.dead > 0:
        g.dead -= 1
        if g.dead == SHRAP_START:                   # the ship bursts
            g.sounds |= 1 << SND_SHIP
        if g.dead == 0 and g.lives > 0:
            ship.alt = max(RESPAWN_ALT, ground * 16 + RESPAWN_CLEAR)
            ship.cam_alt = ship.alt
            if ship.space:                          # (from as high as 3 R: the clearance too, to
                ship.cam_clear = ship.alt - A16     # keep its easing's products in 16 bits)
            g.invuln = INVULN_FRAMES
            respawn_reset(g, world, ship)
    elif g.lives > 0:
        if g.invuln > 0:
            g.invuln -= 1
        if keys & KEY_FIRE and g.cool == 0 and fire_laser(g, world, ship):
            g.cool = LASER_COOL
            g.sounds |= 1 << SND_LASER
        if g.invuln == 0 and (ship.alt < ground * 16 or in_mothership(g, ship_point(ship))):
            crash_ship(g, ship)
        elif g.cargo >= 0 and ship.alt - ground * 16 < DELIVER:
            i, g.cargo = g.cargo, -1
            g.humans[i] = MOVED
            g.hd[i] = tuple(c >> 14 for c in ship.u)
            g.hr[i] = ground * 16
            g.score += SCORE_DELIVERED
            g.saved += 1
            explode(g, [m16(c, ground) >> 14 << 4 for c in g.hd[i]], *DELIVERY_BURST)
            popup(g, i, P500)
            g.sounds |= 1 << SND_LANDED


def scatter(g: Game, u, near28: int) -> tuple:
    """A random direction (random_tangent across nothing), turned to the far side (negated) if
    its dot with u (1.14) is above near28."""
    d = random_tangent(g, (0, 0, 0))
    return tuple(-c for c in d) if dot28(d, u) > near28 else d


def respawn_reset(g: Game, world: World, ship) -> None:
    """The ship's return after a death (Planetoid's cont_level, issue #1): the ship stopped (its
    speed, climb, aim, bank, rate and the camera's climb; not landed); the bullets, mines and
    baiters gone. On the planetoid, too: each raider's captive freed and the raider seeking afresh,
    every raider and foe scattered (scatter: from the ship, beyond SCATTER_NEAR; a swarmer to the
    ship's far side, Planetoid's half a world away), its ground looked up, a foe's heading at random
    across it; then each human carried (beneath its raider, where it was), falling or in the
    tractor beam set down on the ground where it is (MOVED). The humans on the ground stay put."""
    ship.speed = ship.climb = ship.aim = 0
    ship.bank = ship.rate = ship.cam_climb = ship.landed = 0
    for rows, n in ((g.shots, SHOT_WORDS), (g.mines, MINE_WORDS)):
        for row in rows:
            row[:] = [0] * n
    for f in g.foes:
        if f[0] == BAITER:
            f[:] = [0] * FOE_WORDS
    if g.gone:
        return
    u = tuple(c >> 14 for c in ship.u)
    for r in g.raiders:
        if r.state == FREE:
            continue
        if r.carrying >= 0:
            g.hd[r.carrying] = tuple(r.d)
        r.state, r.target, r.carrying, r.wander = SEEK, -1, -1, (0, 0, 0)
        r.d = scatter(g, u, SCATTER_NEAR28)
        r.ground = terrain_at(g, world, r.d) * 16
    for f in g.foes:
        if f[0] == FREE_FOE:
            continue
        d = scatter(g, u, 0 if f[0] == SWARMER else SCATTER_NEAR28)
        f[1:4] = list(d)
        f[4:7] = list(random_tangent(g, d))
        f[11] = terrain_at(g, world, d) * 16
    for i, st in enumerate(g.humans):
        if st in (CARRIED, FALLING, TRACTOR):
            g.humans[i] = MOVED
            g.hr[i] = terrain_at(g, world, g.hd[i]) * 16
            g.hv[i] = g.hdrop[i] = 0
            g.hk[i] = (0, 0, 0)


def in_mothership(g: Game, p) -> bool:
    """Is the point p (world units: the ship's) inside a present mothership's octahedron, or within
    about 0.03 R of it (|q . a| over its three axes a, MS_HALF long, at most SHIP_HULL; q its offset
    from the centre, each coordinate within HULL_NEAR)? Flown into one, the ship crashes (issue #3)."""
    for m in range(len(g.present)):
        if not g.present[m]:
            continue
        w = g.ms_geom[m]
        c = w[50:53]
        q = [a - b for a, b in zip(p, c)]
        if any(abs(x) >= HULL_NEAR for x in q):
            continue
        if sum(abs(dot28(q, [w[3 * v + k] - c[k] for k in range(3)])) for v in (0, 2, 3)) <= SHIP_HULL:
            return True
    return False


def inside_terrain(world: "World", x) -> bool:
    """Is the point x (world units) inside the terrain: beneath every core plane of its cell,
    or inside one of the cell's pyramids (within its walls, beneath its gauges)?"""
    from .humans_ref import ONE, plane_value
    from .radial_ref import cell
    rad = world.rad
    c = cell(rad, x)
    if all(plane_value(rad.core_m[k], x) < ONE for k in rad.cells_core[c]):
        return True
    for k in rad.cells_pyr[c]:
        pyr = rad.pyramids[k]
        if all(plane_value(w, x) > 0 for w in pyr["walls"]) and all(plane_value(m, x) < ONE for m in pyr["m"]):
            return True
    return False


def fire_laser(g: Game, world: "World", ship) -> bool:
    """A beam fired, into a free slot (none: not fired, False): from the ship, LASER_RANGE
    straight along its nose (the heading, tangent to the planetoid, tilted LASER_TILT up or
    down with the nose-up and nose-down sprites; the user: a laser is straight); as long as
    the terrain lets it be (the first of LASER_SAMPLES points inside, then LASER_REFINE
    halvings). It is fixed where it was fired; beams_frame runs it out."""
    slot = next((b for b in g.beams if b[9] == 0), None)
    if slot is None:
        return False
    u = tuple(c >> 14 for c in ship.u)
    h = tuple(c >> 14 for c in ship.h)
    a = ship.alt >> 4
    from . import flight_ref as F
    cos14, sin14 = beam_tilt(ship)
    start = tuple(m16(c, a) >> 14 for c in u)
    unit = [(m16(hc, cos14) + m16(uc, sin14)) >> 14 for uc, hc in zip(u, h)]   # 1.14
    d = [m16(c, LASER_LEN) >> 14 for c in unit]
    length = LASER_LEN                                  # (LASER_LEN is 1 << 12: t, 0.12, is length)
    prev = 0
    for i in range(1, LASER_SAMPLES + 1):
        t = (i << 12) // LASER_SAMPLES                      # 0.12
        if inside(g, world, [s_ + (m16(c, t) >> 12) for s_, c in zip(start, d)]):
            lo, hi = prev, t
            for _ in range(LASER_REFINE):
                mid = (lo + hi) >> 1
                if inside(g, world, [s_ + (m16(c, mid) >> 12) for s_, c in zip(start, d)]):
                    hi = mid
                else:
                    lo = mid
            length = hi
            break
        prev = t
    slot[:] = [*start, *unit, length, 0, 0, 1]
    return True


def beam_tilt(ship) -> tuple[int, int]:
    """The beam's (cos, sin), 1.14: LASER_TILT times the ship's aim (flight_ref: eased towards
    its rate of climb), less the weapon's built-in downward bias (LASER_BIAS: calibrated for
    a small, curved planetoid, about the chord to a point at the ship's own height LASER_RANGE
    ahead, low down); cos 1 - sin^2 / 2."""
    sin14 = (m16(LASER_SIN, ship.aim) >> 14) - LASER_BIAS
    return (1 << 14) - (m16(sin14, sin14) >> 15), sin14


def beam_point(b: list, s: int) -> list:
    """The point s (world units) along a beam."""
    return [a + (m16(c, s) >> 14) for a, c in zip(b[0:3], b[3:6])]


def beams_frame(g: Game) -> None:
    """Each beam in flight: freed once its head has reached its end; else its head runs out
    HEAD_STEP (to its end at most) and its tail TAIL_STEP behind it (Planetoid's: 8 and 2
    pixels a frame); the nearest raider or foe (a raider of equals) within reach of the head's
    new stretch is destroyed, and the beam ends at it (Planetoid's: the head hits); in space, a
    mothership's lower apex (its beam's emitter: its dock) within APEX_HIT of the stretch, nearer
    still, is hit (hit_mothership), and the beam ends there; failing that, its hull (the prototype's
    hitMothership): the beam's nearest approach to its centre within the stretch, nearer still,
    inside the octahedron (|q . a| over its three axes a, MS_HALF long, at most HULL2), stops the beam
    there, harmless (hull_hit). (Anything more than 2 LASER_LEN away, a coordinate, is out of reach:
    the products stay in 16 bits.)"""
    for b in g.beams:
        if b[9] == 0:
            continue
        if b[7] >= b[6]:
            b[9] = 0
            continue
        prev = b[7]
        b[7] = min(b[6], prev + HEAD_STEP)
        b[8] = min(b[7], b[8] + TAIL_STEP)
        best, best_t = None, None
        for r in g.raiders:
            if r.state == FREE:
                continue
            off = [p - a for p, a in zip(position(r), b[0:3])]
            if any(abs(c) > 2 * LASER_LEN for c in off):
                continue
            t = dot28(off, b[3:6]) >> 14
            if t < prev or t > b[7]:
                continue
            miss = [o - (m16(c, t) >> 14) for o, c in zip(off, b[3:6])]
            if dot28(miss, miss) < LASER_HIT2 and (best is None or t < best_t):
                best, best_t = r, t
        for j, f in enumerate(g.foes):
            if f[0] == FREE_FOE:
                continue
            off = [p - a for p, a in zip(foe_position(f), b[0:3])]
            if any(abs(c) > 2 * LASER_LEN for c in off):
                continue
            t = dot28(off, b[3:6]) >> 14
            if t < prev or t > b[7]:
                continue
            miss = [o - (m16(c, t) >> 14) for o, c in zip(off, b[3:6])]
            if dot28(miss, miss) < LASER_HIT2 and (best is None or t < best_t):
                best, best_t = j, t
        ms, hull = None, False
        for m in range(len(g.present)) if g.phase == SPACE else ():
            if not g.present[m]:
                continue
            reach = beam_reach(b, prev, g.ms_dock[m])          # its weak spot first
            if reach is not None:
                t, miss = reach
                if dot28(miss, miss) < APEX_HIT2 and (best_t is None or t < best_t):
                    best, best_t, ms, hull = None, t, m, False
                    continue
            reach = beam_reach(b, prev, g.ms_centre[m])        # else its hull: the beam's nearest
            if reach is None:                                  # to its centre, inside it
                continue
            t, miss = reach
            if best_t is not None and t >= best_t:
                continue
            w = g.ms_geom[m]
            c = w[50:53]
            if sum(abs(dot28(miss, [w[3 * v + k] - c[k] for k in range(3)])) for v in (0, 2, 3)) <= HULL2:
                best, best_t, ms, hull = None, t, m, True
        if ms is not None and hull:
            hull_hit(g, beam_point(b, best_t))
            b[6] = b[7] = best_t
            b[8] = min(b[8], best_t)
        elif ms is not None:
            hit_mothership(g, ms, beam_point(b, best_t))
            b[6] = b[7] = best_t
            b[8] = min(b[8], best_t)
        elif isinstance(best, int):
            kill_foe(g, best)
            b[6] = b[7] = best_t
            b[8] = min(b[8], best_t)
        elif best is not None:
            kill_raider(g, best)
            b[6] = b[7] = best_t
            b[8] = min(b[8], best_t)


def beam_reach(b: list, prev: int, p):
    """A point p (world units) and a beam's head's new stretch (from prev): (t, its distance along
    the beam; miss, p's offset from the beam there) if t is within the stretch, else None (and
    None more than 2 LASER_LEN away, a coordinate: the products stay in 16 bits)."""
    off = [a - o for a, o in zip(p, b[0:3])]
    if any(abs(c) > 2 * LASER_LEN for c in off):
        return None
    t = dot28(off, b[3:6]) >> 14
    if t < prev or t > b[7]:
        return None
    return t, [o - (m16(c, t) >> 14) for o, c in zip(off, b[3:6])]


def hull_hit(g: Game, p) -> None:
    """A mothership hit by the laser on its hull, away from its weak spot, at p (world units): no
    harm; a spark (HULL_BURST) and a dull clunk (SND_CLUNK), so its weak spot can be found by ear."""
    g.sounds |= 1 << SND_CLUNK
    explode(g, [c * 16 for c in p], *HULL_BURST)


def ship_velocity(ship) -> list:
    """The ship's velocity (the prototype's h speed alt), sixteenths of world units a frame."""
    from . import flight_ref as F
    vmag = m16(m16(ship.speed, ship.alt >> 4) >> 16, SHIP_V_K) >> 14
    return [m16(c, vmag) >> 14 for c in F.hi(ship.h)]


def maybe_shoot(g: Game, world: World, k: int, r: Raider, ship) -> None:
    """Raider k fires, perhaps (the prototype's maybeShoot): if its level's raiders shoot and
    it was seen (drawn) last frame, as shoot_from."""
    if g.phase == SPACE:
        if g.seen[k]:
            shoot_from(g, world, position(r), ESC_ODDS, ship)
    elif plan_of(world, g.level).shoot and g.seen[k]:
        shoot_from(g, world, position(r), SHOT_ODDS, ship)


def ship_gap(g: Game, p, ship):
    """The ship flying, p (world units) within SHOT_RANGE of it (each coordinate, then the
    distance, not 0): (the gap from p to the ship, its square); else None."""
    if ship is None or not flying(g):
        return None
    gap = [a - b for a, b in zip(ship_point(ship), p)]
    if any(abs(c) > SHOT_RANGE for c in gap):
        return None
    dd = dot28(gap, gap)
    if dd == 0 or dd > SHOT_RANGE2:
        return None
    return gap, dd


def shoot_from(g: Game, world: World, p, odds: int, ship) -> None:
    """A shooter at p (world units; seen last frame) fires, perhaps: if the ship flies, a
    bullet's slot is free and the ship within SHOT_RANGE, then with odds (a frame, of 2^32): a
    bullet aimed at the ship, at the larger of the distance over SHOT_ARRIVE and the level's
    least speed, the ship's velocity added; Planetoid's shooting sound. Aimed not at the ship but
    beside it (the prototype's SHOT.miss): MISS_MIN to MISS_MIN + MISS_SPAN off, in one of the
    MISS_DIRS across its side (h x u) and up, from one more random word (its top 15 bits the
    size, its low 4 the direction), so a bullet comes in off the line of sight."""
    if ship is None or not flying(g):
        return
    slot = next((b for b in g.shots if b[6] == 0), None)
    if slot is None:
        return
    at = ship_gap(g, p, ship)
    if at is None:
        return
    gap, _ = at
    if rand(g) >= odds:
        return
    from . import flight_ref as F
    r = rand(g)
    miss = MISS_MIN + (m16(r >> 17, MISS_SPAN) >> 15)
    cs, sn = MISS_DIRS[r & 15]
    u, h = F.hi(ship.u), F.hi(ship.h)
    side = F.cross14(h, u)
    gap = [c + (m16((m16(cs, sc) + m16(sn, uc)) >> 14, miss) >> 14) for c, sc, uc in zip(gap, side, u)]
    dist = isqrt(dot28(gap, gap))
    spd = max(dist, plan_of(world, g.level).shot_speed)   # (the distance over 16 frames, in sixteenths)
    v = [(m16(idiv(c << 14, dist, 15), spd) >> 14) + w for c, w in zip(gap, ship_velocity(ship))]
    slot[:] = [*(c * 16 for c in p), *v, SHOT_LIFE]
    g.sounds |= 1 << SND_FIRE


def shot_hits(old, new, was, now) -> bool:
    """Does a bullet's step (old to new) pass within SHOT_HIT of the ship's (was to now), all
    world units: the nearest point to the ship of the bullet's path relative to it? Either
    end SHOT_NEAR or further from it (a coordinate): no."""
    from .humans_ref import crossing
    r0 = [a - b for a, b in zip(old, was)]
    r1 = [a - b for a, b in zip(new, now)]
    if any(abs(c) >= SHOT_NEAR for c in r0 + r1):
        return False
    d = [b - a for a, b in zip(r0, r1)]
    dd = dot28(d, d)
    ed = -dot28(r0, d)
    t = 0 if ed <= 0 else 4096 if ed >= dd else crossing(ed, dd)
    x = [a + (m16(c, t) >> 12) for a, c in zip(r0, d)]
    return dot28(x, x) < SHOT_HIT2


def shots_frame(g: Game, world: World, ship) -> None:
    """Each bullet in flight (the prototype's updateShots): a step, a frame less to live; gone
    when SHOT_FAR out or inside the terrain; else, hitting the flying ship (not invulnerable):
    gone, SCORE_SHOT, the ship destroyed. Then where the ship is, for the next frame's."""
    now = ship_point(ship) if ship is not None else None
    for b in g.shots:
        if b[6] == 0:
            continue
        old = [c >> 4 for c in b[0:3]]
        for c in range(3):
            b[c] += b[c + 3]
        b[6] -= 1
        p = [c >> 4 for c in b[0:3]]
        if any(abs(c) >= (SHOT_FAR_SPACE if g.gone else SHOT_FAR) for c in p) or inside(g, world, p):
            b[6] = 0
        elif now is not None and flying(g) and g.invuln == 0 and shot_hits(old, p, g.ship_at, now):
            b[6] = 0
            g.score += SCORE_SHOT
            kill_ship(g, ship)
    if now is not None:
        g.ship_at = now


def sin16(a: int) -> int:
    """sin of a 16-bit-turn angle, 1.14, from SINES."""
    return SINES[(a >> 6) & 1023]


def cos16(a: int) -> int:
    return SINES[((a >> 6) + 256) & 1023]


def foe_position(f) -> tuple:
    """Where a foe is, world units."""
    a = f[7] >> 4
    return tuple(m16(c, a) >> 14 for c in f[1:4])


def random_tangent(g: Game, d) -> tuple:
    """A random unit direction across d (the prototype's tangent of a random vector): a random
    vector, each coordinate in [-1, 1), less its part along d, normalised (drawn again if
    nothing is left)."""
    while True:
        v = [(rand(g) >> 17) - 16384 for _ in range(3)]
        c = dot28(v, d) >> 14
        w = [a - (m16(c, b) >> 14) for a, b in zip(v, d)]
        n = isqrt(dot28(w, w))
        if n > 0:
            return tuple(idiv(a << 14, n, 15) for a in w)


def launch_foe(g: Game, kind: int, d, alt: int | None = None) -> int:
    """A foe into the first free slot (none: none, -1), at d (1.14), heading a random way across
    it (the prototype's launchFoe): a pod at 1.35-1.5 R, else 1.15-1.35 R (or alt, A16); its
    phases at random; not yet seen. -> its slot."""
    slots = g.foes[:MAX_FOES if g.level >= BUSY_FROM else EARLY_FOES]
    j = next((j for j, f in enumerate(slots) if f[0] == FREE_FOE), -1)
    if j < 0:
        return -1
    h = random_tangent(g, d)
    if alt is None:
        alt = rand_range(g, POD_LOW, POD_LOW + POD_SPAN) if kind == POD else rand_range(g, FOE_LOW, FOE_LOW + FOE_SPAN)
    ph = rand(g) >> 16
    g.foes[j][:] = [kind, *d, *h, alt, alt, ph, ph, 0, 0, 0, 0]
    g.seen[MAX_RAIDERS + j] = 0
    return j


def along(f, step) -> None:
    """A foe a step (cos, sin 1.14) along its heading's great circle (the prototype's along):
    d cos + h sin, renormalised; h cos - d sin, made across d again and renormalised."""
    c, sn = step
    d, h = f[1:4], f[4:7]
    d1 = renormalise([(m16(a, c) + m16(b, sn)) >> 14 for a, b in zip(d, h)])
    h1 = [(m16(b, c) - m16(a, sn)) >> 14 for a, b in zip(d, h)]
    k = dot28(h1, d1) >> 14
    h1 = renormalise([b - (m16(k, a) >> 14) for a, b in zip(d1, h1)])
    f[1:4], f[4:7] = list(d1), list(h1)


def step_of(a14: int) -> tuple:
    """towards()'s step constants (cos 1.14, sin 1.14, cos 2.28) of a small angle (1.14 rad,
    under 0.1): the series' first terms."""
    q = m16(a14, a14)
    return (1 << 14) - (q >> 15), a14, (1 << 28) - (q >> 1)


def foes_frame(g: Game, world: World, ship) -> None:
    """The foes (the prototype's updateFoes), slot by slot: each its flight (foe_moves), the
    ground beneath it every GROUND_EVERY frames, kept FOE_CLEAR above it; flying into the
    ship (not invulnerable): both destroyed. Planetoid's swarmer sound now and then while
    swarmers are about. Then the mines (mines_frame); then, attacking from BAIT_FROM frames
    into the level, a baiter every BAIT_EVERY while fewer than MAX_BAITERS are about."""
    for j, f in enumerate(g.foes):
        if f[0] == FREE_FOE:
            continue
        foe_moves(g, world, j, f, ship)
        if (g.frame3 + j) % GROUND_EVERY == 0:
            f[11] = terrain_at(g, world, tuple(f[1:4])) * 16
        f[7] = max(f[7], f[11] + FOE_CLEAR)
        if ship is not None and flying(g) and g.invuln == 0:
            off = [a - b for a, b in zip(foe_position(f), ship_point(ship))]
            if dot28(off, off) < SHIP_HIT2:
                kill_foe(g, j)
                kill_ship(g, ship)
    if any(f[0] == SWARMER for f in g.foes) and rand(g) < SWARM_SND_ODDS:
        g.sounds |= 1 << SND_SWARMER
    mines_frame(g, ship)
    if g.phase == ATTACK and g.level_t > BAIT_FROM and ship is not None:
        g.bait_t -= 1
        if g.bait_t <= 0 and sum(f[0] == BAITER for f in g.foes) < MAX_BAITERS:
            launch_baiter(g, world, ship)


def launch_baiter(g: Game, world: World, ship) -> None:
    """A baiter (the prototype's): from the nearest mothership present, BAIT_ALT high (none:
    0.8 rad behind the ship, at its height); its station on a flank at random; its first
    sweep 4-7 s on. (No free slot: none, and the next frame tries again.)"""
    from . import flight_ref as F
    u, h = F.hi(ship.u), F.hi(ship.h)
    ships = present_ships(g)
    if ships:
        m = max(ships, key=lambda k: (dot28(g.ms_d[k], u), -k))
        d, alt = tuple(g.ms_d[m]), BAIT_ALT
    else:
        d = renormalise([(m16(a, BAIT_BEHIND[0]) - m16(b, BAIT_BEHIND[1])) >> 14 for a, b in zip(u, h)])
        alt = ship.alt
    j = launch_foe(g, BAITER, d, alt)
    if j < 0:
        return
    f = g.foes[j]
    f[8] = 0                                        # (not near its station)
    f[12] = BAIT_FLANK if rand(g) >> 31 else -BAIT_FLANK
    f[14] = rand_range(g, BAIT_HOLD[0], BAIT_HOLD[1])
    g.bait_t = BAIT_EVERY


def foe_moves(g: Game, world: World, j: int, f, ship) -> None:
    """A foe's flight, by its kind (the prototype's updateFoes)."""
    from . import flight_ref as F
    plan = plan_of(world, g.level)
    kind = f[0]
    if kind == BOMBER:
        f[9] = (f[9] + BOMB_PH) & 0xFFFF
        along(f, plan.bomb_step)
        f[7] = f[8] + (m16(sin16(f[9]), BOMB_AMP) >> 14)
        p = foe_position(f)
        if g.seen[MAX_RAIDERS + j]:
            lay_mine(g, world, p, ship)
    elif kind == POD:
        along(f, plan.pod_step)
    elif kind == SWARMER:
        f[9] = (f[9] + SWARM_PH) & 0xFFFF
        if ship is not None:
            u = F.hi(ship.u)
            c28 = dot28(f[1:4], u)
            if f[12] and c28 > SWARM_NEAR28:
                f[12] = 0
            if not f[12] and c28 < SWARM_TURN28:
                f[12] = 1
            if f[12]:
                c = c28 >> 14
                w = [a - (m16(c, b) >> 14) for a, b in zip(u, f[1:4])]
                n = isqrt(dot28(w, w))
                if n > 0:
                    f[4:7] = [idiv(a << 14, n, 15) for a in w]
        along(f, plan.swarm_step)
        if ship is not None:
            f[7] = clamp_step(ship.alt + (m16(sin16(f[9]), SWARM_AMP) >> 14), f[7], SWARM_CLIMB)
            if f[12] and g.seen[MAX_RAIDERS + j]:
                shoot_from(g, world, foe_position(f), SWARM_ODDS, ship)
    elif kind == BAITER and ship is not None:
        baiter_moves(g, world, j, f, ship)


def baiter_moves(g: Game, world: World, j: int, f, ship) -> None:
    """A baiter harrying (the prototype's, not ramming): a station off one of the ship's forward
    flanks (BAIT_FLANK off the heading, BAIT_RANGE away, give or take BAIT_WOB), kept pace with
    however fast it flies (at most its speed and BAIT_CATCH a frame), settling towards it (the
    gap's BAIT_SETTLE a frame, plus the ship's speed); every 4-7 s on station, a sweep across in
    front of the nose to the other flank (BAIT_SWEEP a frame); never nearer than BAIT_KEEP; at
    the height of the ship's beam at its distance (beam_tilt), give or take BAIT_DZ; shooting,
    if seen, on station or sweeping."""
    from . import flight_ref as F
    f[9] = (f[9] + BAIT_WOB_PH) & 0xFFFF
    f[10] = (f[10] + BAIT_DZ_PH) & 0xFFFF
    f[14] -= 1
    near = f[8]                                     # (a baiter's base: its near flag)
    if f[14] <= 0 and f[13] == 0 and near:
        f[13] = -1 if f[12] > 0 else 1
        f[14] = rand_range(g, BAIT_HOLD[0], BAIT_HOLD[1])
    if f[13] != 0:
        f[12] += f[13] * BAIT_SWEEP
        if abs(f[12]) >= BAIT_FLANK and (f[12] > 0) == (f[13] > 0):
            f[12], f[13] = f[13] * BAIT_FLANK, 0
    h, side, u = ship_axes(ship)
    cp, sp = cos16(f[12]), sin16(f[12])
    dirn = [(m16(a, cp) + m16(b, sp)) >> 14 for a, b in zip(h, side)]
    r = BAIT_RANGE + (m16(sin16(f[9]), BAIT_WOB) >> 14)
    cr, sr = cos16(r), sin16(r)
    target = renormalise([(m16(a, cr) + m16(b, sr)) >> 14 for a, b in zip(u, dirn)])
    gap = min(isqrt((1 << 29) - 2 * dot28(f[1:4], target)), 32767)   # the chord (1.14 rad)
    near = int(gap < BAIT_NEAR)
    f[8] = near
    spd = m16(abs(ship.speed), SPEED_K14) >> 14
    step = min(spd + BAIT_CATCH, (m16(gap, BAIT_SETTLE) >> 15) + spd)
    d = list(f[1:4])
    towards_into(d, target, step_of(step))
    c28 = dot28(d, u)
    if c28 > BAIT_KEEP28:                           # too near: backed off to BAIT_KEEP
        c = c28 >> 14
        w = [a - (m16(c, b) >> 14) for a, b in zip(d, u)]
        n = isqrt(dot28(w, w))
        if n > 0:
            wu = [idiv(a << 14, n, 15) for a in w]
            d = list(renormalise([(m16(a, BAIT_KEEP[0]) + m16(b, BAIT_KEEP[1])) >> 14 for a, b in zip(u, wu)]))
    f[1:4] = d
    cos14, sin14 = beam_tilt(ship)
    bdir = [(m16(a, cos14) + m16(b, sin14)) >> 14 for a, b in zip(h, u)]
    start = ship_point(ship)
    rel = [a - b for a, b in zip(foe_position(f), start)]
    reach = min(isqrt(dot28(rel, rel)), BAIT_REACH)
    bp = [a + (m16(c, reach) >> 14) for a, c in zip(start, bdir)]
    want = isqrt(dot28(bp, bp)) * 16 + (m16(sin16(f[10]), BAIT_DZ) >> 14)
    f[7] = clamp_step(want, f[7], BAIT_CLIMB)
    if (near or f[13] != 0) and g.seen[MAX_RAIDERS + j]:
        shoot_from(g, world, foe_position(f), SWEEP_ODDS if f[13] != 0 else BAIT_ODDS, ship)


def escort_moves(g: Game, r: Raider, ship) -> None:
    """An escort swarming (the prototype's, in space: not ramming): circling the ship, its bearing
    from the ship's place (off_axis: not from its heading, so the ship turning to it faces it,
    issue #4) turned omega a frame about the ship's up, range away (a new omega, either way, and
    range now and then: ESC_TURN_ODDS a frame); kept pace with the ship (at most its speed and ESC_CATCH a
    frame, and never above ESC_TOP, so the ship flying flat out catches it), settling towards its place (the gap's ESC_SETTLE a frame, plus the
    ship's speed: the gap the chord, as a baiter's); never nearer than ESC_KEEP; at the height of
    the ship's beam at its distance (at most BAIT_REACH), give or take its dz, climbing at most
    ESC_CLIMB, within the shell (flight_ref.SPACE_FLOOR-SPACE_TOP)."""
    _, omega, rng = r.wander
    if rand(g) < ESC_TURN_ODDS:                     # now and then a new rate, either way, and range
        sign = rand(g) >> 31
        omega = rand_range(g, *ESC_OMEGA)
        omega = -omega if sign else omega
        rng = rand_range(g, *ESC_RANGE)
        r.wander = (0, omega, rng)
    h, side, u = ship_axes(ship)
    w, n = off_axis(r.d, u)                         # its bearing from the ship (none: ahead)
    b = [idiv(a << 14, n, 15) for a in w] if n > 0 else list(h)
    x = ((b[1] * u[2] - b[2] * u[1]) >> 14, (b[2] * u[0] - b[0] * u[2]) >> 14, (b[0] * u[1] - b[1] * u[0]) >> 14)
    cp, sp = cos16(omega), sin16(omega)             # turned omega about u: b cos + (b x u) sin
    dirn = [(m16(a, cp) + m16(c, sp)) >> 14 for a, c in zip(b, x)]
    cr, sr = cos16(rng), sin16(rng)
    target = renormalise([(m16(a, cr) + m16(b, sr)) >> 14 for a, b in zip(u, dirn)])
    gap = min(isqrt((1 << 29) - 2 * dot28(r.d, target)), 32767)
    spd = m16(abs(ship.speed), SPEED_K14) >> 14
    step = min(spd + ESC_CATCH, (m16(gap, ESC_SETTLE) >> 15) + spd, ESC_TOP)
    d = list(towards(r.d, target, step_of(step)))
    c28 = dot28(d, u)
    if c28 > ESC_KEEP28:                            # too near: backed off to ESC_KEEP
        w, n = off_axis(d, u)
        if n > 0:
            wu = [idiv(a << 14, n, 15) for a in w]
            d = list(renormalise([(m16(a, ESC_KEEP[0]) + m16(b, ESC_KEEP[1])) >> 14 for a, b in zip(u, wu)]))
    r.d = tuple(d)
    cos14, sin14 = beam_tilt(ship)
    bdir = [(m16(a, cos14) + m16(b, sin14)) >> 14 for a, b in zip(h, u)]
    start = ship_point(ship)
    rel = [a - b for a, b in zip(position(r), start)]
    reach = BAIT_REACH if any(abs(c) > BAIT_REACH for c in rel) else min(isqrt(dot28(rel, rel)), BAIT_REACH)
    bp = [a + (m16(c, reach) >> 14) for a, c in zip(start, bdir)]
    r.alt = clamp_step(isqrt(dot28(bp, bp)) * 16 + r.target, r.alt, ESC_CLIMB)
    from . import flight_ref as F
    r.alt = max(F.SPACE_FLOOR, min(F.SPACE_TOP, r.alt))   # confined to the shell, as the ship


def off_axis(d, u) -> tuple:
    """d's part off the axis u (both unit, 1.14): d - (d . u) u, and its length."""
    c = dot28(d, u) >> 14
    w = [a - (m16(c, b) >> 14) for a, b in zip(d, u)]
    return w, isqrt(dot28(w, w))


def towards_into(d: list, t, step) -> None:
    d[:] = towards(d, t, step)


def lay_mine(g: Game, world: World, p, ship) -> None:
    """A bomber seen at p (world units) lays a mine, perhaps: the ship flying within SHOT_RANGE,
    a mine's slot free, then with odds MINE_ODDS: a mine there, for the level's mine_life frames."""
    slot = next((m for m in g.mines if m[3] == 0), None)
    if slot is None or ship_gap(g, p, ship) is None:
        return
    if rand(g) >= MINE_ODDS:
        return
    slot[:] = [*p, plan_of(world, g.level).mine_life]


def mines_frame(g: Game, ship) -> None:
    """Each mine, hanging still: a frame less; touching the flying ship (not invulnerable;
    swept, as the bullets': shot_hits over the ship's step): gone, SCORE_SHOT, the ship
    destroyed."""
    now = ship_point(ship) if ship is not None else None
    for m in g.mines:
        if m[3] == 0:
            continue
        m[3] -= 1
        if now is not None and flying(g) and g.invuln == 0 and shot_hits(m[0:3], m[0:3], g.ship_at, now):
            m[3] = 0
            g.score += SCORE_SHOT
            kill_ship(g, ship)


def smart_bomb(g: Game, ship) -> None:
    """A smart bomb (Planetoid's smartbomb, detonate, bombscreen), if one is left: every raider
    and foe within SMART_RANGE of the ship (each coordinate, then the distance) destroyed as if
    shot (scored; a captive let fall), twice, as Planetoid's two passes (so a pod's swarmers
    too), raiders then foes by slot; the mines there gone; the background white BLAST_FRAMES."""
    if g.bombs == 0:
        return
    g.bombs -= 1
    g.blast = BLAST_FRAMES
    at = ship_point(ship)
    near = lambda p: near_ship(p, at)                    # noqa: E731

    for _ in range(2):
        for r in g.raiders:
            if r.state != FREE and near(position(r)):
                kill_raider(g, r)
        for j, f in enumerate(g.foes):
            if f[0] != FREE_FOE and near(foe_position(f)):
                kill_foe(g, j)
    for m in g.mines:
        if m[3] and near(m[0:3]):
            m[3] = 0


def near_ship(p, at) -> bool:
    """Is the point p within SMART_RANGE of the ship's, at (each coordinate, then the distance)?"""
    off = [a - b for a, b in zip(p, at)]
    return all(abs(c) < SMART_RANGE for c in off) and dot28(off, off) < SMART_RANGE2


def music_frame(g: Game, ship) -> None:
    """The nearest mothership's closeness, for its throb (near_of), and the nearest carrier's,
    for its whine (whine_of; docs/music-5000.md)."""
    g.near = near_of(g, ship)
    g.whine, g.whine_alt, g.whine_pan = whine_of(g, ship)


def whine_of(g: Game, ship) -> tuple[int, int, int]:
    """The nearest raider carrying a human (none, or from the planet lost: 0, 0, 0): its
    closeness, 0 (WHINE_FAR or farther) to 63 (WHINE_CLOSE or nearer), smoothstepped; its
    height, 0 (1 R or lower) to 63 (WHINE_TOP); its side, 0 (left) to 6 (right): round((s + 1) 3),
    s the sine of its bearing off the ship's heading, counted against the thresholds (no
    divide)."""
    if ship is None or g.phase >= BEAMS:
        return 0, 0, 0
    _, side, _ = ship_axes(ship)
    at = ship_point(ship)
    best = None
    for r in g.raiders:
        if r.state != FREE and r.carrying >= 0:
            off = [a - b for a, b in zip(position(r), at)]
            if all(abs(c) < WHINE_FAR for c in off):
                d = isqrt(dot28(off, off))
                if d < (best[0] if best else WHINE_FAR):
                    best = (d, r, off)
    if best is None:
        return 0, 0, 0
    d, r, off = best
    k = NEAR_SMOOTH[min(63, m16(WHINE_FAR - d, WHINE_K) >> 16)]
    a = (r.alt >> 4) - S
    alt = 0 if a <= 0 else min(63, m16(min(a, 32767), WHINE_ALT_K) >> 16)
    sd = dot28(off, side) >> 14
    pan = sum(1 for i in range(1, 7) if 6 * sd >= (2 * i - 7) * d)
    return k, alt, pan


def near_of(g: Game, ship) -> int:
    """The nearest present mothership's closeness to the ship, 0 (NEAR_FAR or farther) to 63
    (NEAR_CLOSE or nearer), smoothstepped; 0 from the planet lost (the battle has its own)."""
    if ship is None or g.phase >= BEAMS:
        return 0
    at = ship_point(ship)
    best = NEAR_FAR
    for m in range(len(g.present)):
        if g.present[m]:
            off = [a - b for a, b in zip(g.ms_centre[m], at)]
            if all(abs(c) < NEAR_FAR for c in off):
                best = min(best, isqrt(dot28(off, off)))
    if best >= NEAR_FAR:
        return 0
    q = min(63, m16(NEAR_FAR - best, NEAR_K) >> 16)
    return NEAR_SMOOTH[q]


def music_byte(g: Game) -> int:
    """The music's piece for the host (objects_ref's MUSIC line): flight's (no music: the board
    the throb's); the planet lost, hushed (faded out, then silent) until the beams fire (CLOSE_IN,
    issue #18), then the battle's."""
    if g.phase == BEAMS and g.phase_t <= CLOSE_IN:
        return MUSIC_HUSH
    return MUSIC_BATTLE if g.phase >= BEAMS else MUSIC_FLIGHT


def kill_foe(g: Game, j: int) -> None:
    """Foe j destroyed (the prototype's killFoe): the raiders' sounds, its burst (a pod's red,
    magenta and white), Planetoid's score; a pod, however it dies, releases 5-12 swarmers where
    it was, sprayed out in a cone away from the ship (spray_axes, within SWARM_CONE of straight
    away, issue #6; a random way if the ship is straight above), rushing once 0.25 rad from the
    ship (into free slots: the rest are lost)."""
    f = g.foes[j]
    kind = f[0]
    g.sounds |= 1 << SND_HIT | 1 << SND_EXPLODE
    p = foe_position(f)
    explode(g, [c * 16 for c in p], *(POD_BURST if kind == POD else FOE_BURST))
    g.score += FOE_SCORES[kind]
    d, alt, ground = tuple(f[1:4]), f[7], f[11]
    f[:] = [0] * FOE_WORDS
    if kind == POD:
        axes = spray_axes(g, d)
        n = POD_SWARM_MIN + (rand(g) >> 29 & POD_SWARM_MASK)
        for _ in range(n):
            k = launch_foe(g, SWARMER, d, alt)
            if k < 0:
                break
            g.foes[k][11] = ground
            if axes is not None:                    # sprayed out in a cone away from the ship
                a = rand_range(g, -SWARM_CONE, SWARM_CONE)
                cs, sn = cos16(a), sin16(a)
                g.foes[k][4:7] = [(m16(x, cs) + m16(y, sn)) >> 14 for x, y in zip(*axes)]


def spray_axes(g: Game, d):
    """A pod's swarmers' cone (issue #6), the pod at d (1.14): (away, side), the way straight away
    from the ship (where it was last frame, ship_at) across d, and across both (d x away), 1.14;
    None if the ship is straight above it (or nowhere yet)."""
    p = g.ship_at
    c = dot28(p, d) >> 14
    w = [(m16(c, b) >> 14) - a for a, b in zip(p, d)]
    n = isqrt(dot28(w, w))
    if n == 0:
        return None
    a = [idiv(x << 14, n, 15) for x in w]
    side = [(m16(d[1], a[2]) - m16(d[2], a[1])) >> 14, (m16(d[2], a[0]) - m16(d[0], a[2])) >> 14,
            (m16(d[0], a[1]) - m16(d[1], a[0])) >> 14]
    return a, side


def kill_ship(g: Game, ship) -> None:
    """The ship destroyed: its death begins (DEAD_FRAMES); its shrapnel's velocities, as
    Planetoid's init_dxy for the ship (2-9 across, 10-73 up or down, each times 8, with a
    random sign: 1/256ths of a byte column or row at 50 Hz, so 1/64ths of a pixel or row
    a frame at 12.5), each from one random word."""
    g.shrap_at = ship_point(ship)
    for b in g.shrap:
        r = rand(g)
        vx, vy = (((r >> 28) & 7) + 2) * 8, (((r >> 21) & 63) + 10) * 8
        b[0] = -vx if r & 1 << 27 else vx
        b[1] = -vy if r & 1 << 20 else vy
    g.dead = DEAD_FRAMES
    g.lives -= 1
    if g.cargo >= 0:
        i, g.cargo = g.cargo, -1
        g.humans[i] = FALLING
        g.hd[i] = tuple(c >> 14 for c in ship.u)
        g.hr[i] = g.hdrop[i] = ship.alt
        g.hv[i] = 0


def crash_ship(g: Game, ship) -> None:
    """The ship flown into the terrain (or a mothership): destroyed (kill_ship), but bursting at once, its
    shrapnel flying this frame, the burst's sound with it: no white frame, no flashing."""
    kill_ship(g, ship)
    g.dead = SHRAP_START
    g.sounds |= 1 << SND_SHIP


def human_point(g: Game, i: int) -> tuple:
    """Where a human is, world units."""
    a = g.hr[i] >> 4
    return tuple(m16(c, a) >> 14 for c in g.hd[i])


def ship_axes(ship) -> tuple:
    """The ship's frame: forward h, side (h x u), up u, 1.14."""
    u = tuple(c >> 14 for c in ship.u)
    h = tuple(c >> 14 for c in ship.h)
    side = ((h[1] * u[2] - h[2] * u[1]) >> 14, (h[2] * u[0] - h[0] * u[2]) >> 14, (h[0] * u[1] - h[1] * u[0]) >> 14)
    return h, side, u


def ship_frame_offset(ship, p) -> tuple:
    """A point's offset from the ship in its frame (forward, side, up), world units."""
    rel = [a - b for a, b in zip(p, ship_point(ship))]
    return tuple(dot28(rel, axis) >> 14 for axis in ship_axes(ship))


def in_tractor(ship, i: int, g: Game) -> bool:
    """Is human i in the tractor beam's cone under the ship?"""
    rel = [a - b for a, b in zip(human_point(g, i), ship_point(ship))]
    u = tuple(c >> 14 for c in ship.u)
    below = -(dot28(rel, u) >> 14)
    if below < -TRACTOR_CAPTURE or below > TRACTOR_RANGE:
        return False
    lat = [r + (m16(uc, below) >> 14) for r, uc in zip(rel, u)]
    reach = TRACTOR_BASE + (m16(max(0, below), TRACTOR_TAN) >> 14)
    return dot28(lat, lat) <= m16(reach, reach)


def human_reeled(g: Game, ship, i: int) -> None:
    """A human in the tractor beam: held in the ship's frame and reeled in; caught as cargo
    within TRACTOR_CAPTURE (+500, and its popup); let fall if the ship is destroyed."""
    if ship is None or not flying(g):
        g.humans[i] = FALLING
        g.hdrop[i] = g.hr[i]
        g.hv[i] = 0
        return
    k = g.hk[i]
    d0 = isqrt(dot28(k, k))
    d1 = max(0, d0 - TRACTOR_PULL)
    k = tuple(idiv(m16(c, d1), d0, 15) for c in k) if d0 > 0 else (0, 0, 0)
    g.hk[i] = k
    h, side, u = ship_axes(ship)
    p = [sp + ((m16(hc, k[0]) + m16(sc, k[1]) + m16(uc, k[2])) >> 14)
         for sp, hc, sc, uc in zip(ship_point(ship), h, side, u)]
    r = isqrt(dot28(p, p))
    g.hr[i] = r * 16
    g.hd[i] = tuple(idiv(c << 14, r, 15) for c in p)
    if d1 < TRACTOR_CAPTURE:
        g.humans[i] = CARGO
        g.cargo = i
        g.score += SCORE_CAUGHT
        popup(g, i, P500)
        g.sounds |= 1 << SND_CAUGHT


def popup(g: Game, i: int, kind: int) -> None:
    """Planetoid's floating score, POPUP_UP above human i, into the first free slot (none
    free: none, as in Planetoid)."""
    for p in g.popups:
        if p[4] == 0:
            a = (g.hr[i] >> 4) + POPUP_UP
            p[0:5] = [m16(c, a) >> 14 for c in g.hd[i]] + [kind, POPUP_FRAMES]
            return


def kill_raider(g: Game, r: Raider) -> None:
    g.sounds |= 1 << SND_HIT | 1 << SND_EXPLODE
    explode(g, [c * 16 for c in position(r)], *RAIDER_BURST)
    g.score += SCORE_RAIDER
    if r.carrying >= 0:
        i = r.carrying
        g.humans[i] = FALLING
        g.hd[i] = tuple(r.d)
        g.hr[i] = g.hdrop[i] = r.alt - HOVER
        g.hv[i] = 0
    r.state, r.target, r.carrying = FREE, -1, -1


def human_falls(g: Game, world: World, i: int) -> None:
    ground = terrain_at(g, world, g.hd[i]) * 16
    g.hv[i] = min(FALL_TERMINAL, g.hv[i] + FALL_ACCEL)
    g.hr[i] -= g.hv[i]
    if g.hr[i] <= ground:
        if g.hdrop[i] - ground > SAFE_DROP:
            g.humans[i] = LOST
            g.lost += 1
            g.sounds |= 1 << SND_EXPLODE
            explode(g, [m16(c, ground >> 4) >> 14 << 4 for c in g.hd[i]], *HUMAN_BURST)
        else:
            g.humans[i] = MOVED
            g.hr[i] = ground
            g.score += SCORE_LANDED
            popup(g, i, P250)
            g.sounds |= 1 << SND_LANDED


def explode(g: Game, p16, colours, n: int, base: int) -> None:
    """n particles from p16 (sixteenths of world units) in random directions, at base (a
    frame) times 0.4 to 1.4, living 8 to 13 frames, coloured in turn; into free slots."""
    for k in range(n):
        slot = next((p for p in g.particles if p[6] == 0), None)
        if slot is None:
            return
        v = [(rand(g) >> 17) - 16384 for _ in range(3)]
        nn = isqrt(dot28(v, v))
        if nn == 0:
            v, nn = [16384, 0, 0], 16384
        u = [idiv(c << 14, nn, 15) for c in v]
        spd = (m16(base, 13107) + m16(base, rand(g) >> 17)) >> 15
        slot[:] = [*p16, *[m16(c, spd) >> 14 for c in u], 8 + (m16(rand(g) >> 17, 6) >> 15), colours[k % len(colours)]]


def raider_frame(g: Game, world: World, k: int, r: Raider, ship=None) -> None:
    plan = plan_of(world, g.level)
    r.phase = r.phase + 1 if r.phase < len(BOB) - 1 else 0
    if (g.frame3 + k) % GROUND_EVERY == 0:
        r.ground = terrain_at(g, world, r.d) * 16
    cruise = max(r.ground + CLEAR, CRUISE)
    if r.state == ESCORT:
        if ship is not None:
            escort_moves(g, r, ship)
    elif r.state in (SEEK, PATROL):
        if r.target < 0 or g.humans[r.target] not in (GROUND, MOVED):
            r.target = nearest_free(g, k, r.d)
            r.state = SEEK if r.target >= 0 else PATROL
        if r.target >= 0:
            hd = g.hd[r.target]
            r.d = towards(r.d, hd, plan.seek)
            c28 = dot28(r.d, hd)
            hover = g.hr[r.target] + HOVER
            r.alt = clamp_step(hover if c28 > NEAR_COS28 else cruise, r.alt, plan.climb)
            if c28 > TAKE_COS28 and abs(r.alt - hover) < HOVER:
                r.state, r.carrying = ABDUCT, r.target
                g.humans[r.target] = CARRIED
                r.target = -1
        else:
            if r.wander == (0, 0, 0) or rand(g) < WANDER_CHANCE:
                r.wander = wander_from(g, r.d)
            r.d = towards(r.d, r.wander, plan.patrol)
            r.alt = clamp_step(cruise, r.alt, CLIMB)
    elif r.state == ABDUCT:
        m = nearest_ship(g, world, r.d)
        r.d = towards(r.d, g.ms_d[m], plan.carry)
        dock = g.ms_dock[m]
        r.alt = clamp_step(g.ms_dockh[m], r.alt, plan.carry_climb)
        off = [a - b for a, b in zip(position(r), dock)]
        if dot28(off, off) < DOCK2:
            g.humans[r.carrying] = LOST
            g.lost += 1
            r.state, r.carrying = FREE, -1
            return
    r.alt = max(r.alt, r.ground + HOVER)


def nearest_ship(g: Game, world: World, d) -> int:
    """The nearest mothership present (the first of equals); none present (a carrier left
    over, as in the tests), the nearest of all."""
    ships = present_ships(g) or range(len(g.ms_d))
    return max(ships, key=lambda j: (dot28(g.ms_d[j], d), -j))


def nearest_free(g: Game, k: int, d) -> int:
    """The nearest human on the ground that no other raider seeks (the first of equals), or -1."""
    taken = {o.target for j, o in enumerate(g.raiders) if j != k and o.state != FREE}
    best, best_c = -1, None
    for i in range(len(g.humans)):
        if g.humans[i] not in (GROUND, MOVED) or i in taken:
            continue
        c = dot28(g.hd[i], d)
        if best_c is None or c > best_c:
            best, best_c = i, c
    return best


def wander_from(g: Game, d) -> tuple:
    """A direction about 0.5 rad from d, at random: d plus a random vector (each coordinate in
    [-1/4, 1/4)), renormalised by a square root."""
    v = [dk + ((rand(g) >> 18) - (1 << 13)) // 2 for dk in d]
    n = isqrt(dot28(v, v))
    return tuple(idiv(c << 14, n, 15) for c in v)


def position(r: Raider) -> tuple:
    """Where a raider is, world units."""
    a = r.alt >> 4
    return tuple(m16(c, a) >> 14 for c in r.d)


# ---- the game's block, as arm/game.s keeps it (words)
NSHIPS = 4
NHUMANS = 24
RAIDER_WORDS = 12               # state, d (3), alt, target, carrying, phase, ground, wander (3)
PARTICLE_WORDS = 8              # x, y, z, vx, vy, vz, life, colour
BLOCK = dict(RNG=0, FRAME=4, FRAME3=8, LOST=12, SCORE=16, DEAD=20, INVULN=24, LIVES=28, SHOWN=32,
             COOL=36, CARGO=40, SAVED=44, HUD=48, PREV_KEYS=52, SPAWN=56)
BLOCK["HUMANS"] = BLOCK["SPAWN"] + 4 * NSHIPS
BLOCK["HD"] = BLOCK["HUMANS"] + 4 * NHUMANS
BLOCK["HR"] = BLOCK["HD"] + 12 * NHUMANS
BLOCK["HV"] = BLOCK["HR"] + 4 * NHUMANS
BLOCK["HDROP"] = BLOCK["HV"] + 4 * NHUMANS
BLOCK["HK"] = BLOCK["HDROP"] + 4 * NHUMANS


# a level's plan as arm/game.s keeps it (words): ships, interval, complements (NSHIPS), first
# launches (NSHIPS), the seek, carry and patrol steps (3 each), climb, carry climb, shoot,
# shot speed
PLAN_AT = dict(SHIPS=0, INTERVAL=1, LEFT=2, FIRST=2 + NSHIPS, SEEK=2 + 2 * NSHIPS, CARRY=5 + 2 * NSHIPS,
               PATROL=8 + 2 * NSHIPS, CLIMB=11 + 2 * NSHIPS, CARRY_CLIMB=12 + 2 * NSHIPS, SHOOT=13 + 2 * NSHIPS,
               SHOT_SPEED=14 + 2 * NSHIPS, BOMBERS=15 + 2 * NSHIPS, PODS=16 + 2 * NSHIPS, BOMB_STEP=17 + 2 * NSHIPS,
               POD_STEP=19 + 2 * NSHIPS, SWARM_STEP=21 + 2 * NSHIPS, MINE_LIFE=23 + 2 * NSHIPS)
PLAN_WORDS = 24 + 2 * NSHIPS


def plan_words(p: Plan) -> list[int]:
    return [p.ships, p.interval, *p.left, *p.first, *p.seek, *p.carry, *p.patrol, p.climb, p.carry_climb,
            p.shoot, p.shot_speed, p.bombers, p.pods, *p.bomb_step, *p.pod_step, *p.swarm_step, p.mine_life]


def arm_immediate(v: int) -> bool:
    """Is v an ARM data-processing immediate (8 bits rotated right by an even amount)?"""
    return any(((v << r | v >> (32 - r)) & 0xFFFFFFFF) < 256 for r in range(0, 32, 2))


def section(after: int) -> int:
    """The first word offset from ``after`` that the ARM can add as an immediate."""
    while not arm_immediate(after):
        after += 4
    return after


BLOCK["RAIDERS"] = section(BLOCK["HK"] + 12 * NHUMANS)
BLOCK["PARTICLES"] = section(BLOCK["RAIDERS"] + 4 * RAIDER_WORDS * MAX_RAIDERS)
BLOCK["POPUPS"] = section(BLOCK["PARTICLES"] + 4 * PARTICLE_WORDS * MAX_PARTICLES)
BLOCK["SHRAP_AT"] = section(BLOCK["POPUPS"] + 4 * POPUP_WORDS * MAX_POPUPS)
BLOCK["SHRAP"] = section(BLOCK["SHRAP_AT"] + 12)
BLOCK["BEAMS"] = section(BLOCK["SHRAP"] + 8 * NSHRAP)
BLOCK["SOUNDS"] = section(BLOCK["BEAMS"] + 4 * BEAM_WORDS * MAX_BEAMS)
BLOCK["LEVEL"] = section(BLOCK["SOUNDS"] + 4)
_LEVEL_WORDS = ("PHASE", "PHASE_T", "NEXT_LIFE", "MEN", "TALLIED", "BONUS", "LEVEL_T", "BAIT_T", "GONE", "SHIFT",
                "NEW_PLANET", "DEBRIS", "BOMBS", "BLAST", "NEAR", "WHINE", "WHINE_ALT", "WHINE_PAN")
for _k, _name in enumerate(_LEVEL_WORDS):
    BLOCK[_name] = BLOCK["LEVEL"] + 4 * (_k + 1)
BLOCK["LEFT"] = section(BLOCK[_LEVEL_WORDS[-1]] + 4)
BLOCK["PRESENT"] = section(BLOCK["LEFT"] + 4 * NSHIPS)
BLOCK["SEEN"] = section(BLOCK["PRESENT"] + 4 * NSHIPS)
BLOCK["SHOTS"] = section(BLOCK["SEEN"] + 4 * NSEEN)
BLOCK["SHIP_AT"] = section(BLOCK["SHOTS"] + 4 * SHOT_WORDS * MAX_SHOTS)
BLOCK["FOES"] = section(BLOCK["SHIP_AT"] + 12)
BLOCK["MINES"] = section(BLOCK["FOES"] + 4 * FOE_WORDS * MAX_FOES)
SHIP_WORDS = 10                 # a mothership's station (as game.s g_ships): direction (1.14), dock (world
GEOM_WORDS = 53                 # units), dock height (A16), centre (world); its octahedron (motherships.s)
BLOCK["SHIPS"] = section(BLOCK["MINES"] + 4 * MINE_WORDS * MAX_MINES)
BLOCK["MSGEOM"] = section(BLOCK["SHIPS"] + 4 * SHIP_WORDS * NSHIPS)
BLOCK["HP"] = section(BLOCK["MSGEOM"] + 4 * GEOM_WORDS * NSHIPS)
BLOCK["FOOT"] = section(BLOCK["HP"] + 4 * NSHIPS)
BLOCK["FLASH"] = section(BLOCK["FOOT"] + 4 * NSHIPS)
BLOCK["WHITE"] = section(BLOCK["FLASH"] + 4 * NSHIPS)
BLOCK["WRECK"] = section(BLOCK["WHITE"] + 4 * NSHIPS)
BLOCK["WSEGS"] = section(BLOCK["WRECK"] + 4 * NSHIPS)
BLOCK["MSH"] = section(BLOCK["WSEGS"] + 4 * WRECK_WORDS * WRECK_EDGES * NSHIPS)
BLOCK["SWEEP"] = section(BLOCK["MSH"] + 12 * NSHIPS)
BLOCK_BYTES = BLOCK["SWEEP"] + 4 * SWEEP_WORDS * NSHIPS
# (the level's scalars are only loaded and stored, at offsets: the rest are added too)
_SCALARS = _LEVEL_WORDS
assert all(arm_immediate(v) for k, v in BLOCK.items() if k not in _SCALARS)
assert all(BLOCK[k] < 4096 for k in _SCALARS)


def block_words(g: Game) -> list[int]:
    out = [g.rng - (1 << 32) if g.rng >= 1 << 31 else g.rng, g.frame, g.frame3, g.lost, g.score, g.dead,
           g.invuln, g.lives, g.shown, g.cool, g.cargo, g.saved, g.hud, g.prev_keys,
           *g.spawn, *g.humans,
           *[c for d in g.hd for c in d], *g.hr, *g.hv, *g.hdrop, *[c for k in g.hk for c in k]]
    out += [0] * (BLOCK["RAIDERS"] // 4 - len(out))
    for r in g.raiders:
        out += [r.state, *r.d, r.alt, r.target, r.carrying, r.phase, r.ground, *r.wander]
    out += [0] * (BLOCK["PARTICLES"] // 4 - len(out))
    for p in g.particles:
        out += p
    out += [0] * (BLOCK["POPUPS"] // 4 - len(out))
    for p in g.popups:
        out += p
    out += [0] * (BLOCK["SHRAP_AT"] // 4 - len(out))
    out += list(g.shrap_at)
    out += [0] * (BLOCK["SHRAP"] // 4 - len(out))
    for b in g.shrap:
        out += b
    out += [0] * (BLOCK["BEAMS"] // 4 - len(out))
    for b in g.beams:
        out += b
    out += [0] * (BLOCK["SOUNDS"] // 4 - len(out))
    out.append(g.sounds)
    out += [0] * (BLOCK["LEVEL"] // 4 - len(out))
    out += [g.level, g.phase, g.phase_t, g.next_life, g.men, g.tallied, g.bonus, g.level_t, g.bait_t, g.gone,
            g.shift, g.new_planet, g.debris, g.bombs, g.blast, g.near, g.whine, g.whine_alt, g.whine_pan]
    out += [0] * (BLOCK["LEFT"] // 4 - len(out))
    out += g.left
    out += [0] * (BLOCK["PRESENT"] // 4 - len(out))
    out += g.present
    out += [0] * (BLOCK["SEEN"] // 4 - len(out))
    out += g.seen
    out += [0] * (BLOCK["SHOTS"] // 4 - len(out))
    for b in g.shots:
        out += b
    out += [0] * (BLOCK["SHIP_AT"] // 4 - len(out))
    out += list(g.ship_at)
    out += [0] * (BLOCK["FOES"] // 4 - len(out))
    for f in g.foes:
        out += f
    out += [0] * (BLOCK["MINES"] // 4 - len(out))
    for m in g.mines:
        out += m
    out += [0] * (BLOCK["SHIPS"] // 4 - len(out))
    for m in range(NSHIPS):
        out += [*g.ms_d[m], *g.ms_dock[m], g.ms_dockh[m], *g.ms_centre[m]]
    out += [0] * (BLOCK["MSGEOM"] // 4 - len(out))
    for w in g.ms_geom:
        out += w
    out += [0] * (BLOCK["HP"] // 4 - len(out))
    out += g.hp
    out += [0] * (BLOCK["FOOT"] // 4 - len(out))
    out += g.foot
    out += [0] * (BLOCK["FLASH"] // 4 - len(out))
    out += g.flash
    out += [0] * (BLOCK["WHITE"] // 4 - len(out))
    out += g.white
    out += [0] * (BLOCK["WRECK"] // 4 - len(out))
    out += g.wreck
    out += [0] * (BLOCK["WSEGS"] // 4 - len(out))
    for sg in g.wsegs:
        out += sg
    out += [0] * (BLOCK["MSH"] // 4 - len(out))
    for h in g.ms_h:
        out += h
    out += [0] * (BLOCK["SWEEP"] // 4 - len(out))
    for sw in g.sweep:
        out += sw
    return out


def game_from_words(words: list[int]) -> Game:
    at = lambda name: BLOCK[name] // 4
    n = NHUMANS
    g = Game(rng=words[0] & 0xFFFFFFFF, frame=words[1], frame3=words[2], lost=words[3], score=words[4],
             dead=words[5], invuln=words[6], lives=words[7], shown=words[8], cool=words[9], cargo=words[10],
             saved=words[11], hud=words[12], prev_keys=words[13],
             spawn=list(words[at("SPAWN"):at("SPAWN") + NSHIPS]), humans=list(words[at("HUMANS"):at("HUMANS") + n]),
             hd=[tuple(words[at("HD") + 3 * i:at("HD") + 3 * i + 3]) for i in range(n)],
             hr=list(words[at("HR"):at("HR") + n]), hv=list(words[at("HV"):at("HV") + n]),
             hdrop=list(words[at("HDROP"):at("HDROP") + n]),
             hk=[tuple(words[at("HK") + 3 * i:at("HK") + 3 * i + 3]) for i in range(n)])
    k = at("RAIDERS")
    for _ in range(MAX_RAIDERS):
        w = words[k:k + RAIDER_WORDS]
        g.raiders.append(Raider(w[0], tuple(w[1:4]), w[4], w[5], w[6], w[7], w[8], tuple(w[9:12])))
        k += RAIDER_WORDS
    for _ in range(MAX_PARTICLES):
        g.particles.append(list(words[k:k + PARTICLE_WORDS]))
        k += PARTICLE_WORDS
    k = at("POPUPS")
    for _ in range(MAX_POPUPS):
        g.popups.append(list(words[k:k + POPUP_WORDS]))
        k += POPUP_WORDS
    g.shrap_at = tuple(words[at("SHRAP_AT"):at("SHRAP_AT") + 3])
    k = at("SHRAP")
    g.shrap = [list(words[k + 2 * j:k + 2 * j + 2]) for j in range(NSHRAP)]
    k = at("BEAMS")
    g.beams = [list(words[k + BEAM_WORDS * j:k + BEAM_WORDS * (j + 1)]) for j in range(MAX_BEAMS)]
    g.sounds = words[at("SOUNDS")]
    (g.level, g.phase, g.phase_t, g.next_life, g.men, g.tallied, g.bonus, g.level_t,
     g.bait_t, g.gone, g.shift, g.new_planet, g.debris, g.bombs, g.blast,
     g.near, g.whine, g.whine_alt, g.whine_pan) = words[at("LEVEL"):at("LEVEL") + 19]
    g.left = list(words[at("LEFT"):at("LEFT") + NSHIPS])
    g.present = list(words[at("PRESENT"):at("PRESENT") + NSHIPS])
    g.seen = list(words[at("SEEN"):at("SEEN") + NSEEN])
    k = at("SHOTS")
    g.shots = [list(words[k + SHOT_WORDS * j:k + SHOT_WORDS * (j + 1)]) for j in range(MAX_SHOTS)]
    g.ship_at = tuple(words[at("SHIP_AT"):at("SHIP_AT") + 3])
    k = at("FOES")
    g.foes = [list(words[k + FOE_WORDS * j:k + FOE_WORDS * (j + 1)]) for j in range(MAX_FOES)]
    k = at("MINES")
    g.mines = [list(words[k + MINE_WORDS * j:k + MINE_WORDS * (j + 1)]) for j in range(MAX_MINES)]
    for m in range(NSHIPS):
        w = words[at("SHIPS") + SHIP_WORDS * m:at("SHIPS") + SHIP_WORDS * (m + 1)]
        g.ms_d.append(tuple(w[0:3]))
        g.ms_dock.append(tuple(w[3:6]))
        g.ms_dockh.append(w[6])
        g.ms_centre.append(tuple(w[7:10]))
        g.ms_geom.append(list(words[at("MSGEOM") + GEOM_WORDS * m:at("MSGEOM") + GEOM_WORDS * (m + 1)]))
    g.hp = list(words[at("HP"):at("HP") + NSHIPS])
    g.foot = list(words[at("FOOT"):at("FOOT") + NSHIPS])
    g.flash = list(words[at("FLASH"):at("FLASH") + NSHIPS])
    g.white = list(words[at("WHITE"):at("WHITE") + NSHIPS])
    g.wreck = list(words[at("WRECK"):at("WRECK") + NSHIPS])
    k = at("WSEGS")
    g.wsegs = [list(words[k + WRECK_WORDS * j:k + WRECK_WORDS * (j + 1)]) for j in range(WRECK_EDGES * NSHIPS)]
    k = at("MSH")
    g.ms_h = [tuple(words[k + 3 * m:k + 3 * m + 3]) for m in range(NSHIPS)]
    k = at("SWEEP")
    g.sweep = [list(words[k + SWEEP_WORDS * m:k + SWEEP_WORDS * (m + 1)]) for m in range(NSHIPS)]
    return g


def write_asm_tables(dirpath, world: World) -> None:
    """game-tables.s for arm/game.s: the constants (game-equates.s, which the other files
    include alone), the motherships (direction 1.14, dock world units, dock height A16, centre
    world units; their octahedra), the levels' plans, the humans' starts, the bob, the bursts,
    the foes' scores, the sines (global), the faces, the stations' spread, the escorts' first
    launches."""
    from pathlib import Path
    q = lambda v: ", ".join(str(c) for c in v)
    lines = ["@ Generated by phgame.game_ref.write_asm_tables: do not edit."]
    consts = dict(MAX_RAIDERS=MAX_RAIDERS, BUSY_FROM=BUSY_FROM, EARLY_RAIDERS=EARLY_RAIDERS, EARLY_FOES=EARLY_FOES, NSHIPS=len(world.ms_dirs), NHUMANS=len(world.humans),
                  RAIDER_BYTES=4 * RAIDER_WORDS, CLIMB=CLIMB, CRUISE=CRUISE,
                  CLEAR=CLEAR, HOVER=HOVER, NEAR_COS28=NEAR_COS28, TAKE_COS28=TAKE_COS28, DOCK2=DOCK2,
                  WANDER_CHANCE=WANDER_CHANCE, GROUND_EVERY=GROUND_EVERY, NBOB=len(BOB),
                  EXTRA_LIFE=EXTRA_LIFE, ARRIVE=ARRIVE, ATTACK=ATTACK, DEPART=DEPART, TALLY=TALLY,
                  WARP_FRAMES=WARP_FRAMES, TALLY_PAUSE=TALLY_PAUSE, EMPTY_LAUNCH=EMPTY_LAUNCH, NPLANS=NPLANS, PLAN_BYTES=4 * PLAN_WORDS,
                  **{f"PL_{k}": 4 * v for k, v in PLAN_AT.items()}, SND_REWARD=SND_REWARD,
                  BEAM_WORDS=BEAM_WORDS, POPUP_WORDS=POPUP_WORDS, PARTICLE_WORDS=PARTICLE_WORDS,
                  DEAD_FRAMES=DEAD_FRAMES, INVULN_FRAMES=INVULN_FRAMES, RESPAWN_ALT=RESPAWN_ALT,
                  RESPAWN_CLEAR=RESPAWN_CLEAR, SCATTER_NEAR28=SCATTER_NEAR28, SHIP_HIT2=SHIP_HIT2, FALL_ACCEL=FALL_ACCEL,
                  FALL_TERMINAL=FALL_TERMINAL, SAFE_DROP=SAFE_DROP, SCORE_RAIDER=SCORE_RAIDER,
                  MAX_PARTICLES=MAX_PARTICLES, PARTICLE_BYTES=4 * PARTICLE_WORDS,
                  KEY_FIRE=KEY_FIRE, KEY_HUD=KEY_HUD, KEY_BOMB=KEY_BOMB, SMART_BOMBS=SMART_BOMBS,
                  SMART_RANGE=SMART_RANGE, SMART_RANGE2=SMART_RANGE2, BLAST_FRAMES=BLAST_FRAMES,
                  MUSIC_FLIGHT=MUSIC_FLIGHT, MUSIC_BATTLE=MUSIC_BATTLE, MUSIC_HUSH=MUSIC_HUSH,
                  NEAR_FAR=NEAR_FAR, NEAR_CLOSE=NEAR_CLOSE, NEAR_K=NEAR_K,
                  WHINE_FAR=WHINE_FAR, WHINE_K=WHINE_K, WHINE_ALT_K=WHINE_ALT_K,
                  LASER_COOL=LASER_COOL, MAX_BEAMS=MAX_BEAMS,
                  BEAM_BYTES=4 * BEAM_WORDS, HEAD_STEP=HEAD_STEP, TAIL_STEP=TAIL_STEP,
                  LASER_SAMPLES=LASER_SAMPLES, LASER_REFINE=LASER_REFINE, LASER_HIT2=LASER_HIT2,
                  LASER_COS=LASER_COS, LASER_SIN=LASER_SIN, LASER_LEN=LASER_LEN, LASER_BIAS=LASER_BIAS,
                  FL_LANDED=_F().BLOCK["LANDED"], FL_AIM=_F().BLOCK["AIM"],
                  GROUND=GROUND, CARRIED=CARRIED, LOST=LOST, FALLING=FALLING, MOVED=MOVED, TRACTOR=TRACTOR,
                  CARGO=CARGO, SCORE_CAUGHT=SCORE_CAUGHT, SCORE_DELIVERED=SCORE_DELIVERED,
                  SCORE_LANDED=SCORE_LANDED, SND_START=SND_START, SND_HIT=SND_HIT, SND_LASER=SND_LASER,
                  SND_WARP=SND_WARP, SND_EXPLODE=SND_EXPLODE, SND_SHIP=SND_SHIP, SND_CAUGHT=SND_CAUGHT,
                  SND_LANDED=SND_LANDED, NSHRAP=NSHRAP, SHRAP_START=SHRAP_START, MAX_POPUPS=MAX_POPUPS, POPUP_BYTES=4 * POPUP_WORDS,
                  POPUP_FRAMES=POPUP_FRAMES, POPUP_UP=POPUP_UP, P250=P250, P500=P500,
                  TRACTOR_RANGE=TRACTOR_RANGE, TRACTOR_TAN=TRACTOR_TAN, TRACTOR_BASE=TRACTOR_BASE,
                  TRACTOR_PULL=TRACTOR_PULL, TRACTOR_CAPTURE=TRACTOR_CAPTURE, CARGO_BELOW=CARGO_BELOW,
                  DELIVER=DELIVER, MAX_SHOTS=MAX_SHOTS, SHOT_BYTES=4 * SHOT_WORDS, SHOT_LIFE=SHOT_LIFE,
                  SHOT_ODDS=SHOT_ODDS, MISS_MIN=MISS_MIN, MISS_SPAN=MISS_SPAN,
                  SHOT_RANGE=SHOT_RANGE, SHOT_RANGE2=SHOT_RANGE2, SHOT_HIT2=SHOT_HIT2,
                  SHOT_NEAR=SHOT_NEAR, SHOT_FAR=SHOT_FAR, SCORE_SHOT=SCORE_SHOT, SHIP_V_K=SHIP_V_K,
                  SND_FIRE=SND_FIRE, SND_SWARMER=SND_SWARMER, SND_CLUNK=SND_CLUNK, HULL2=HULL2, SHIP_HULL=SHIP_HULL, HULL_NEAR=HULL_NEAR, NSEEN=NSEEN, MAX_FOES=MAX_FOES,
                  FOE_BYTES=4 * FOE_WORDS, **{f"F_{k}": 4 * v for k, v in FOE_AT.items()},
                  BOMBER=BOMBER, POD=POD, SWARMER=SWARMER, BAITER=BAITER, FOE_CLEAR=FOE_CLEAR,
                  FOE_LOW=FOE_LOW, FOE_SPAN=FOE_SPAN, POD_LOW=POD_LOW, POD_SPAN=POD_SPAN, BOMB_AMP=BOMB_AMP,
                  BOMB_PH=BOMB_PH, SWARM_AMP=SWARM_AMP, SWARM_PH=SWARM_PH, SWARM_CLIMB=SWARM_CLIMB,
                  SWARM_NEAR28=SWARM_NEAR28, SWARM_TURN28=SWARM_TURN28, POD_SWARM_MIN=POD_SWARM_MIN, SWARM_CONE=SWARM_CONE,
                  POD_SWARM_MASK=POD_SWARM_MASK, MAX_MINES=MAX_MINES, MINE_BYTES=4 * MINE_WORDS,
                  MINE_ODDS=MINE_ODDS, SWARM_ODDS=SWARM_ODDS, BAIT_ODDS=BAIT_ODDS,
                  SWEEP_ODDS=SWEEP_ODDS, SWARM_SND_ODDS=SWARM_SND_ODDS, MAX_BAITERS=MAX_BAITERS,
                  BAIT_FROM=BAIT_FROM, BAIT_EVERY=BAIT_EVERY, BAIT_ALT=BAIT_ALT, BAIT_BEHIND_C=BAIT_BEHIND[0],
                  BAIT_BEHIND_S=BAIT_BEHIND[1], BAIT_FLANK=BAIT_FLANK, BAIT_RANGE=BAIT_RANGE, BAIT_WOB=BAIT_WOB,
                  BAIT_WOB_PH=BAIT_WOB_PH, BAIT_DZ=BAIT_DZ, BAIT_DZ_PH=BAIT_DZ_PH, BAIT_CLIMB=BAIT_CLIMB,
                  BAIT_SWEEP=BAIT_SWEEP, BAIT_HOLD_LO=BAIT_HOLD[0], BAIT_HOLD_HI=BAIT_HOLD[1],
                  BAIT_NEAR=BAIT_NEAR, BAIT_CATCH=BAIT_CATCH, BAIT_SETTLE=BAIT_SETTLE, SPEED_K14=SPEED_K14,
                  BAIT_KEEP28=BAIT_KEEP28, BAIT_KEEP_C=BAIT_KEEP[0], BAIT_KEEP_S=BAIT_KEEP[1],
                  BAIT_REACH=BAIT_REACH, BEAMS=BEAMS, SHATTER=SHATTER, SPACE=SPACE, CLOSE_IN=CLOSE_IN,
                  BEAM_FRAMES=BEAM_FRAMES, SHATTER_FRAMES=SHATTER_FRAMES, ESCORT=ESCORT, STATION_C=STATION_C,
                  STATION_S=STATION_S, VANTAGE_EASE=VANTAGE_EASE, FL_VANTAGE=_F().BLOCK["VANTAGE"], FL_VM=_F().BLOCK["VM"],
                  VANTAGE_HUD=_F().VANTAGE_HUD, MUTANT_EVERY=MUTANT_EVERY,
                  SND_MUTANT=SND_MUTANT, GONE_GROUND=GONE_GROUND, SHOT_FAR_SPACE=SHOT_FAR_SPACE, SPACE_HP=SPACE_HP,
                  APEX_HIT2=APEX_HIT2, SCORE_MOTHERSHIP=SCORE_MOTHERSHIP, ESC_EVERY=ESC_EVERY,
                  MAX_ESCORTS=MAX_ESCORTS, ESC_OMEGA_LO=ESC_OMEGA[0], ESC_OMEGA_HI=ESC_OMEGA[1],
                  ESC_RANGE_LO=ESC_RANGE[0], ESC_RANGE_HI=ESC_RANGE[1], ESC_DZ=ESC_DZ, ESC_CATCH=ESC_CATCH, SWEEP_FIRST=SWEEP_FIRST, SWEEP_STAGGER=SWEEP_STAGGER, SWEEP_EVERY_LO=SWEEP_EVERY[0], SWEEP_EVERY_HI=SWEEP_EVERY[1], SWEEP_WARN=SWEEP_WARN, SWEEP_TURN=SWEEP_TURN, SWEEP_SPAN=SWEEP_SPAN, SWEEP_SUB=SWEEP_SUB, QUARTER=QUARTER, SWEEP_LEN=SWEEP_LEN, SWEEP_A10=SWEEP_A10, SWEEP_U=SWEEP_U, SWEEP_HIT2=SWEEP_HIT2, SWEEP_NEAR=SWEEP_NEAR, SWEEP_BYTES=4 * SWEEP_WORDS, FACE_W=FACE_W, ESC_TOP=ESC_TOP, ESC_TURN_ODDS=ESC_TURN_ODDS,
                  ESC_SETTLE=ESC_SETTLE, ESC_KEEP28=ESC_KEEP28, ESC_KEEP_C=ESC_KEEP[0], ESC_KEEP_S=ESC_KEEP[1],
                  ESC_CLIMB=ESC_CLIMB, ESC_ODDS=ESC_ODDS, DEBRIS_WHITE=DEBRIS_WHITE, QUICK=int(world.quick),
                  KEY_BOTH=KEY_BOTH, KEY_REVERSE=KEY_REVERSE, SHIP_WORDS=SHIP_WORDS, GEOM_WORDS=GEOM_WORDS,
                  FL_SPACE=_F().BLOCK["SPACE"], FL_RADIAL=_F().BLOCK["RADIAL"],
                  MS_FLASH=MS_FLASH, FRANTIC=FRANTIC, SPACE_FLOOR=_F().SPACE_FLOOR, SPACE_TOP=_F().SPACE_TOP,
                  FL_BANK=_F().BLOCK["BANK"], FL_CAM_CLIMB=_F().BLOCK["CAM_CLIMB"], FL_RATE=_F().BLOCK["RATE"],
                  MS_RADIUS=_MS().MS_RADIUS, MS_HALF=_MS().MS_HALF,
                  FACE_K=_MS().FACE_K, NEAR_POLE=_MS().NEAR_POLE,
                  BEAM_SPIN=BEAM_SPIN, BEAM_OFF=BEAM_OFF, WON=WON, WON_FRAMES=WON_FRAMES,
                  WRECK_FRAMES=WRECK_FRAMES, WRECK_SPEED_LO=WRECK_SPEED[0], WRECK_SPEED_HI=WRECK_SPEED[1],
                  WRECK_SPIN_LO=WRECK_SPIN[0], WRECK_SPIN_HI=WRECK_SPIN[1], WRECK_BYTES=4 * WRECK_WORDS,
                  WRECK_EDGES=WRECK_EDGES, WRECK_SHIP_BYTES=4 * WRECK_WORDS * WRECK_EDGES, WRECK_OUT=WRECK_OUT,
                  **{f"G_{k}": v for k, v in BLOCK.items()}, G_BYTES=BLOCK_BYTES)
    equates = lines + [f"        .equ    {k}, {v}" for k, v in consts.items()]
    lines += ['        .include "game-equates.s"']
    lines.append("g_ships:                                @ direction (1.14), dock (world), dock height (A16),")
    lines.append("                                        @ centre (world)")
    lines += [f"        .word   {q(d)}, {q(k)}, {isqrt(dot28(k, k)) * 16}, {q(m)}"
              for d, k, m in zip(world.ms_dirs, world.ms_docks, world.ms_centres)]
    lines.append("g_geom:                                 @ their octahedra (motherships_ref.geom_words)")
    lines += [f"        .word   {q(w)}" for w in world.ms_geom]
    lines.append("g_heads:                                @ their drifts' first headings (World.ms_heads, 1.14)")
    lines += [f"        .word   {q(h)}" for h in world.ms_heads]
    lines.append("g_drift:                                @ MS_DRIFT: a drift's step (cos, sin 1.14)")
    lines.append(f"        .word   {MS_DRIFT[0]}, {MS_DRIFT[1]}")
    lines.append("g_sweep_ang:                            @ a sweep's turn after k frames: QUARTER k // SWEEP_TURN")
    lines.append("        .word   " + q([QUARTER * k // SWEEP_TURN for k in range(SWEEP_TURN + 1)]))
    lines.append("g_faces:                                @ each face's vertices (motherships_ref.FACES)")
    lines.append("        .byte   " + q([v for f in _MS().FACES for v in f]))
    lines.append("        .align  2")
    lines.append("g_wedges:                               @ the wreck's edges: their vertices' offsets (motherships_ref.EDGES)")
    lines.append("        .byte   " + q([12 * v for a, b, *_ in _MS().EDGES for v in (a, b)]))
    lines.append("        .align  2")
    lines.append("g_waxes:                                @ WRECK_AXES: a wreck's segments' axes (1.14)")
    lines += [f"        .word   {q(k)}" for k in WRECK_AXES]
    lines.append("g_spread:                               @ STATION_SPREAD: n present (0-4), by turn (4 words)")
    lines += [f"        .word   {q(row)}" for row in STATION_SPREAD]
    lines.append("g_esc_first:                            @ ESC_FIRST: n present (0-4), by turn (4 words)")
    lines += [f"        .word   {q(row + [0] * (4 - len(row)))}" for row in ESC_FIRST]
    lines.append("g_plans:                                @ levels 1 to NPLANS (plan_words)")
    lines += [f"        .word   {q(plan_words(p))}" for p in world.plans]
    lines.append("g_starts:                               @ each human's start: direction (1.14), height (A16)")
    lines += [f"        .word   {q(h.d)}, {h.r * 16}" for h in world.humans]
    home = home_ship()
    lines.append("g_home:                                 @ the ship's start (hyperspace): u, h (1.28), alt,")
    lines.append(f"        .word   {q(home.u)}, {q(home.h)}, {home.alt}, {home.cam_alt}, {home.cam_clear}"
                 "  @ the camera's alt and clearance")
    lines.append("g_miss_dirs:                            @ MISS_DIRS: cos, sin (1.14)")
    lines += [f"        .word   {c}, {s}" for c, s in MISS_DIRS]
    lines.append("g_near_smooth:                          @ NEAR_SMOOTH: 63 smoothstep(q / 63), a word each")
    lines.append("        .word   " + ", ".join(str(v) for v in NEAR_SMOOTH))
    lines.append("g_bob:")
    lines.append("        .word   " + q(BOB))
    lines.append("g_bursts:                               @ count, speed, colours (4 bytes, 0 past the last)")
    for colours, n, base in (SHIP_BURST, RAIDER_BURST, HUMAN_BURST, DELIVERY_BURST, WARP_BURST, POD_BURST, FOE_BURST,
                             MS_HIT_BURST, MS_DEATH_BURST, HULL_BURST):
        cs = list(colours) + [0] * (4 - len(colours))
        lines.append(f"        .word   {n}, {base}")
        lines.append(f"        .byte   {q(cs)}")
    lines.append("g_scores:                               @ each foe kind's score (FOE_SCORES; 0: none)")
    lines.append("        .word   " + q([0] + [FOE_SCORES[k] for k in (BOMBER, POD, SWARMER, BAITER)]))
    lines.append("g_sines:                                @ SINES: sin(2 pi k / 1024), 1.14")
    lines += ["        .word   " + q(SINES[k:k + 16]) for k in range(0, 1024, 16)]
    Path(dirpath).mkdir(parents=True, exist_ok=True)
    (Path(dirpath) / "game-equates.s").write_text("\n".join(equates) + "\n")
    (Path(dirpath) / "game-tables.s").write_text("\n".join(lines) + "\n")


def _F():
    from . import flight_ref
    return flight_ref


def _MS():
    from . import motherships_ref
    return motherships_ref


def world_from(doc: dict, g, rad, quick: bool = False) -> World:
    """The game's world from the geometry: the humans (humans_ref), the motherships'
    directions, docks and centres (motherships_ref), the terrain radius (radial_ref), the
    levels' plans (quick: a raider a mothership, for trying the levels out)."""
    from . import humans_ref as HR
    from . import motherships_ref as MS
    from .radial_ref import radius
    ships = MS.build(doc)
    return World(HR.starts(doc, rad, g), [tuple(round(c * (1 << 14)) for c in d) for d in doc["motherships"]],
                 [s.verts[1] for s in ships], lambda d: radius(rad, d), rad,
                 [tuple((a + b) // 2 for a, b in zip(s.verts[0], s.verts[1])) for s in ships],
                 level_plans(len(doc["motherships"]), quick), [MS.geom_words(s) for s in ships], quick)
