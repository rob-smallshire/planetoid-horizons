"""The game's state and its frame, in integers, exactly as the ARM runs it (arm/game.s): the
raiders and what they do to the humans.

As the prototype (docs/gameplay.md), at the frame rate (12.5 Hz: the prototype's 25 Hz
rates doubled a step), with these differences:

* Raiders spawn from a mothership's lowest point (its green apex, motherships_ref), not
  jittered about its centre; and dock there.
* The motherships stay put (docs/decisions.md) and cannot be destroyed (no bombs yet), so
  a carrier always has one to make for.
* Randomness is a xorshift generator (no multiply on the ARM).
* A raider's ground is looked up every third frame (the terrain radius is 0.4 ms on the ARM).

Units: directions 1.14; heights in sixteenths of a world unit (A16 a radius, as the
ship's); the generator's state a 32-bit word.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .render_ref import idiv, m16

S = 8192
A16 = S * 16                     # heights: sixteenths of world units
FRAME_DT = 0.08                  # s: two of the prototype's 25 Hz ticks

MAX_RAIDERS = 6
SEEK_STEP = 0.08 * FRAME_DT      # rad a frame over the surface towards a human
CARRY_STEP = 0.06 * FRAME_DT     # towards the mothership while carrying
PATROL_STEP = 0.04 * FRAME_DT
CLIMB = round(0.08 * FRAME_DT * A16)        # A16 a frame
CARRY_CLIMB = round(0.035 * FRAME_DT * A16)
CRUISE = round(1.15 * A16)
CLEAR = round(0.08 * A16)        # cruising height above the ground
HOVER = round(0.02 * A16)        # above a human, to take it; a carried human hangs this far below
NEAR_COS28 = round(math.cos(0.08) * (1 << 28))      # within 0.08 rad of its human: descend to it
TAKE_COS28 = round(math.cos(0.012) * (1 << 28))     # within 0.012 rad and HOVER of the height: take it
DOCK2 = round(0.06 * S) ** 2     # world units squared from the dock (the mothership's lowest point)
FIRST_SPAWN = (250, 375)         # frames: 20-30 s
SPAWN_EVERY = (500, 750)         # 40-60 s
WANDER_CHANCE = 1 << 32 - 6      # a patrolling raider picks a new heading with chance 1 in 64 a frame
GROUND_EVERY = 3                 # frames between a raider's ground lookups
BOB = [round(0.006 * A16 * math.sin(0.24 * k)) for k in range(26)]  # 3 rad/s, a frame: 0.24 rad

# raider states
FREE, SEEK, ABDUCT, PATROL = 0, 1, 2, 3
# human states
GROUND, CARRIED, LOST = 0, 1, 2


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
    spawn: list = field(default_factory=list)       # frames to each mothership's next raider
    humans: list = field(default_factory=list)      # each human's state
    raiders: list = field(default_factory=list)
    lost: int = 0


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
    nearer than that."""
    cos14, sin14, cos28 = step
    c28 = dot28(d, t)
    if c28 >= cos28:
        return tuple(t)
    c = c28 >> 14
    w = [tk - (m16(c, dk) >> 14) for tk, dk in zip(t, d)]
    n = isqrt(dot28(w, w))
    if n == 0:
        return tuple(d)
    wu = [idiv(wk << 14, n, 15) for wk in w]
    return renormalise([(m16(dk, cos14) + m16(wk, sin14)) >> 14 for dk, wk in zip(d, wu)])


def isqrt(n: int) -> int:
    return math.isqrt(max(0, n))


SEEK_S = step_consts(SEEK_STEP)
CARRY_S = step_consts(CARRY_STEP)
PATROL_S = step_consts(PATROL_STEP)


@dataclass
class World:
    """What the game's frame needs and does not change: the humans, the motherships' directions
    (1.14) and docks (their lowest points, world), the terrain radius (a function of a
    1.14 direction, world units)."""
    humans: list                # humans_ref.Human
    ms_dirs: list
    ms_docks: list
    radius: object


def new_game(world: World, seed: int = 0x2545F491) -> Game:
    g = Game(rng=seed, humans=[GROUND] * len(world.humans), raiders=[Raider() for _ in range(MAX_RAIDERS)])
    g.spawn = [rand_range(g, *FIRST_SPAWN) for _ in world.ms_dirs]
    for m in range(len(world.ms_dirs)):
        spawn(g, world, m)
    return g


def spawn(g: Game, world: World, m: int) -> bool:
    """A raider from mothership m's lowest point, into the first free slot (if any)."""
    for r in g.raiders:
        if r.state == FREE:
            dock = world.ms_docks[m]
            r.state, r.d, r.target, r.carrying, r.phase = SEEK, tuple(world.ms_dirs[m]), -1, -1, 0
            r.alt = isqrt(dot28(dock, dock)) * 16
            r.ground = world.radius(r.d) * 16
            r.wander = (0, 0, 0)
            return True
    return False


def alive(g: Game) -> int:
    return sum(r.state != FREE for r in g.raiders)


def clamp_step(want: int, alt: int, limit: int) -> int:
    return alt + max(-limit, min(limit, want - alt))


def game_frame(g: Game, world: World) -> None:
    """One frame of the game: spawning, then each raider in turn."""
    g.frame += 1
    g.frame3 = g.frame3 + 1 if g.frame3 < GROUND_EVERY - 1 else 0
    for m in range(len(world.ms_dirs)):
        g.spawn[m] -= 1
        if g.spawn[m] <= 0 and alive(g) < MAX_RAIDERS:
            spawn(g, world, m)
            g.spawn[m] = rand_range(g, *SPAWN_EVERY)
    for k, r in enumerate(g.raiders):
        if r.state != FREE:
            raider_frame(g, world, k, r)


def raider_frame(g: Game, world: World, k: int, r: Raider) -> None:
    r.phase = r.phase + 1 if r.phase < len(BOB) - 1 else 0
    if (g.frame3 + k) % GROUND_EVERY == 0:
        r.ground = world.radius(r.d) * 16
    cruise = max(r.ground + CLEAR, CRUISE)
    if r.state in (SEEK, PATROL):
        if r.target < 0 or g.humans[r.target] != GROUND:
            r.target = nearest_free(g, world, k, r.d)
            r.state = SEEK if r.target >= 0 else PATROL
        if r.target >= 0:
            h = world.humans[r.target]
            r.d = towards(r.d, h.d, SEEK_S)
            c28 = dot28(r.d, h.d)
            hover = h.r * 16 + HOVER
            r.alt = clamp_step(hover if c28 > NEAR_COS28 else cruise, r.alt, CLIMB)
            if c28 > TAKE_COS28 and abs(r.alt - hover) < HOVER:
                r.state, r.carrying = ABDUCT, r.target
                g.humans[r.target] = CARRIED
                r.target = -1
        else:
            if r.wander == (0, 0, 0) or rand(g) < WANDER_CHANCE:
                r.wander = wander_from(g, r.d)
            r.d = towards(r.d, r.wander, PATROL_S)
            r.alt = clamp_step(cruise, r.alt, CLIMB)
    elif r.state == ABDUCT:
        m = max(range(len(world.ms_dirs)), key=lambda j: (dot28(world.ms_dirs[j], r.d), -j))
        r.d = towards(r.d, world.ms_dirs[m], CARRY_S)
        dock = world.ms_docks[m]
        r.alt = clamp_step(isqrt(dot28(dock, dock)) * 16, r.alt, CARRY_CLIMB)
        off = [a - b for a, b in zip(position(r), dock)]
        if dot28(off, off) < DOCK2:
            g.humans[r.carrying] = LOST
            g.lost += 1
            r.state, r.carrying = FREE, -1
            return
    r.alt = max(r.alt, r.ground + HOVER)


def nearest_free(g: Game, world: World, k: int, d) -> int:
    """The nearest human on the ground that no other raider seeks (the first of equals), or -1."""
    taken = {o.target for j, o in enumerate(g.raiders) if j != k and o.state != FREE}
    best, best_c = -1, None
    for i, h in enumerate(world.humans):
        if g.humans[i] != GROUND or i in taken:
            continue
        c = dot28(h.d, d)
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


def drawn_position(r: Raider) -> tuple:
    """Where a raider is drawn: bobbing."""
    a = (r.alt + BOB[r.phase]) >> 4
    return tuple(m16(c, a) >> 14 for c in r.d)


def carried_position(r: Raider) -> tuple:
    """Where the human a raider carries hangs: HOVER below it."""
    a = (r.alt - HOVER) >> 4
    return tuple(m16(c, a) >> 14 for c in r.d)


# ---- the game's block, as arm/game.s keeps it (words)
NSHIPS = 3
NHUMANS = 24
RAIDER_WORDS = 12               # state, d (3), alt, target, carrying, phase, ground, wander (3)
BLOCK = dict(RNG=0, FRAME=4, FRAME3=8, LOST=12, SPAWN=16, HUMANS=16 + 4 * NSHIPS)
BLOCK["RAIDERS"] = BLOCK["HUMANS"] + 4 * NHUMANS
BLOCK_BYTES = BLOCK["RAIDERS"] + 4 * RAIDER_WORDS * MAX_RAIDERS


def block_words(g: Game) -> list[int]:
    out = [g.rng - (1 << 32) if g.rng >= 1 << 31 else g.rng, g.frame, g.frame3, g.lost, *g.spawn, *g.humans]
    for r in g.raiders:
        out += [r.state, *r.d, r.alt, r.target, r.carrying, r.phase, r.ground, *r.wander]
    return out


def game_from_words(words: list[int]) -> Game:
    g = Game(rng=words[0] & 0xFFFFFFFF, frame=words[1], frame3=words[2], lost=words[3],
             spawn=list(words[4:4 + NSHIPS]), humans=list(words[4 + NSHIPS:4 + NSHIPS + NHUMANS]))
    k = BLOCK["RAIDERS"] // 4
    for _ in range(MAX_RAIDERS):
        w = words[k:k + RAIDER_WORDS]
        g.raiders.append(Raider(w[0], tuple(w[1:4]), w[4], w[5], w[6], w[7], w[8], tuple(w[9:12])))
        k += RAIDER_WORDS
    return g


def write_asm_tables(dirpath, world: World) -> None:
    """game-tables.s for arm/game.s: the constants, the humans (direction 1.14, ground A16),
    the motherships (direction 1.14, dock world units, dock height A16), the bob."""
    from pathlib import Path
    q = lambda v: ", ".join(str(c) for c in v)
    lines = ["@ Generated by phgame.game_ref.write_asm_tables: do not edit."]
    consts = dict(MAX_RAIDERS=MAX_RAIDERS, NSHIPS=len(world.ms_dirs), NHUMANS=len(world.humans),
                  RAIDER_BYTES=4 * RAIDER_WORDS, CLIMB=CLIMB, CARRY_CLIMB=CARRY_CLIMB, CRUISE=CRUISE,
                  CLEAR=CLEAR, HOVER=HOVER, NEAR_COS28=NEAR_COS28, TAKE_COS28=TAKE_COS28, DOCK2=DOCK2,
                  FIRST_SPAWN_LO=FIRST_SPAWN[0], FIRST_SPAWN_SPAN=FIRST_SPAWN[1] - FIRST_SPAWN[0],
                  SPAWN_LO=SPAWN_EVERY[0], SPAWN_SPAN=SPAWN_EVERY[1] - SPAWN_EVERY[0],
                  WANDER_CHANCE=WANDER_CHANCE, GROUND_EVERY=GROUND_EVERY, NBOB=len(BOB),
                  SEEK_COS14=SEEK_S[0], SEEK_SIN14=SEEK_S[1], SEEK_COS28=SEEK_S[2],
                  CARRY_COS14=CARRY_S[0], CARRY_SIN14=CARRY_S[1], CARRY_COS28=CARRY_S[2],
                  PATROL_COS14=PATROL_S[0], PATROL_SIN14=PATROL_S[1], PATROL_COS28=PATROL_S[2],
                  **{f"G_{k}": v for k, v in BLOCK.items()}, G_BYTES=BLOCK_BYTES)
    lines += [f"        .equ    {k}, {v}" for k, v in consts.items()]
    lines.append("g_humans:                               @ direction (1.14), ground (A16)")
    lines += [f"        .word   {q(h.d)}, {h.r * 16}" for h in world.humans]
    lines.append("g_ships:                                @ direction (1.14), dock (world), dock height (A16)")
    lines += [f"        .word   {q(d)}, {q(k)}, {isqrt(dot28(k, k)) * 16}" for d, k in zip(world.ms_dirs, world.ms_docks)]
    lines.append("g_bob:")
    lines.append("        .word   " + q(BOB))
    Path(dirpath).mkdir(parents=True, exist_ok=True)
    (Path(dirpath) / "game-tables.s").write_text("\n".join(lines) + "\n")


def world_from(doc: dict, g, rad) -> World:
    """The game's world from the geometry: the humans (humans_ref), the motherships'
    directions and docks (motherships_ref), the terrain radius (radial_ref)."""
    from . import humans_ref as HR
    from . import motherships_ref as MS
    from .radial_ref import radius
    ships = MS.build(doc)
    return World(HR.starts(doc, rad, g), [tuple(round(c * (1 << 14)) for c in d) for d in doc["motherships"]],
                 [s.verts[1] for s in ships], lambda d: radius(rad, d))
