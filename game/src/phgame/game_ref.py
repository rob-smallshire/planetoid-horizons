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
* Raiders spawn from a mothership's lowest point (its green apex, motherships_ref), not
  jittered about its centre; and dock at the nearest present one.
* The motherships stay at their stations (docs/decisions.md; the prototype's drift slowly)
  and cannot be destroyed (no bombs yet), so a carrier always has one to make for.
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
kills it (the live program then stops flying it), and respawns it.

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

MAX_RAIDERS = 6
SEEK_STEP = 0.08 * FRAME_DT      # rad a frame over the surface towards a human (the prototype's
CARRY_STEP = 0.06 * FRAME_DT     # speeds: a level's plan scales them); towards the mothership
PATROL_STEP = 0.04 * FRAME_DT    # while carrying; patrolling
CLIMB = round(0.08 * FRAME_DT * A16)        # A16 a frame, patrolling (unscaled, as the prototype)
CRUISE = round(1.15 * A16)
CLEAR = round(0.08 * A16)        # cruising height above the ground
HOVER = round(0.02 * A16)        # above a human, to take it; a carried human hangs this far below
NEAR_COS28 = round(math.cos(0.08) * (1 << 28))      # within 0.08 rad of its human: descend to it
TAKE_COS28 = round(math.cos(0.012) * (1 << 28))     # within 0.012 rad and HOVER of the height: take it
DOCK2 = round(0.06 * S) ** 2     # world units squared from the dock (the mothership's lowest point)
WANDER_CHANCE = 1 << 32 - 6      # a patrolling raider picks a new heading with chance 1 in 64 a frame
GROUND_EVERY = 3                 # frames between a raider's ground lookups
BOB = [round(0.006 * A16 * math.sin(0.24 * k)) for k in range(26)]  # 3 rad/s, a frame: 0.24 rad

LIVES = 3
EXTRA_LIFE = 10000               # Planetoid's: a life every 10,000 points

# levels (the prototype's levelPlan): phases, in frames
ARRIVE, ATTACK, DEPART, TALLY = 0, 1, 2, 3
WARP_FRAMES = round(2.0 / FRAME_DT)          # warping in or out: 2 s
LAUNCHING = 150.0                # s: over which a level's raiders are launched
FIRST_LAUNCH = 3.0               # s after arriving: the first mothership's first raider
TALLY_PAUSE = round(1.4 / FRAME_DT + 0.5)    # the tally's 1.4 s after its last human (18 frames)
NPLANS = 9                       # levels with their own plan; from the last on, all the same
# The ship's death, as Planetoid's (docs/planetoid-death-and-laser.md): the screen white for
# a frame; the ship, stopped, flashing red and white (FLASH_FRAMES: 1 s); 32 chunky blocks of
# shrapnel bursting from it, mostly up and down, white then red (SHRAP_FRAMES: 1.2 s, red
# from SHRAP_RED: 0.84 s); a pause (2 s); then its return. G_DEAD counts down from DEAD_FRAMES.
FLASH_FRAMES, SHRAP_FRAMES, SHRAP_RED, PAUSE_FRAMES = 12, 15, 10, 25
DEAD_FRAMES = FLASH_FRAMES + SHRAP_FRAMES + PAUSE_FRAMES
SHRAP_START = DEAD_FRAMES - FLASH_FRAMES    # dead at the shrapnel's first frame (its age 0)
NSHRAP = 32
INVULN_FRAMES = 25               # 2 s invulnerable at the start and on its return
RESPAWN_ALT = round(1.25 * A16)  # it returns at max(this, the ground + RESPAWN_CLEAR)
RESPAWN_CLEAR = round(0.1 * A16)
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
SHOT_NEAR = S // 4               # a step's ends this far from the ship's (a coordinate): no hit
SHOT_FAR = 2 * S                 # a bullet this far out (a coordinate) is gone
SCORE_SHOT = 25                  # Planetoid's: the bullet scores, then the ship dies
SHIP_V_K = round(16 * FRAME_DT * (1 << 14))  # the ship's speed (2^-16 rad/s) x height (world) >> 16, x this
                                 # >> 14: its velocity, sixteenths of world units a frame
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

# raider states
FREE, SEEK, ABDUCT, PATROL = 0, 1, 2, 3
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
    wander: tuple = (0, 0, 0)   # patrolling: where it drifts towards (0: none yet)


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
    men: int = 0                                    # the tally: the humans to count,
    tallied: int = 0                                # those counted,
    bonus: int = 0                                  # the bonus each
    left: list = field(default_factory=list)        # each mothership's raiders still to launch
    present: list = field(default_factory=list)     # each mothership here (1) or not (0)
    seen: list = field(default_factory=list)        # each raider drawn last frame (1) or not (0)
    shots: list = field(default_factory=list)       # [x, y, z, vx, vy, vz, frames left] (SHOT_WORDS)
    ship_at: tuple = (0, 0, 0)                      # where the ship was last frame (world units)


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


def level_plan(n: int, nships: int, quick: bool = False) -> Plan:
    """Level n's plan: motherships min(nships, 1 at level 1, 2 to level 4, then 3); raiders
    min(24, 8 + 2 (n - 1)) shared among them, launched over LAUNCHING (each mothership's
    first FIRST_LAUNCH after arriving, staggered by an interval over the motherships); the
    raiders' speeds min(1.2, 0.5 + 0.1 (n - 1)) of the prototype's; from level 2 they shoot,
    the bullets at least 0.12 + 0.03 (n - 2) R/s. quick (for trying the levels out): a raider
    a mothership."""
    ships = min(nships, 1 if n == 1 else 2 if n <= 4 else 3)
    raiders = ships if quick else min(24, 8 + 2 * (n - 1))
    per_ship = -(-raiders // ships)
    interval = LAUNCHING / per_ship
    speed = min(1.2, 0.5 + 0.1 * (n - 1))
    left = [raiders // ships + (1 if i < raiders % ships else 0) if i < ships else 0 for i in range(nships)]
    first = [round((FIRST_LAUNCH + i * interval / ships) / FRAME_DT) if i < ships else 0 for i in range(nships)]
    return Plan(ships, round(interval / FRAME_DT), left, first, step_consts(SEEK_STEP * speed),
                step_consts(CARRY_STEP * speed), step_consts(PATROL_STEP * speed),
                round(0.08 * speed * FRAME_DT * A16), round(0.035 * speed * FRAME_DT * A16),
                int(n >= 2), round((0.12 + 0.03 * (n - 2)) * S * FRAME_DT * 16) if n >= 2 else 0)


def level_plans(nships: int, quick: bool = False) -> list[Plan]:
    """Levels 1 to NPLANS' plans (from NPLANS on, the last)."""
    return [level_plan(n, nships, quick) for n in range(1, NPLANS + 1)]


def plan_of(world: "World", level: int) -> Plan:
    return world.plans[min(max(level, 1), NPLANS) - 1]


def land_colour(level: int) -> int:
    """The planetoid's colour at a level: the next of LAND_COLOURS every 4 levels."""
    return LAND_COLOURS[((level - 1) >> 2) % len(LAND_COLOURS)]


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

    def __post_init__(self):
        if self.ms_centres is None:
            from .motherships_ref import MS_RADIUS
            self.ms_centres = [tuple(m16(c, MS_RADIUS) >> 14 for c in d) for d in self.ms_dirs]
        if self.plans is None:
            self.plans = level_plans(len(self.ms_dirs))


def new_game(world: World, seed: int = 0x2545F491) -> Game:
    n = len(world.humans)
    g = Game(rng=seed, humans=[GROUND] * n, hd=[tuple(h.d) for h in world.humans],
             hr=[h.r * 16 for h in world.humans], hv=[0] * n, hdrop=[0] * n, hk=[(0, 0, 0)] * n,
             raiders=[Raider() for _ in range(MAX_RAIDERS)],
             particles=[[0] * 8 for _ in range(MAX_PARTICLES)],
             popups=[[0] * POPUP_WORDS for _ in range(MAX_POPUPS)],
             shrap=[[0, 0] for _ in range(NSHRAP)], beams=[[0] * BEAM_WORDS for _ in range(MAX_BEAMS)],
             spawn=[0] * len(world.ms_dirs), left=[0] * len(world.ms_dirs), present=[0] * len(world.ms_dirs),
             seen=[0] * MAX_RAIDERS, shots=[[0] * SHOT_WORDS for _ in range(MAX_SHOTS)])
    start_level(g, world, 1)
    return g


def start_level(g: Game, world: World, n: int) -> None:
    """Level n begins (the prototype's startLevel): its plan's motherships arriving, their
    complements and first launches; every 4th level (5, 9, ...) the humans restored, all on
    the ground where they started (the ship's cargo too)."""
    g.level = n
    plan = plan_of(world, n)
    if n > 1 and (n - 1) % 4 == 0:
        for i, h in enumerate(world.humans):
            g.humans[i], g.hd[i], g.hr[i] = GROUND, tuple(h.d), h.r * 16
            g.hv[i] = g.hdrop[i] = 0
            g.hk[i] = (0, 0, 0)
        g.cargo = -1
    for m in range(len(world.ms_dirs)):
        g.left[m], g.spawn[m], g.present[m] = plan.left[m], plan.first[m], 0
    g.phase, g.phase_t = ARRIVE, 0


def warp(g: Game, world: World, m: int) -> None:
    """Mothership m warps in or out: a burst at its centre, Planetoid's warp sound."""
    g.sounds |= 1 << SND_WARP
    explode(g, [c * 16 for c in world.ms_centres[m]], *WARP_BURST)


def level_frame(g: Game, world: World) -> None:
    """The level's phase (but the tally's): arriving, its motherships appearing at its end;
    attacking, each launching its raiders (the prototype's updateMotherships), until all are
    launched and none is about; departing, the motherships gone at its start; then the tally."""
    plan = plan_of(world, g.level)
    if g.phase == ARRIVE:
        g.phase_t += 1
        if g.phase_t >= WARP_FRAMES:
            g.phase, g.phase_t = ATTACK, 0
            for m in range(plan.ships):
                g.present[m] = 1
                warp(g, world, m)
    elif g.phase == ATTACK:
        for m in range(len(world.ms_dirs)):
            if g.left[m] <= 0:
                continue
            g.spawn[m] -= 1
            if g.spawn[m] <= 0 and alive(g) < MAX_RAIDERS:
                spawn(g, world, m)
                g.left[m] -= 1
                g.spawn[m] = plan.interval
        if not any(g.left) and alive(g) == 0:
            g.phase, g.phase_t = DEPART, 0
            for m in range(len(world.ms_dirs)):
                if g.present[m]:
                    g.present[m] = 0
                    warp(g, world, m)
    elif g.phase == DEPART:
        g.phase_t += 1
        if g.phase_t >= WARP_FRAMES:
            start_tally(g)


def start_tally(g: Game) -> None:
    """Planetoid's tally (done_level) begins: the humans not lost to count, the bonus each
    (100 a level, 500 from level 5); the beams, particles, popups and bullets gone."""
    g.phase, g.phase_t = TALLY, 0
    g.men = sum(1 for st in g.humans if st != LOST)
    g.tallied = 0
    g.bonus = min(g.level, 5) * 100
    for b in g.beams:
        b[:] = [0] * BEAM_WORDS
    for p in g.particles:
        p[:] = [0] * PARTICLE_WORDS
    for p in g.popups:
        p[:] = [0] * POPUP_WORDS
    for b in g.shots:
        b[:] = [0] * SHOT_WORDS


def tally_frame(g: Game, world: World) -> None:
    """A frame of the tally: the next human counted (the bonus scored) until all are, then
    TALLY_PAUSE frames (the prototype's 1.4 s after the last), then the next level."""
    g.phase_t += 1
    if g.tallied < g.men:
        g.tallied += 1
        g.score += g.bonus
    if g.tallied == g.men and g.phase_t >= g.men + TALLY_PAUSE:
        start_level(g, world, g.level + 1)


def extra_lives(g: Game) -> None:
    """A life for each EXTRA_LIFE points the score has passed (while lives are left), with
    Planetoid's reward sound."""
    while g.lives > 0 and g.score >= g.next_life:
        g.lives += 1
        g.next_life += EXTRA_LIFE
        g.sounds |= 1 << SND_REWARD


def spawn(g: Game, world: World, m: int) -> bool:
    """A raider from mothership m's lowest point, into the first free slot (if any), not yet
    seen."""
    for k, r in enumerate(g.raiders):
        if r.state == FREE:
            g.seen[k] = 0
            dock = world.ms_docks[m]
            r.state, r.d, r.target, r.carrying, r.phase = SEEK, tuple(world.ms_dirs[m]), -1, -1, 0
            r.alt = isqrt(dot28(dock, dock)) * 16
            r.ground = world.radius(r.d) * 16
            r.wander = (0, 0, 0)
            g.sounds |= 1 << SND_WARP
            return True
    return False


def alive(g: Game) -> int:
    return sum(r.state != FREE for r in g.raiders)


def clamp_step(want: int, alt: int, limit: int) -> int:
    return alt + max(-limit, min(limit, want - alt))


def palette(g: Game) -> list:
    """The logical colours the host sets for this frame, (logical, physical): the background
    (white for the death's first frame), the ship's hull (red and white by turns while it
    flashes), the shrapnel's metal (red from SHRAP_RED) and the terrain (the level's land)."""
    return [(BLACK, WHITE if g.dead == DEAD_FRAMES else BLACK),
            (SHIP_COLOUR, RED if g.dead > SHRAP_START and g.dead & 1 else WHITE),
            (METAL, RED if 0 < g.dead <= SHRAP_START - SHRAP_RED else WHITE),
            (TERRAIN, land_colour(g.level))]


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
    turn (each perhaps shooting), the laser's beams, the bullets, the falling humans, the
    particles; or, in the tally, only that (the world frozen); then any extra life."""
    g.frame += 1
    g.sounds = 1 << SND_START if g.frame == 1 else 0
    g.frame3 = g.frame3 + 1 if g.frame3 < GROUND_EVERY - 1 else 0
    if keys & KEY_HUD and not g.prev_keys & KEY_HUD:
        g.hud ^= 1
    g.prev_keys = keys
    if g.phase == TALLY:
        tally_frame(g, world)
        extra_lives(g)
        return
    for p in g.popups:
        if p[4] > 0:
            p[4] -= 1
    if ship is not None:
        ship_frame(g, world, ship, ground, keys)
    level_frame(g, world)
    for k, r in enumerate(g.raiders):
        if r.state != FREE:
            raider_frame(g, world, k, r)
            if r.state != FREE:
                maybe_shoot(g, world, k, r, ship)
            if r.state != FREE and ship is not None and flying(g) and g.invuln == 0:
                off = [a - b for a, b in zip(position(r), ship_point(ship))]
                if dot28(off, off) < SHIP_HIT2:
                    kill_raider(g, r)
                    kill_ship(g, ship)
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
    g.shown = int(flying(g) and (g.invuln == 0 or g.frame & 2 == 0) or g.dead > SHRAP_START)
    extra_lives(g)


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
            ship.speed = 0
            ship.climb = 0
            ship.aim = 0
            g.invuln = INVULN_FRAMES
    elif g.lives > 0:
        if g.invuln > 0:
            g.invuln -= 1
        if keys & KEY_FIRE and g.cool == 0 and fire_laser(g, world, ship):
            g.cool = LASER_COOL
            g.sounds |= 1 << SND_LASER
        if g.invuln == 0 and ship.alt < ground * 16:
            kill_ship(g, ship)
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
        if inside_terrain(world, [s_ + (m16(c, t) >> 12) for s_, c in zip(start, d)]):
            lo, hi = prev, t
            for _ in range(LASER_REFINE):
                mid = (lo + hi) >> 1
                if inside_terrain(world, [s_ + (m16(c, mid) >> 12) for s_, c in zip(start, d)]):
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
    pixels a frame); the nearest raider within reach of the head's new stretch is destroyed,
    and the beam ends at it (Planetoid's: the head hits)."""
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
            t = dot28(off, b[3:6]) >> 14
            if t < prev or t > b[7]:
                continue
            miss = [o - (m16(c, t) >> 14) for o, c in zip(off, b[3:6])]
            if dot28(miss, miss) < LASER_HIT2 and (best is None or t < best_t):
                best, best_t = r, t
        if best is not None:
            kill_raider(g, best)
            b[6] = b[7] = best_t
            b[8] = min(b[8], best_t)


def ship_velocity(ship) -> list:
    """The ship's velocity (the prototype's h speed alt), sixteenths of world units a frame."""
    from . import flight_ref as F
    vmag = m16(m16(ship.speed, ship.alt >> 4) >> 16, SHIP_V_K) >> 14
    return [m16(c, vmag) >> 14 for c in F.hi(ship.h)]


def maybe_shoot(g: Game, world: World, k: int, r: Raider, ship) -> None:
    """Raider k fires, perhaps (the prototype's maybeShoot): if its level's raiders shoot, the
    ship flies, the raider was seen (drawn) last frame, a bullet's slot is free and the ship
    within SHOT_RANGE, then with odds SHOT_ODDS: a bullet from the raider aimed at the ship,
    at the larger of the distance over SHOT_ARRIVE and the level's least speed, the ship's
    velocity added; Planetoid's shooting sound."""
    plan = plan_of(world, g.level)
    if not plan.shoot or ship is None or not flying(g) or not g.seen[k]:
        return
    slot = next((b for b in g.shots if b[6] == 0), None)
    if slot is None:
        return
    p = position(r)
    gap = [a - b for a, b in zip(ship_point(ship), p)]
    if any(abs(c) > SHOT_RANGE for c in gap):
        return
    dd = dot28(gap, gap)
    if dd == 0 or dd > SHOT_RANGE2:
        return
    if rand(g) >= SHOT_ODDS:
        return
    dist = isqrt(dd)
    spd = max(dist, plan.shot_speed)                # (the distance over 16 frames, in sixteenths)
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
        if any(abs(c) >= SHOT_FAR for c in p) or inside_terrain(world, p):
            b[6] = 0
        elif now is not None and flying(g) and g.invuln == 0 and shot_hits(old, p, g.ship_at, now):
            b[6] = 0
            g.score += SCORE_SHOT
            kill_ship(g, ship)
    if now is not None:
        g.ship_at = now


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
    ground = world.radius(g.hd[i]) * 16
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


def raider_frame(g: Game, world: World, k: int, r: Raider) -> None:
    plan = plan_of(world, g.level)
    r.phase = r.phase + 1 if r.phase < len(BOB) - 1 else 0
    if (g.frame3 + k) % GROUND_EVERY == 0:
        r.ground = world.radius(r.d) * 16
    cruise = max(r.ground + CLEAR, CRUISE)
    if r.state in (SEEK, PATROL):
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
        r.d = towards(r.d, world.ms_dirs[m], plan.carry)
        dock = world.ms_docks[m]
        r.alt = clamp_step(isqrt(dot28(dock, dock)) * 16, r.alt, plan.carry_climb)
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
    ships = [m for m in range(len(world.ms_dirs)) if g.present[m]] or range(len(world.ms_dirs))
    return max(ships, key=lambda j: (dot28(world.ms_dirs[j], d), -j))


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
NSHIPS = 3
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
               SHOT_SPEED=14 + 2 * NSHIPS)
PLAN_WORDS = 15 + 2 * NSHIPS


def plan_words(p: Plan) -> list[int]:
    return [p.ships, p.interval, *p.left, *p.first, *p.seek, *p.carry, *p.patrol, p.climb, p.carry_climb,
            p.shoot, p.shot_speed]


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
for _k, _name in enumerate(("PHASE", "PHASE_T", "NEXT_LIFE", "MEN", "TALLIED", "BONUS")):
    BLOCK[_name] = BLOCK["LEVEL"] + 4 * (_k + 1)
BLOCK["LEFT"] = section(BLOCK["BONUS"] + 4)
BLOCK["PRESENT"] = section(BLOCK["LEFT"] + 4 * NSHIPS)
BLOCK["SEEN"] = section(BLOCK["PRESENT"] + 4 * NSHIPS)
BLOCK["SHOTS"] = section(BLOCK["SEEN"] + 4 * MAX_RAIDERS)
BLOCK["SHIP_AT"] = section(BLOCK["SHOTS"] + 4 * SHOT_WORDS * MAX_SHOTS)
BLOCK_BYTES = BLOCK["SHIP_AT"] + 12
# (the level's scalars are only loaded and stored, at offsets: the rest are added too)
assert all(arm_immediate(v) for k, v in BLOCK.items() if k not in ("PHASE", "PHASE_T", "NEXT_LIFE", "MEN", "TALLIED",
                                                                   "BONUS"))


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
    out += [g.level, g.phase, g.phase_t, g.next_life, g.men, g.tallied, g.bonus]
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
    g.level, g.phase, g.phase_t, g.next_life, g.men, g.tallied, g.bonus = words[at("LEVEL"):at("LEVEL") + 7]
    g.left = list(words[at("LEFT"):at("LEFT") + NSHIPS])
    g.present = list(words[at("PRESENT"):at("PRESENT") + NSHIPS])
    g.seen = list(words[at("SEEN"):at("SEEN") + MAX_RAIDERS])
    k = at("SHOTS")
    g.shots = [list(words[k + SHOT_WORDS * j:k + SHOT_WORDS * (j + 1)]) for j in range(MAX_SHOTS)]
    g.ship_at = tuple(words[at("SHIP_AT"):at("SHIP_AT") + 3])
    return g


def write_asm_tables(dirpath, world: World) -> None:
    """game-tables.s for arm/game.s: the constants, the motherships (direction 1.14, dock
    world units, dock height A16, centre world units), the levels' plans, the humans' starts, the bob,
    the bursts."""
    from pathlib import Path
    q = lambda v: ", ".join(str(c) for c in v)
    lines = ["@ Generated by phgame.game_ref.write_asm_tables: do not edit."]
    consts = dict(MAX_RAIDERS=MAX_RAIDERS, NSHIPS=len(world.ms_dirs), NHUMANS=len(world.humans),
                  RAIDER_BYTES=4 * RAIDER_WORDS, CLIMB=CLIMB, CRUISE=CRUISE,
                  CLEAR=CLEAR, HOVER=HOVER, NEAR_COS28=NEAR_COS28, TAKE_COS28=TAKE_COS28, DOCK2=DOCK2,
                  WANDER_CHANCE=WANDER_CHANCE, GROUND_EVERY=GROUND_EVERY, NBOB=len(BOB),
                  EXTRA_LIFE=EXTRA_LIFE, ARRIVE=ARRIVE, ATTACK=ATTACK, DEPART=DEPART, TALLY=TALLY,
                  WARP_FRAMES=WARP_FRAMES, TALLY_PAUSE=TALLY_PAUSE, NPLANS=NPLANS, PLAN_BYTES=4 * PLAN_WORDS,
                  **{f"PL_{k}": 4 * v for k, v in PLAN_AT.items()}, SND_REWARD=SND_REWARD,
                  BEAM_WORDS=BEAM_WORDS, POPUP_WORDS=POPUP_WORDS, PARTICLE_WORDS=PARTICLE_WORDS,
                  DEAD_FRAMES=DEAD_FRAMES, INVULN_FRAMES=INVULN_FRAMES, RESPAWN_ALT=RESPAWN_ALT,
                  RESPAWN_CLEAR=RESPAWN_CLEAR, SHIP_HIT2=SHIP_HIT2, FALL_ACCEL=FALL_ACCEL,
                  FALL_TERMINAL=FALL_TERMINAL, SAFE_DROP=SAFE_DROP, SCORE_RAIDER=SCORE_RAIDER,
                  MAX_PARTICLES=MAX_PARTICLES, PARTICLE_BYTES=4 * PARTICLE_WORDS,
                  KEY_FIRE=KEY_FIRE, KEY_HUD=KEY_HUD, LASER_COOL=LASER_COOL, MAX_BEAMS=MAX_BEAMS,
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
                  SHOT_ODDS=SHOT_ODDS, SHOT_RANGE=SHOT_RANGE, SHOT_RANGE2=SHOT_RANGE2, SHOT_HIT2=SHOT_HIT2,
                  SHOT_NEAR=SHOT_NEAR, SHOT_FAR=SHOT_FAR, SCORE_SHOT=SCORE_SHOT, SHIP_V_K=SHIP_V_K,
                  SND_FIRE=SND_FIRE,
                  **{f"G_{k}": v for k, v in BLOCK.items()}, G_BYTES=BLOCK_BYTES)
    lines += [f"        .equ    {k}, {v}" for k, v in consts.items()]
    lines.append("g_ships:                                @ direction (1.14), dock (world), dock height (A16),")
    lines.append("                                        @ centre (world)")
    lines += [f"        .word   {q(d)}, {q(k)}, {isqrt(dot28(k, k)) * 16}, {q(m)}"
              for d, k, m in zip(world.ms_dirs, world.ms_docks, world.ms_centres)]
    lines.append("g_plans:                                @ levels 1 to NPLANS (plan_words)")
    lines += [f"        .word   {q(plan_words(p))}" for p in world.plans]
    lines.append("g_starts:                               @ each human's start: direction (1.14), height (A16)")
    lines += [f"        .word   {q(h.d)}, {h.r * 16}" for h in world.humans]
    lines.append("g_bob:")
    lines.append("        .word   " + q(BOB))
    lines.append("g_bursts:                               @ count, speed, colours (4 bytes, 0 past the last)")
    for colours, n, base in (SHIP_BURST, RAIDER_BURST, HUMAN_BURST, DELIVERY_BURST, WARP_BURST):
        cs = list(colours) + [0] * (4 - len(colours))
        lines.append(f"        .word   {n}, {base}")
        lines.append(f"        .byte   {q(cs)}")
    Path(dirpath).mkdir(parents=True, exist_ok=True)
    (Path(dirpath) / "game-tables.s").write_text("\n".join(lines) + "\n")


def _F():
    from . import flight_ref
    return flight_ref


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
                 level_plans(len(doc["motherships"]), quick))
