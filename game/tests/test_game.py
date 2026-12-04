"""The game (phgame.game_ref): the raiders take humans at the prototype's pace; and the ARM's
frame (arm/game.s) against the reference, bit for bit."""

import json
import math
import os
import struct
from functools import lru_cache
from pathlib import Path

import pytest

from phgame import game_ref as GR
from phgame.radial_ref import Radial, blob_words
from phgame.render_ref import Geometry

GAME_DIRPATH = Path(__file__).resolve().parents[1]
GEOMETRY_FILEPATH = GAME_DIRPATH / "data" / "planetoid-1.geometry.json"


@lru_cache(maxsize=2)
def world(quick: bool = False):
    doc = json.loads(GEOMETRY_FILEPATH.read_text())
    g = Geometry.load(GEOMETRY_FILEPATH)
    rad = Radial.from_geometry(doc)
    return rad, GR.world_from(doc, g, rad, quick)


def test_level_plans():
    """The prototype's levelPlan: motherships 1, then 2 to level 4, 3 to level 8, then 4;
    raiders 8 + 2 a level, shared out; launched over about 150 s; the raiders' speeds from half the
    prototype's, 0.1 more a level, to 1.2 of it at level 8; from level NPLANS on, the last."""
    rad, w = world()
    ships = [GR.plan_of(w, n).ships for n in range(1, 12)]
    assert ships == [1, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4]
    raiders = [sum(GR.plan_of(w, n).left) for n in range(1, 19)]
    assert raiders == [8 + 2 * k for k in range(16)] + [38, 38]
    for n in range(1, 18):
        p = GR.plan_of(w, n)
        assert all(k == 0 for k in p.left[p.ships:]) and max(p.left) - min(p.left[:p.ships]) <= 1
        per_ship = max(p.left)
        assert abs(p.interval * per_ship * GR.FRAME_DT - GR.LAUNCHING) < 1, n     # about 150 s
        assert p.first[0] == round(GR.FIRST_LAUNCH / GR.FRAME_DT)
        assert p.first[:p.ships] == sorted(p.first[:p.ships])                   # staggered
    climbs = [GR.plan_of(w, n).climb for n in range(1, 12)]
    assert climbs == sorted(climbs) and climbs[7:] == [climbs[7]] * 4
    assert climbs[0] == round(0.5 * 0.08 * GR.FRAME_DT * GR.A16)
    assert GR.plan_of(w, 8).seek == GR.step_consts(1.2 * GR.SEEK_STEP)
    assert [GR.land_colour(n) for n in (1, 4, 5, 8, 9, 13, 17, 21, 25, 29)] == [
        GR.RED, GR.RED, GR.GREEN_C, GR.GREEN_C, GR.YELLOW, GR.CYAN, GR.MAGENTA, GR.BLUE, GR.WHITE, GR.RED]


def test_undefended_levels():
    """Undefended: level 1's mothership arrives (2 s), launches its 8 raiders, each taking a human
    up and docking; then it departs (2 s), the tally counts the 16 left (100 each, one a frame,
    then 1.4 s), and level 2's two motherships arrive. A level about 3-4 minutes."""
    rad, w = world()
    g = GR.new_game(w)
    seen = []
    for f in range(1, 6000):
        GR.game_frame(g, w)
        if not seen or seen[-1][1:] != (g.level, g.phase):
            seen.append((f, g.level, g.phase))
            if g.phase == GR.ATTACK:
                assert g.present == [1 if m < GR.plan_of(w, g.level).ships else 0 for m in range(GR.NSHIPS)]
                assert g.sounds & 1 << GR.SND_WARP and sum(p[6] > 0 for p in g.particles) >= 16
            elif g.phase == GR.DEPART:
                assert g.present == [0, 0, 0, 0] and g.lost == 8 and g.sounds & 1 << GR.SND_WARP
            elif g.phase == GR.TALLY:
                assert g.men == 16 and g.bonus == 100 and not any(p[6] for p in g.particles)
        if g.level == 2 and g.phase == GR.ATTACK:
            break
        assert GR.alive(g) <= GR.MAX_RAIDERS
        assert g.phase != GR.ARRIVE or not any(g.present)
    (f0, *_), (f1, *_), (f2, *_), (f3, *_), (f4, *_), (f5, *_) = seen
    assert [s[1:] for s in seen] == [(1, GR.ARRIVE), (1, GR.ATTACK), (1, GR.DEPART), (1, GR.TALLY),
                                     (2, GR.ARRIVE), (2, GR.ATTACK)]
    assert f0 == 1 and f1 == GR.WARP_FRAMES and f3 - f2 == GR.WARP_FRAMES and f5 - f4 == GR.WARP_FRAMES
    assert 150 < (f2 - f1) * GR.FRAME_DT < 240, seen
    assert f4 - f3 == 16 + GR.TALLY_PAUSE
    assert g.score == 16 * 100


def test_tally_restoration_and_extra_life():
    """Level 4 ends with humans lost, falling, held as cargo: the tally counts those not lost,
    400 each, the score passing 10,000 on the way (a life, and Planetoid's reward sound, the
    once); then level 5: the humans restored where they started, the planetoid green, three
    motherships."""
    rad, w = world()
    g = GR.new_game(w)
    GR.start_level(g, w, 4)
    g.phase, g.left = GR.ATTACK, [0, 0, 0, 0]
    g.present = [1, 1, 0, 0]
    for i in range(0, 20, 2):
        g.humans[i] = GR.LOST
    g.humans[1], g.hr[1], g.hdrop[1] = GR.FALLING, g.hr[1] + 500, g.hr[1] + 500
    g.humans[3], g.cargo = GR.CARGO, 3
    g.score = 10000 - 3 * 400 + 1 - 250              # (the falling human lands safely: 250)
    lives, rewards, before = g.lives, [], None
    for f in range(1, 200):
        GR.game_frame(g, w)
        if g.sounds & 1 << GR.SND_REWARD:
            rewards.append((f, g.score))
        if g.phase == GR.TALLY:
            before = g.score - 400 * g.tallied if before is None else before
            assert g.tallied == min(g.men, g.phase_t)
            assert g.score == before + 400 * g.tallied
        if g.level == 5:
            break
    assert g.men == 14 and g.lives == lives + 1 and len(rewards) == 1, (g.men, rewards)
    assert g.next_life == 20000
    assert g.humans == [GR.GROUND] * 24 and g.cargo == -1
    assert g.hd == [tuple(h.d) for h in w.humans] and g.hr == [h.r * 16 for h in w.humans]
    assert dict(GR.palette(g))[GR.TERRAIN] == GR.GREEN_C
    assert g.phase == GR.ARRIVE and g.left == GR.plan_of(w, 5).left and g.present == [0, 0, 0, 0]


def test_tally_sprites():
    """The tally's sprites (objects_ref.tally_sprites): Planetoid's words, the wave's number and the
    bonus in its digits, the humans counted in rows of 12; well inside the frame's 64."""
    from phgame import objects_ref as OR
    from phgame import sprites as SP
    sprites = SP.game_sprites()
    rad, w = world()
    g = GR.new_game(w)
    g.level, g.bonus, g.tallied = 12, 500, 24
    out = OR.tally_sprites(g, sprites)
    assert [n for _, _, n in out[:6]] == [SP.TALLY_FIRST, SP.TALLY_DIGITS + 1, SP.TALLY_DIGITS + 2,
                                          SP.TALLY_FIRST + 1, SP.TALLY_FIRST + 2, SP.TALLY_DIGITS + 5]
    assert len(out) == 3 + 2 + 3 + 24 <= SP.MAX_SPRITES
    men = [(x, y) for x, y, n in out if n == SP.TALLY_MAN]
    assert men[0] == (50, 136) and men[11] == (116, 136) and men[12] == (50, 148)
    assert all(SP.place(sprites[n], x + sprites[n].ax, y + sprites[n].ay) == (x, y) for x, y, n in out)
    words = SP.tally_sprites()
    assert sum(1 for row in words[0].px for c in row if c) > 100      # (ATTACK WAVE: drawn)
    assert {c for sp in words[:13] for row in sp.px for c in row} == {0, SP.TALLY_COLOUR}


def fire_setup(level: int, ahead: float = 0.3):
    """A level's game, the ship hovering at 1.2 R, raider 5 patrolling ``ahead`` R in front
    of it at its height."""
    import math
    from phgame import flight_ref as F
    rad, w = world()
    g = GR.new_game(w)
    GR.start_level(g, w, level)
    g.invuln = 0
    s = F.Ship.start(alt=1.2)
    u = [c / (1 << 28) for c in s.u]
    h = [c / (1 << 28) for c in s.h]
    d = [uc * math.cos(ahead / 1.2) + hc * math.sin(ahead / 1.2) for uc, hc in zip(u, h)]
    r = g.raiders[5]
    r.state, r.d, r.alt = GR.PATROL, tuple(round(c * (1 << 14)) for c in d), s.alt
    return w, g, s, r


def test_raider_fire_rules():
    """Planetoid's odds, a frame (10/256 an AI tick of 50/6 a second), for a raider seen within
    1 R of the flying ship, from level 2; never seen, at level 1, out of range, the ship dead;
    at most two bullets, each aimed beside the ship (0.01-0.035 R off, every way across it) at
    the distance over 1.28 s or the level's least speed (0.12 R/s at level 2, 0.03 more a
    level), living 3.2 s; Planetoid's sound."""
    assert GR.plan_of(world()[1], 1).shoot == 0 and GR.plan_of(world()[1], 2).shoot == 1
    assert [GR.plan_of(world()[1], n).shot_speed for n in (2, 3, 9, 12, 16, 20)] == [
        round(v * GR.S * GR.FRAME_DT * 16) for v in (0.12, 0.15, 0.33, 0.42, 0.54, 0.54)]
    assert abs(GR.SHOT_ODDS / 2 ** 32 - 10 / 256 * 50 / 6 * 0.08) < 1e-9

    def tries(level, seen=1, ahead=0.3, dead=0, n=4000):
        w, g, s, r = fire_setup(level, ahead)
        g.seen[5], g.dead = seen, dead
        fired = 0
        for _ in range(n):
            g.shots[0][6] = g.shots[1][6] = 0
            g.sounds = 0
            GR.maybe_shoot(g, w, 5, r, s)
            if g.shots[0][6]:
                fired += 1
                assert g.sounds == 1 << GR.SND_FIRE and g.shots[0][6] == GR.SHOT_LIFE
        return fired
    p = GR.SHOT_ODDS / 2 ** 32
    assert 0.6 * 4000 * p < tries(2) < 1.4 * 4000 * p
    assert tries(1) == tries(2, seen=0) == tries(2, ahead=1.1) == tries(2, dead=5) == 0
    w, g, s, r = fire_setup(2, 0.3)                    # aimed: its speed and heading
    g.seen[5] = 1
    gap = [a - b for a, b in zip(GR.ship_point(s), GR.position(r))]
    dist = math.sqrt(sum(c * c for c in gap))
    misses, ways = [], set()
    for _ in range(300):
        g.shots[0][6] = 0
        while not g.shots[0][6]:
            GR.maybe_shoot(g, w, 5, r, s)
        v = g.shots[0][3:6]
        speed = math.sqrt(sum(c * c for c in v))
        assert abs(speed - dist) < GR.MISS_MIN + GR.MISS_SPAN + 4      # 0.3 R in 1.28 s: the aim's distance a
        t = sum(a * b for a, b in zip(v, gap)) / speed                  # frame (16ths); the ship's nearest to its path:
        near = [a - t * b / speed for a, b in zip(gap, v)]
        misses.append(math.sqrt(sum(c * c for c in near)))
        ways.add(tuple(round(c / misses[-1], 1) for c in near))
    lo, hi = GR.MISS_MIN, GR.MISS_MIN + GR.MISS_SPAN                    # beside it, never at it,
    assert lo - 3 < min(misses) < lo + 10 and hi - 10 < max(misses) < hi + 3, (min(misses), max(misses))
    hits = sum(m * m < GR.SHOT_HIT2 for m in misses) / len(misses)      # most still a hit held steady,
    assert 0.45 < hits < 0.75, hits
    assert len(ways) >= 12, ways                                        # from every side
    for _ in range(1000):                              # two at most
        GR.maybe_shoot(g, w, 5, r, s)
    assert all(b[6] for b in g.shots)
    w, g, s, r = fire_setup(9, 0.05)                   # near: the level's least speed
    g.seen[5] = 1
    while not g.shots[0][6]:
        GR.maybe_shoot(g, w, 5, r, s)
    spd = GR.plan_of(w, 9).shot_speed                  # (to the integer distance's truncation)
    assert abs(math.sqrt(sum(c * c for c in g.shots[0][3:6])) - spd) < 0.005 * spd


def test_bullets_fly():
    """A bullet flies straight at its speed for SHOT_LIFE frames, then is gone; one inside the
    terrain is gone at once; one that steps through the ship (no end within reach of it) hits
    it: 25, then its death; not while it is invulnerable; and the tally clears them."""
    from phgame import flight_ref as F
    w, g, s, r = fire_setup(2)
    r.state = GR.FREE
    p = [c * 16 for c in GR.ship_point(s)]
    up = [c >> 14 for c in s.u]
    g.shots[0][:] = [p[k] + 16 * up[k] // 8 for k in range(3)] + [16 * c // 256 for c in up] + [GR.SHOT_LIFE]
    g.ship_at = GR.ship_point(s)
    for f in range(GR.SHOT_LIFE):
        assert g.shots[0][6] == GR.SHOT_LIFE - f
        GR.shots_frame(g, w, s)
    assert g.shots[0][6] == 0 and g.dead == 0
    down = [-c for c in up]                            # into the ground beneath
    g.shots[0][:] = [c * 16 * 1000 // 1200 for c in GR.ship_point(s)] + [16 * c // 64 for c in down] + [9]
    GR.shots_frame(g, w, s)
    assert g.shots[0][6] == 0 and g.dead == 0
    h = [c >> 14 for c in s.h]                         # through the ship between frames
    step = round(0.08 * GR.S)
    start = [a * 16 - 16 * step * c // 2 // (1 << 14) for a, c in zip(GR.ship_point(s), h)]
    v = [16 * step * c // (1 << 14) for c in h]
    for invuln in (5, 0):
        g.invuln, g.score = invuln, 0
        g.shots[0][:] = start + v + [9]
        GR.shots_frame(g, w, s)
        if invuln:
            assert g.shots[0][6] == 8 and g.dead == 0
    assert g.shots[0][6] == 0 and g.score == GR.SCORE_SHOT and g.dead == GR.DEAD_FRAMES
    g.shots[1][:] = start + v + [9]
    GR.start_tally(g)
    assert g.shots == [[0] * GR.SHOT_WORDS] * GR.MAX_SHOTS


def ahead_dir(s, ahead: float, side: float = 0.0) -> tuple:
    """The direction (1.14) ``ahead`` rad in front of the ship (and ``side`` rad to its right)."""
    u = [c / (1 << 28) for c in s.u]
    h = [c / (1 << 28) for c in s.h]
    r = [h[1] * u[2] - h[2] * u[1], h[2] * u[0] - h[0] * u[2], h[0] * u[1] - h[1] * u[0]]
    d = [uc + hc * math.tan(ahead) + rc * math.tan(side) for uc, hc, rc in zip(u, h, r)]
    n = math.sqrt(sum(c * c for c in d))
    return tuple(round(c / n * (1 << 14)) for c in d)


def foe_setup(level: int, alt: float = 1.3):
    """A level's game attacking (its motherships present, launching nothing more for now),
    the ship hovering at ``alt``, vulnerable; no foe yet."""
    from phgame import flight_ref as F
    rad, w = world()
    g = GR.new_game(w)
    GR.start_level(g, w, level)
    plan = GR.plan_of(w, level)
    g.phase, g.present = GR.ATTACK, [1 if m < plan.ships else 0 for m in range(GR.NSHIPS)]
    g.left, g.spawn = [1 if m < plan.ships else 0 for m in range(GR.NSHIPS)], [10 ** 6] * GR.NSHIPS
    g.invuln = 0
    return rad, w, g, F.Ship.start(alt=alt)


def angle(a, b) -> float:
    """The angle between two directions (any scale)."""
    na, nb = math.sqrt(sum(c * c for c in a)), math.sqrt(sum(c * c for c in b))
    return math.acos(max(-1.0, min(1.0, sum(x * y for x, y in zip(a, b)) / na / nb)))


def test_foe_plans():
    """Bombers from level 3 (min(5, n - 1); from level 9 one more a level, to 10), pods from level 4 (min(3, n - 3)); their speeds
    the prototype's (bombers 0.05 rad/s, pods 0.03, swarmers 0.22) scaled as the raiders';
    the sines."""
    rad, w = world()
    assert [GR.plan_of(w, n).bombers for n in range(1, 16)] == [0, 0, 2, 3, 4, 5, 5, 5, 6, 7, 8, 9, 10, 10, 10]
    assert [GR.plan_of(w, n).pods for n in range(1, 11)] == [0, 0, 0, 1, 2, 3, 3, 3, 3, 3]
    for n in (3, 6, 9):
        p, speed = GR.plan_of(w, n), min(1.2, 0.5 + 0.1 * (n - 1))
        for step, rate in ((p.bomb_step, 0.05), (p.pod_step, 0.03), (p.swarm_step, 0.22)):
            assert abs(step[1] / (1 << 14) - rate * speed * GR.FRAME_DT) < 1e-4
    assert GR.SINES[256] == 1 << 14 and GR.sin16(-GR.TURN16 // 4) == -(1 << 14) and GR.cos16(0) == 1 << 14
    assert abs(GR.cos16(GR.TURN16 // 3) + (1 << 13)) <= 40      # (1024 steps)


def test_foes_launched_and_holding_the_level():
    """At the attack's start the level's bombers and pods leave the motherships in turn (level
    3: 2 bombers; 4: 3 and a pod; 6: 5 and 3), at 1.15-1.35 R (pods 1.35-1.5), heading across
    their direction; while one is about (or a swarmer) the level goes on; a baiter doesn't
    hold it."""
    rad, w = world()
    for level, nb, npod in ((3, 2, 0), (4, 3, 1), (6, 5, 3)):
        g = GR.new_game(w)
        GR.start_level(g, w, level)
        for _ in range(GR.WARP_FRAMES):
            GR.game_frame(g, w)
        assert g.phase == GR.ATTACK
        assert sorted(f[0] for f in g.foes if f[0]) == [GR.BOMBER] * nb + [GR.POD] * npod
        dirs = [tuple(w.ms_dirs[m]) for m in range(GR.plan_of(w, level).ships)]
        for f in g.foes:
            if f[0]:
                assert min(angle(f[1:4], d) for d in dirs) < 0.01 and abs(GR.dot28(f[1:4], f[4:7])) < 1 << 17
                lo, span = (GR.POD_LOW, GR.POD_SPAN) if f[0] == GR.POD else (GR.FOE_LOW, GR.FOE_SPAN)
                assert lo <= f[8] <= lo + span
        near = lambda f: min(range(len(dirs)), key=lambda m: angle(f[1:4], dirs[m]))
        assert {near(f) for f in g.foes if f[0] == GR.BOMBER} == set(range(len(dirs)))   # from each in turn
    g.left, g.raiders = [0, 0, 0, 0], [GR.Raider() for _ in range(GR.MAX_RAIDERS)]
    for kind in (GR.BOMBER, GR.POD, GR.SWARMER):
        for f in g.foes:
            f[:] = [0] * GR.FOE_WORDS
        GR.launch_foe(g, kind, w.ms_dirs[0])
        GR.level_frame(g, w)
        assert g.phase == GR.ATTACK, kind
    g.foes[0][0] = GR.BAITER
    GR.level_frame(g, w)
    assert g.phase == GR.DEPART
    GR.launch_foe(g, GR.POD, w.ms_dirs[0])
    GR.start_tally(g)
    assert not any(f[0] for f in g.foes)


def test_bombers_fly_and_lay_mines():
    """A bomber flies a great circle at its level's speed (0.05 rad/s scaled), its height on a
    sine about its own (0.08 R at 0.8 rad/s); seen, and within 1 R of the flying ship, it lays
    mines (Planetoid's 60/256 a tick) where it is, each hanging still for 12 s at level 3, 6 s
    longer each level; unseen, none."""
    rad, w, g, s = foe_setup(3)
    j = GR.launch_foe(g, GR.BOMBER, ahead_dir(s, 0.2))
    f = g.foes[j]
    start, base, alts = tuple(f[1:4]), f[8], []
    frames = round(2 * math.pi / 0.8 / GR.FRAME_DT)
    for _ in range(frames):
        GR.foes_frame(g, w, s)
        alts.append(f[7])
    assert not any(m[3] for m in g.mines)                            # (unseen)
    assert abs(angle(start, f[1:4]) - 0.05 * 0.7 * frames * GR.FRAME_DT) < 0.003
    assert abs(max(alts) - base - GR.BOMB_AMP) < 300 and abs(min(alts) - base + GR.BOMB_AMP) < 300
    g.seen[GR.MAX_RAIDERS + j] = 1
    laid = []
    for t in range(120):                                             # (within 1 R of the ship)
        before = [m[3] for m in g.mines]
        GR.foes_frame(g, w, s)
        for k, m in enumerate(g.mines):
            if before[k] == 0 and m[3] == GR.MINE_LIFE - 1:            # (a frame on, already)
                laid.append(t)
                assert math.dist(m[0:3], GR.foe_position(f)) < 0.02 * GR.S     # (then kept off the ground)
    odds = GR.MINE_ODDS / 2 ** 32
    assert abs(odds - 60 / 256 * 50 / 6 * 0.08) < 1e-9 and 0.6 * 120 * odds < len(laid) < 1.4 * 120 * odds
    for m in g.mines:                                                # every slot taken: no more
        m[:] = m if m[3] > 20 else [*GR.foe_position(f), GR.MINE_LIFE]
    held = [list(m) for m in g.mines]
    for _ in range(10):
        GR.foes_frame(g, w, s)
    assert [m[0:3] for m in g.mines] == [m[0:3] for m in held]       # still, and no more
    assert [m[3] for m in g.mines] == [m[3] - 10 for m in held]
    f[:] = [0] * GR.FOE_WORDS
    for _ in range(GR.MINE_LIFE):
        GR.foes_frame(g, w, s)
    assert not any(m[3] for m in g.mines)
    lives = [GR.plan_of(w, n).mine_life * GR.FRAME_DT for n in (3, 4, 9, 16, 20)]     # longer each level
    assert [round(v) for v in lives] == [12, 18, 48, 90, 90]


def test_a_mine_kills_the_ship():
    """The ship flying through a mine between frames (swept: within 0.025 R of its step): 25,
    then its death; not while invulnerable; a mine beside its path, nothing."""
    from phgame import flight_ref as F
    from phgame.radial_ref import radius
    rad, w, g, s = foe_setup(3)
    for _ in range(80):                                 # at full speed
        F.tick(s, F.KEY_THRUST, lambda d: radius(rad, d))
    side = GR.ship_axes(s)[1]
    for invuln in (3, 0):
        g.invuln, g.score = invuln, 0
        g.ship_at = GR.ship_point(s)
        for _ in range(2):
            F.tick(s, F.KEY_THRUST, lambda d: radius(rad, d))
        mid = [(a + b) // 2 for a, b in zip(g.ship_at, GR.ship_point(s))]
        assert math.dist(g.ship_at, GR.ship_point(s)) > 0.025 * GR.S            # (a step longer than the reach)
        g.mines[0][:] = mid + [50]
        g.mines[1][:] = [a + (c * round(0.05 * GR.S) >> 14) for a, c in zip(mid, side)] + [50]
        GR.mines_frame(g, s)
        assert g.mines[1][3] == 49
        if invuln:
            assert g.mines[0][3] == 49 and g.dead == 0
    assert g.mines[0][3] == 0 and g.score == GR.SCORE_SHOT and g.dead == GR.DEAD_FRAMES


def test_pods_burst_into_swarmers():
    """A pod drifts (0.03 rad/s scaled); however it dies (shot: 1000; rammed) it releases 5-12
    swarmers where it was, heading every way, into the free slots (the rest lost); its burst
    red, magenta and white."""
    rad, w, g, s = foe_setup(4)
    j = GR.launch_foe(g, GR.POD, ahead_dir(s, 0.4))
    start = tuple(g.foes[j][1:4])
    for _ in range(100):
        GR.foes_frame(g, w, s)
    assert abs(angle(start, g.foes[j][1:4]) - 0.03 * 0.8 * 100 * GR.FRAME_DT) < 0.002
    counts = set()
    for _ in range(40):
        for f in g.foes:
            f[:] = [0] * GR.FOE_WORDS
        j = GR.launch_foe(g, GR.POD, ahead_dir(s, 0.4))
        d, alt = tuple(g.foes[j][1:4]), g.foes[j][7]
        g.score = 0
        GR.kill_foe(g, j)
        swarmers = [f for f in g.foes if f[0] == GR.SWARMER]
        counts.add(len(swarmers))
        assert g.score == 1000 and all(tuple(f[1:4]) == d and f[7] == alt and f[12] == 0 for f in swarmers)
        assert len({tuple(f[4:7]) for f in swarmers}) == len(swarmers)
    assert min(counts) == 5 and max(counts) == 12
    colours = {p[7] for p in g.particles if p[6]}
    assert colours == {GR.RED, GR.MAGENTA, GR.WHITE}
    for f in g.foes:                                    # the slots nearly full
        f[:] = [0] * GR.FOE_WORDS
    for _ in range(GR.EARLY_FOES - 2):
        GR.launch_foe(g, GR.BOMBER, w.ms_dirs[0])
    GR.kill_foe(g, GR.launch_foe(g, GR.POD, ahead_dir(s, 0.4)))
    assert sum(f[0] == GR.SWARMER for f in g.foes) == 2
    assert all(f[0] for f in g.foes[:GR.EARLY_FOES]) and not any(f[0] for f in g.foes[GR.EARLY_FOES:])
    g.level = GR.BUSY_FROM                              # (every slot from BUSY_FROM)
    assert GR.launch_foe(g, GR.BOMBER, w.ms_dirs[0]) == GR.EARLY_FOES
    g.level = 4
    for f in g.foes:                                    # rammed
        f[:] = [0] * GR.FOE_WORDS
    GR.launch_foe(g, GR.POD, ahead_dir(s, 0.0), s.alt)
    lives, score = g.lives, g.score
    GR.foes_frame(g, w, s)
    assert g.lives == lives - 1 and g.dead == GR.DEAD_FRAMES and g.score == score + 1000
    assert sum(f[0] == GR.SWARMER for f in g.foes) >= 5


def test_swarmers_spray_away():
    """A pod destroyed near the ship (issue #6): its swarmers sprayed out in a cone, each heading
    within 40 degrees of straight away from the ship (where it was last frame), not all one way;
    then they fly out (farther from the ship) before turning back to rush it."""
    from phgame import flight_ref as F
    rad, w, g, s = foe_setup(4)
    g.ship_at = GR.ship_point(s)
    d = ahead_dir(s, 0.12, 0.05)
    j = GR.launch_foe(g, GR.POD, d, s.alt)
    GR.kill_foe(g, j)
    swarm = [f for f in g.foes if f[0] == GR.SWARMER]
    assert len(swarm) >= GR.POD_SWARM_MIN
    u = [c / (1 << 14) for c in F.hi(s.u)]
    dd = [c / (1 << 14) for c in d]
    k = sum(a * b for a, b in zip(u, dd))
    away = [k * b - a for a, b in zip(u, dd)]
    n = math.sqrt(sum(c * c for c in away))
    away = [c / n for c in away]
    cones = [sum(a * b / (1 << 14) for a, b in zip(away, f[4:7])) for f in swarm]
    assert min(cones) > math.cos(math.radians(40)) - 0.01 and max(cones) - min(cones) > 0.03, cones
    before = [angle(f[1:4], F.hi(s.u)) for f in swarm]
    for _ in range(3):
        GR.game_frame(g, w, s, w.radius(F.hi(s.u)), 0)
    after = [angle(f[1:4], F.hi(s.u)) for f in g.foes if f[0] == GR.SWARMER]
    assert all(a > b for a, b in zip(after, before)), (before, after)


def test_swarmers_swing_through_and_shoot():
    """Swarmers rush the ship (0.22 rad/s scaled), past it, on to 0.25 rad and back, about its
    height; shooting as they come (Planetoid's 30/256 a tick), if seen; Planetoid's swarmer
    sound now and then (15/256 a tick); flying into the ship destroys both (250)."""
    rad, w, g, s = foe_setup(6)
    g.invuln = 10 ** 6
    j = GR.launch_foe(g, GR.SWARMER, ahead_dir(s, 0.4), round(1.2 * GR.A16))
    f = g.foes[j]
    offs, comings, sounds = [], set(), 0
    for _ in range(400):
        g.sounds = 0
        GR.foes_frame(g, w, s)
        offs.append(angle(f[1:4], s.u))
        comings.add(f[12])
        sounds += bool(g.sounds & 1 << GR.SND_SWARMER)
    assert max(offs[50:]) < 0.27 and min(offs) < 0.04 and comings == {0, 1}
    assert sum(1 for a, b in zip(offs, offs[1:]) if a < 0.03 <= b) >= 3          # its swings
    assert abs(f[7] - s.alt) <= GR.SWARM_AMP + GR.SWARM_CLIMB
    p = GR.SWARM_SND_ODDS / 2 ** 32
    assert 0.4 * 400 * p < sounds < 2 * 400 * p
    assert not any(b[6] for b in g.shots)                                       # (unseen)
    g.seen[GR.MAX_RAIDERS + j] = 1
    fired = 0
    for _ in range(3000):
        coming = f[12]
        GR.foes_frame(g, w, s)
        if any(b[6] for b in g.shots):
            assert coming or f[12]
            fired += 1
            for b in g.shots:
                b[6] = 0
    p = GR.SWARM_ODDS / 2 ** 32
    assert 0.2 * 3000 * p < fired < 0.9 * 3000 * p, fired           # (coming, and within 1 R)
    g.invuln, f[1:4], f[7], f[12] = 0, [c >> 14 for c in s.u], s.alt, 0
    score, lives = g.score, g.lives
    GR.foes_frame(g, w, s)
    assert f[0] == GR.FREE_FOE and g.lives == lives - 1 and g.score == score + 250


def test_baiters_harry():
    """From 3 minutes into a level, attacking, a baiter every 10 s, three at most, from the
    nearest mothership present: each takes a station off a forward flank (0.95 rad off the
    heading, 0.2 rad away), keeps pace however fast the ship flies, sweeps across in front of
    its nose to the other flank every 4-7 s on station, never nearer than 0.12 rad, at the
    height of the beam at its distance; it shoots, if seen, on station or sweeping."""
    from phgame import flight_ref as F
    from phgame.live import demo_keys
    from phgame.radial_ref import radius
    rad, w, g, s = foe_setup(2)
    g.invuln = 10 ** 6
    g.level_t = GR.BAIT_FROM - 5
    ground = radius(rad, F.hi(s.u))
    launched, bearings, sweeps, offs, below, fired = [], [], 0, [], [], 0
    for t in range(1600):
        keys = demo_keys(2 * t) if t > 700 else 0
        for _ in range(2):
            ground = F.tick(s, keys, lambda d: radius(rad, d))
        if t == 800:
            g.seen = [1] * GR.NSEEN
        before = [list(f) for f in g.foes]
        GR.game_frame(g, w, s, ground, keys)
        fired += any(b[6] for b in g.shots)
        for b in g.shots:
            b[6] = 0
        h, side, u = GR.ship_axes(s)
        for f0, f in zip(before, g.foes):
            if f[0] != GR.BAITER:
                continue
            if f0[0] == GR.FREE_FOE:
                launched.append(t)
                nearest = max(range(2), key=lambda m: GR.dot28(g.ms_d[m], u))      # (drifting: issue #11)
                assert tuple(f0[1:4]) == (0, 0, 0) and abs(f[12]) == GR.BAIT_FLANK
                assert angle(f[1:4], g.ms_d[nearest]) < 0.1
                continue
            off = angle(f[1:4], s.u)
            if t > 300:
                offs.append(off)
            sweeps += f0[13] == 0 and f[13] != 0
            if f[8] and f[13] == 0:                     # on station
                bearings.append(abs(math.atan2(GR.dot28(f[1:4], side), GR.dot28(f[1:4], h))))
                cos14, sin14 = GR.beam_tilt(s)
                reach = off * s.alt / GR.A16
                beam = math.hypot(s.alt / GR.A16 + reach * sin14 / (1 << 14), reach * cos14 / (1 << 14))
                below.append(f[7] / GR.A16 - beam)
    assert launched[:3] == [5, 5 + GR.BAIT_EVERY, 5 + 2 * GR.BAIT_EVERY] and len(launched) == 3
    assert min(offs) >= 0.1195 and 0.16 < sum(offs) / len(offs) < 0.22
    assert 0.85 < sum(bearings) / len(bearings) < 1.05
    assert sweeps >= 12
    assert max(abs(b) for b in below) < 0.03                             # at the beam's height
    assert fired > 20 and not any(b[6] for b in g.shots)


def on_beam(s, t: float) -> tuple:
    """(direction 1.14, height A16) of the point ``t`` R along the ship's beam."""
    cos14, sin14 = GR.beam_tilt(s)
    u, h = [c / (1 << 28) for c in s.u], [c / (1 << 28) for c in s.h]
    a = s.alt / GR.A16
    p = [uc * a + t * (hc * cos14 + uc * sin14) / (1 << 14) for uc, hc in zip(u, h)]
    n = math.sqrt(sum(c * c for c in p))
    return tuple(round(c / n * (1 << 14)) for c in p), round(n * GR.A16)


def test_smart_bomb():
    """Shift (KEY_BOMB, a frame): Planetoid's smart bomb, 3 at the start, one more with each
    extra life: every raider and foe within 0.75 R of the ship destroyed as if shot (a pod's
    swarmers too: the second pass), the mines there gone, the background white 2 frames; those
    farther, the humans and the motherships spared; none left, nothing."""
    from phgame import flight_ref as F
    from phgame.radial_ref import radius
    rad, w = world()
    g = GR.new_game(w)
    GR.start_level(g, w, 4)
    s = F.Ship.start(alt=1.25)
    g.invuln = 0
    assert g.bombs == GR.SMART_BOMBS == 3
    near, far = g.raiders[0], g.raiders[1]
    for r, ahead in ((near, 0.2), (far, 0.9)):
        r.state, r.d, r.alt = GR.PATROL, ahead_dir(s, ahead / 1.25), s.alt
    assert GR.launch_foe(g, GR.POD, *on_beam(s, 0.3)) >= 0
    g.mines[0][:] = [a + (c * round(0.1 * GR.S) >> 14) for a, c in zip(GR.ship_point(s), F.hi(s.h))] + [GR.MINE_LIFE]
    humans, hp, score = list(g.humans), list(g.hp), g.score
    ground = radius(rad, F.hi(s.u))
    GR.game_frame(g, w, s, ground, GR.KEY_BOMB)
    assert g.bombs == 2 and near.state == GR.FREE and far.state != GR.FREE
    assert not any(f[0] for f in g.foes) and g.mines[0][3] == 0          # the pod and its swarmers; the mine
    assert g.score > score + GR.SCORE_RAIDER + GR.FOE_SCORES[GR.POD] + 4 * GR.FOE_SCORES[GR.SWARMER]
    assert g.humans == humans and g.hp == hp
    whites = []
    for _ in range(3):
        whites.append(GR.palette(g)[0] == (GR.BLACK, GR.WHITE))
        GR.game_frame(g, w, s, ground, 0)
    assert whites == [True, True, False]
    for left in (1, 0, 0):                                               # the last two, then none
        GR.game_frame(g, w, s, ground, GR.KEY_BOMB)
        assert g.bombs == left
    assert far.state != GR.FREE and g.blast == GR.BLAST_FRAMES - 1          # (none: the flash not again)
    g.score = g.next_life                                                # an extra life: a bomb
    GR.extra_lives(g)
    assert g.bombs == 1


def test_the_motherships_closeness():
    """The nearest present mothership's closeness (game_ref.near_of: the throb's): 0 from
    NEAR_FAR (1.5 R) on, 63 within NEAR_CLOSE (0.5 R), smoothstepped between, rising as the ship
    nears it; 0 once the planet is lost."""
    from phgame import flight_ref as F
    rad, w = world()
    g = GR.new_game(w)
    GR.start_level(g, w, 4)
    g.present = [1] + [0] * (len(g.present) - 1)                  # (one arrived)
    centre = g.ms_centre[0]
    d = [c / math.hypot(*centre) for c in centre]
    seen = []
    for alt in (0.3, 0.9, 1.1, 1.3, 1.45, 1.6):                   # (the centre at MS_RADIUS: 1.9 R)
        s = F.Ship.start(alt=alt)
        s.u = tuple(round(c * (1 << 28)) for c in d)
        seen.append(GR.near_of(g, s))
    assert seen[0] == 0 and seen[-1] == 63 and seen == sorted(seen) and 0 < seen[2] < 63, seen
    g.phase = GR.BEAMS
    assert GR.near_of(g, s) == 0


def test_the_carriers_whine():
    """The nearest raider carrying a human (game_ref.whine_of: the whine's): its closeness (0
    from WHINE_FAR, 1 R, on; 63 within 0.25 R), its height (0 at 1 R, rising) and its side (0
    left, 3 dead ahead, 6 right); a raider not carrying, none; none once the planet is lost."""
    from phgame import flight_ref as F
    rad, w = world()
    g = GR.new_game(w)
    GR.start_level(g, w, 4)
    s = F.Ship.start(alt=1.25)
    for r in g.raiders:
        r.state = GR.FREE
    r = g.raiders[0]
    r.state, r.carrying = GR.ABDUCT, 3
    _, side, _ = GR.ship_axes(s)
    seen = []
    for ahead, across, alt in ((1.2, 0, 1.25), (0.5, 0, 1.25), (0.15, 0, 1.3), (0.3, -0.3, 1.25), (0.3, 0.3, 1.25)):
        r.d, r.alt = ahead_dir(s, ahead / 1.25, across / 1.25), round(alt * GR.A16)
        seen.append(GR.whine_of(g, s))
    far, mid, close, left, right = seen
    assert far == (0, 0, 0) and 0 < mid[0] < 63 and close[0] == 63 and mid[2] == 3, seen
    assert close[1] > mid[1] > 0 and left[2] < 3 < right[2], seen          # (across: the ship's right)
    r.carrying = -1
    assert GR.whine_of(g, s) == (0, 0, 0)
    r.carrying = 3
    g.phase = GR.BEAMS
    assert GR.whine_of(g, s) == (0, 0, 0)


def test_a_crash_bursts_at_once():
    """Flown into the terrain, the ship bursts that frame (shrapnel, the burst's sound): no
    white frame, no flashing, as a hit's."""
    from phgame import flight_ref as F
    from phgame.radial_ref import radius
    rad, w = world()
    g = GR.new_game(w)
    s = F.Ship.start(alt=1.25)
    g.invuln = 0
    ground = radius(rad, F.hi(s.u))
    s.alt = ground * 16 - 1
    GR.game_frame(g, w, s, ground, 0)
    assert g.dead == GR.SHRAP_START and g.lives == GR.LIVES - 1 and g.sounds & 1 << GR.SND_SHIP
    assert GR.palette(g)[0] == (GR.BLACK, GR.BLACK) and not g.shown


def test_the_laser_hits_foes():
    """The laser's beam destroys the nearest raider or foe along it (Planetoid's scores: a
    bomber 250, a baiter 150), stopping there; a raider of equals."""
    rad, w, g, s = foe_setup(4)
    for kind, score in ((GR.BOMBER, 250), (GR.BAITER, 150), (GR.SWARMER, 250), (GR.POD, 1000)):
        for f in g.foes:
            f[:] = [0] * GR.FOE_WORDS
        far = GR.launch_foe(g, kind, *on_beam(s, 0.3))
        near = GR.launch_foe(g, GR.BOMBER, *on_beam(s, 0.15))
        g.foes[near][0] = kind
        g.score = 0
        assert GR.fire_laser(g, w, s)
        for _ in range(6):
            GR.beams_frame(g)
        assert g.foes[near][0] == (GR.SWARMER if kind == GR.POD else GR.FREE_FOE)    # (a pod's swarmers)
        assert g.foes[far][0] == kind and g.score == score
        assert abs(g.beams[0][6] - 0.15 * GR.S) < 0.005 * GR.S
        g.beams[0][9] = 0
    r = g.raiders[5]
    for f in g.foes:
        f[:] = [0] * GR.FOE_WORDS
    j = GR.launch_foe(g, GR.BOMBER, *on_beam(s, 0.2))
    r.state, r.d, r.alt, r.phase = GR.PATROL, tuple(g.foes[j][1:4]), g.foes[j][7], 0
    GR.fire_laser(g, w, s)
    for _ in range(6):
        GR.beams_frame(g)
    assert r.state == GR.FREE and g.foes[j][0] == GR.BOMBER


def test_foe_contacts():
    """The scanner shows the foes as the prototype: bombers magenta, pods and swarmers red,
    baiters green."""
    from phgame import hud_ref as HUD
    from phgame import motherships_ref as MS
    rad, w, g, s = foe_setup(6)
    doc = json.loads(GEOMETRY_FILEPATH.read_text())
    centres = HUD.ms_centres(MS.build(doc))

    def sticks():
        items = HUD.hud_items(g, s, 1000, centres)
        return items, {c: sum(1 for cc, l in items if cc == c and l[0] == l[2] and 40 < l[0] < 120)
                       for c in (HUD.MAGENTA, HUD.RED, HUD.GREEN)}
    _, none = sticks()
    for k, kind in enumerate((GR.BOMBER, GR.POD, GR.SWARMER, GR.BAITER)):
        GR.launch_foe(g, kind, ahead_dir(s, 0.1 * k + 0.1), s.alt)
    items, some = sticks()
    assert {c: some[c] - none[c] for c in some} == {HUD.MAGENTA: 1, HUD.RED: 2, HUD.GREEN: 1}
    colours = [c for c, _ in items]
    order = [c for k, c in enumerate(colours) if k == 0 or colours[k - 1] != c]
    m = order.index(HUD.MAGENTA)                                # (the contacts: by colour, after the altimeter's)
    assert order[m:m + 3] == [HUD.MAGENTA, HUD.RED, HUD.GREEN]


def test_block_round_trip():
    rad, w = world()
    g = GR.new_game(w)
    for _ in range(400):
        GR.game_frame(g, w)
    assert GR.block_words(GR.game_from_words(GR.block_words(g))) == GR.block_words(g)
    assert 4 * len(GR.block_words(g)) == GR.BLOCK_BYTES


def scenario_play(rad, w):
    """The ship flown, climbing and dived into the terrain now and then, firing: deaths,
    returns, game over."""
    from phgame import flight_ref as F
    from phgame.live import demo_keys
    from phgame.radial_ref import radius
    g = GR.new_game(w)
    s = F.Ship.start(alt=1.2)

    def keys(f):
        fire = GR.KEY_FIRE if f % 100 < 60 else 0
        climb = F.KEY_UP if 250 <= f % 400 < 290 else 0      # (firing nose-up too)
        return (F.KEY_DOWN | F.KEY_THRUST if f % 400 > 300 else demo_keys(2 * f) | climb) | fire
    return g, s, keys


def scenario_collide(rad, w):
    """A raider carrying a human on top of the ship: both destroyed, the captive falls; some
    humans falling from safe heights (to land elsewhere, and be sought there), one from too
    high."""
    from phgame import flight_ref as F
    from phgame.live import demo_keys
    g = GR.new_game(w)
    s = F.Ship.start(alt=1.2)
    g.invuln = 0
    r = g.raiders[5]
    u = F.hi(s.u)
    r.state, r.d, r.alt, r.target, r.carrying, r.ground = GR.ABDUCT, u, s.alt, -1, 6, w.radius(u) * 16
    g.humans[6] = GR.CARRIED
    for i in range(4):
        g.humans[i] = GR.FALLING
        g.hr[i] = g.hdrop[i] = w.radius(g.hd[i]) * 16 + round(0.05 * GR.A16) * (i + 1) // 2
    g.humans[4] = GR.FALLING
    g.hr[4] = g.hdrop[4] = w.radius(g.hd[4]) * 16 + round(0.3 * GR.A16)
    return g, s, lambda f: demo_keys(2 * f)


def scenario_rescue(rad, w):
    """A human falling just beneath the ship: held by the tractor beam, reeled in (cargo),
    delivered by diving low; then more falling and the ship destroyed with cargo."""
    from phgame import flight_ref as F
    g = GR.new_game(w)
    s = F.Ship.start(alt=1.2)
    g.invuln = 0
    for i, below in ((7, 0.08), (8, 0.12)):
        g.humans[i] = GR.FALLING
        g.hd[i] = F.hi(s.u)
        g.hr[i] = g.hdrop[i] = s.alt - round(below * GR.A16)

    def keys(f):
        return F.KEY_DOWN if 30 <= f < 75 or 300 <= f < 400 else (F.KEY_UP if 75 <= f < 120 else 0)
    return g, s, keys


def scenario_shoot(rad, w):
    """A raider 0.12 R ahead at the ship's height and the laser held: beams run out (fixed where
    fired, head and tail), one reaches it and destroys it; more fly on."""
    import math
    from phgame import flight_ref as F
    g = GR.new_game(w)
    s = F.Ship.start(alt=1.2)
    g.invuln = 0
    u = [c / (1 << 28) for c in s.u]
    h = [c / (1 << 28) for c in s.h]
    a = 0.12 / 1.2                                      # 0.12 R ahead, at the ship's height
    d = [uc * math.cos(a) + hc * math.sin(a) for uc, hc in zip(u, h)]
    r = g.raiders[5]
    r.state, r.d, r.alt, r.target, r.carrying = GR.PATROL, tuple(round(c * (1 << 14)) for c in d), s.alt, -1, -1
    r.ground = w.radius(r.d) * 16
    return g, s, lambda f: GR.KEY_FIRE if f < 40 else 0


def scenario_levels(rad, w):
    """Quick levels (a raider a mothership: game_ref.level_plan's quick), the ship flying the demo
    route and firing: levels 1 to 3, each arriving, launching, departing, its tally."""
    from phgame import flight_ref as F
    from phgame.live import demo_keys
    g = GR.new_game(w)
    s = F.Ship.start(alt=1.2)

    def keys(f):
        return demo_keys(2 * f) | (F.KEY_UP if 250 <= f % 400 < 290 else 0) | (GR.KEY_FIRE if f % 100 < 60 else 0)
    return g, s, keys


scenario_levels.quick = True
scenario_levels.frames = 3000
scenario_levels.seen = lambda f: [1] * GR.NSEEN      # (every raider seen: level 1's still never shoot)


def scenario_fire(rad, w):
    """Level 2, the ship hovering, a raider 0.3 R ahead at its height: seen and not by turns
    (each raider half the time), it shoots; a bullet hits the ship (25, its death); again
    after its return."""
    import math
    from phgame import flight_ref as F
    g = GR.new_game(w)
    GR.start_level(g, w, 2)
    s = F.Ship.start(alt=1.2)
    g.invuln = 0
    u = [c / (1 << 28) for c in s.u]
    h = [c / (1 << 28) for c in s.h]
    a = 0.3 / 1.2
    d = [uc * math.cos(a) + hc * math.sin(a) for uc, hc in zip(u, h)]
    r = g.raiders[5]
    r.state, r.d, r.alt, r.target, r.carrying = GR.PATROL, tuple(round(c * (1 << 14)) for c in d), s.alt, -1, -1
    r.ground = w.radius(r.d) * 16
    return g, s, lambda f: 0


scenario_fire.seen = lambda f: [(f // 50 + k) % 2 for k in range(GR.NSEEN)]


def scenario_flak(rad, w):
    """Level 9 (the bullets fastest), every raider seen, the ship flying the demo route low:
    bullets miss and run out of time, fly out of the band, or into the terrain."""
    from phgame import flight_ref as F
    from phgame.live import demo_keys
    g = GR.new_game(w)
    GR.start_level(g, w, 9)
    s = F.Ship.start(alt=1.1)
    g.invuln = 100000                               # (no death's reset to scatter the shooters)
    return g, s, lambda f: demo_keys(2 * f)


scenario_flak.seen = lambda f: [1] * GR.NSEEN
scenario_flak.frames = 2000     # (long enough for a bullet into the terrain, aimed beside the ship)


def scenario_bombers(rad, w):
    """Level 3, every foe seen: its two bombers launched at the attack's start, and another a
    little ahead of the ship at its height, laying mines, and a mine in its path; the ship
    hovers, then flies on (into the mine); again after its return."""
    from phgame import flight_ref as F
    g = GR.new_game(w)
    GR.start_level(g, w, 3)
    s = F.Ship.start(alt=1.25)
    g.invuln = 0
    GR.launch_foe(g, GR.BOMBER, ahead_dir(s, 0.06, 0.03), s.alt)
    g.mines[0][:] = [a + (c * round(0.1 * GR.S) >> 14) for a, c in zip(GR.ship_point(s), F.hi(s.h))] + [GR.MINE_LIFE]
    return g, s, lambda f: F.KEY_THRUST if 30 < f % 300 < 200 else 0


scenario_bombers.seen = lambda f: [1] * GR.NSEEN


def scenario_pods(rad, w):
    """Level 4, every foe seen: a pod on the ship's beam and the laser held: it bursts into
    swarmers, which swing through and back, shooting and ramming; the ship hovers."""
    from phgame import flight_ref as F
    g = GR.new_game(w)
    GR.start_level(g, w, 4)
    s = F.Ship.start(alt=1.3)
    g.invuln = 0
    GR.launch_foe(g, GR.POD, *on_beam(s, 0.3))
    return g, s, lambda f: GR.KEY_FIRE if 30 <= f < 60 or f % 200 < 20 else 0


scenario_pods.seen = lambda f: [1] * GR.NSEEN


def scenario_smart(rad, w):
    """Level 4: a raider and a pod near the ship, a raider farther, a mine near; Shift at
    frames 20, 60, 100 and 140 (the last with none left); the ship hovers, then flies on."""
    from phgame import flight_ref as F
    g = GR.new_game(w)
    GR.start_level(g, w, 4)
    s = F.Ship.start(alt=1.25)
    g.invuln = 0
    for r, ahead in ((g.raiders[0], 0.2), (g.raiders[1], 0.9)):
        r.state, r.d, r.alt = GR.PATROL, ahead_dir(s, ahead / 1.25), s.alt
    GR.launch_foe(g, GR.POD, *on_beam(s, 0.3))
    g.mines[0][:] = [a + (c * round(0.1 * GR.S) >> 14) for a, c in zip(GR.ship_point(s), F.hi(s.h))] + [GR.MINE_LIFE]
    return g, s, lambda f: GR.KEY_BOMB if f in (20, 60, 100, 140) else F.KEY_THRUST if f > 150 else 0


scenario_smart.frames = 300


def scenario_crash(rad, w):
    """The ship, low, diving at full thrust into the terrain: it bursts at once (no white frame,
    no flashing), then returns, and dives again."""
    from phgame import flight_ref as F
    g = GR.new_game(w)
    s = F.Ship.start(alt=1.1)
    g.invuln = 0
    return g, s, lambda f: F.KEY_DOWN | F.KEY_THRUST


scenario_crash.frames = 200


def scenario_baiters(rad, w):
    """Level 2 lingering (3 minutes in), every foe seen, the ship flying the demo route and
    firing now and then: baiters launched from the nearest mothership, taking their stations,
    sweeping, shooting, some shot."""
    from phgame import flight_ref as F
    from phgame.live import demo_keys
    g = GR.new_game(w)
    GR.start_level(g, w, 2)
    g.level_t = GR.BAIT_FROM - 20
    s = F.Ship.start(alt=1.3)

    def keys(f):
        return (demo_keys(2 * f) if f > 300 else 0) | (GR.KEY_FIRE if f % 60 < 30 else 0)
    return g, s, keys


scenario_baiters.seen = lambda f: [1] * GR.NSEEN


def scenario_restore(rad, w):
    """Level 4's end, humans lost, one falling and one the ship's cargo, the score short of
    10,000 by less than the tally's bonus: its tally (an extra life), then level 5 (the humans
    restored, three motherships launching, the ship hovering among their raiders)."""
    from phgame import flight_ref as F
    g = GR.new_game(w)
    s = F.Ship.start(alt=1.2)
    GR.start_level(g, w, 4)
    g.phase, g.left, g.present = GR.ATTACK, [0, 0, 0, 0], [1, 1, 0, 0]
    for i in range(0, 20, 2):
        g.humans[i] = GR.LOST
    g.humans[1], g.hr[1], g.hdrop[1] = GR.FALLING, g.hr[1] + 500, g.hr[1] + 500
    g.humans[3], g.cargo = GR.CARGO, 3
    g.score = 10000 - 3 * 400 - 250 + 1
    return g, s, lambda f: 0


def scenario_planet_lost(rad, w):
    """Quick level 2, the ship flying the demo route and firing now and then: Z X H (the quick
    disc's key) loses every human: the motherships warp ahead of the ship and fire their beams
    (the camera tilting up), the planetoid breaks up, and the battle in space: the ship climbs
    to the band's ceiling and back down, the motherships' escorts launch, swarm and shoot."""
    from phgame import flight_ref as F
    from phgame.live import demo_keys
    g = GR.new_game(w)
    GR.start_level(g, w, 2)
    s = F.Ship.start(alt=1.25)

    def keys(f):
        k = (demo_keys(2 * f) if 200 < f < 600 else 0) | (GR.KEY_FIRE if f % 90 < 20 else 0)
        if f in (40, 41):                       # (then coasting: the escorts, slower, catch up)
            k = GR.KEY_BOTH | GR.KEY_HUD
        if 150 <= f < 300:
            k |= F.KEY_UP
        elif 420 <= f < 480:
            k |= F.KEY_DOWN
        return k
    return g, s, keys


scenario_planet_lost.quick = True
scenario_planet_lost.frames = 900
scenario_planet_lost.seen = lambda f: [1] * GR.NSEEN


def scenario_late(rad, w):
    """Level 14, everything seen: four motherships, more than EARLY_RAIDERS raiders about and, a pod
    on the beam shot, more than EARLY_FOES foes; the ship hovers, then flies the demo route."""
    from phgame import flight_ref as F
    from phgame.live import demo_keys
    g = GR.new_game(w)
    GR.start_level(g, w, 14)
    s = F.Ship.start(alt=1.3)
    g.invuln = 100000
    GR.launch_foe(g, GR.POD, *on_beam(s, 0.3))
    return g, s, lambda f: GR.KEY_FIRE if f < 20 else demo_keys(2 * f) if f > 300 else 0


scenario_late.seen = lambda f: [1] * GR.NSEEN
scenario_late.frames = 1200


def test_late_levels_fill_the_slots():
    """From BUSY_FROM up to MAX_RAIDERS raiders and MAX_FOES foes are about (scenario_late); before
    it, at most EARLY_RAIDERS and EARLY_FOES, however many are left to launch."""
    rad, w = world()
    g, s, keys = scenario_late(rad, w)
    raiders = foes = 0
    for f in range(scenario_late.frames):
        GR.game_frame(g, w, s, w.radius(s_dir(s)), keys(f) & GR.KEY_FIRE)
        raiders, foes = max(raiders, GR.alive(g)), max(foes, sum(x[0] != 0 for x in g.foes))
    assert GR.EARLY_RAIDERS < raiders <= GR.MAX_RAIDERS and foes > GR.EARLY_FOES, (raiders, foes)
    assert g.level != 14 or sum(g.present) == 4
    g = GR.new_game(w)
    GR.start_level(g, w, 8)
    for _ in range(1500):
        GR.game_frame(g, w)
        assert GR.alive(g) <= GR.EARLY_RAIDERS


def s_dir(s):
    from phgame import flight_ref as F
    return F.hi(s.u)


def scenario_four_lost(rad, w):
    """scenario_planet_lost at level 9: four motherships' beams, stations and escorts."""
    g, s, keys = scenario_planet_lost(rad, w)
    GR.start_level(g, w, 9)
    return g, s, keys


scenario_four_lost.quick = True
scenario_four_lost.frames = 700
scenario_four_lost.seen = lambda f: [1] * GR.NSEEN


def scenario_one_left(rad, w):
    """Quick level 2, the ship flying the demo route: Z X L (the quick disc's key) leaves one
    human, the one nearest a mothership, every other lost; the raiders seek it."""
    from phgame import flight_ref as F
    from phgame.live import demo_keys
    g = GR.new_game(w)
    GR.start_level(g, w, 2)
    s = F.Ship.start(alt=1.25)

    def keys(f):
        if f in (40, 41):
            return GR.KEY_BOTH | GR.KEY_FIRE
        return demo_keys(2 * f) if f > 60 else 0
    return g, s, keys


scenario_one_left.quick = True
scenario_one_left.frames = 400


def scenario_skip_level(rad, w):
    """Quick level 2, its raiders about: Z X C (the quick disc's key) skips the level: the
    motherships warp out at once, the tally, and level 3."""
    from phgame import flight_ref as F
    g = GR.new_game(w)
    GR.start_level(g, w, 2)
    s = F.Ship.start(alt=1.25)

    def keys(f):
        return GR.KEY_BOTH | GR.KEY_REVERSE if f in (120, 121) else 0
    return g, s, keys


scenario_skip_level.quick = True
scenario_skip_level.frames = 300


def battle_setup(w, left=(2, 1, 0)):
    """Level 2 in space: two motherships, their lower apexes both on the ship's beam (0.30 and 0.46
    R along it: the ship hovering at 1.82 R), each SPACE_HP hits from destruction, with left
    raiders to launch as escorts (soon)."""
    import math
    from phgame import flight_ref as F
    g = GR.new_game(w)
    GR.start_level(g, w, 2)
    for i in range(GR.NHUMANS):
        g.humans[i] = GR.LOST
    g.phase, g.phase_t, g.gone, g.debris = GR.SPACE, 0, 1, 200
    g.present, g.hp, g.left, g.spawn = [1, 1, 0, 0], [GR.SPACE_HP, GR.SPACE_HP, 0, 0], [*left, 0], [20, 60, 0, 0]
    s = F.Ship.start(alt=1.818)
    s.space = 1
    u = [c / (1 << 28) for c in s.u]
    h = [c / (1 << 28) for c in s.h]
    sn, cs = math.sin(math.radians(12)), math.cos(math.radians(12))
    a = s.alt / GR.A16
    for m, length in ((0, 0.301), (1, 0.455)):
        p = [a * uc + length * (cs * hc - sn * uc) for uc, hc in zip(u, h)]
        n = math.sqrt(sum(c * c for c in p))
        GR.place_ship(g, m, tuple(round(c / n * (1 << 14)) for c in p))
    return g, s


def hull_setup(w):
    """battle_setup with the ship at 1.94 R and mothership 0's centre on its beam 0.30 R along it
    (its hull in the way, its weak spot 0.12 R below: out of reach), mothership 1's 0.25 R to the
    beam's side, 0.40 R along it (missed)."""
    import math
    from phgame import flight_ref as F
    g, s = battle_setup(w, left=(0, 0, 0))
    s.alt = s.cam_alt = round(1.94 * GR.A16)
    u = [c / (1 << 28) for c in s.u]
    h = [c / (1 << 28) for c in s.h]
    side = [h[1] * u[2] - h[2] * u[1], h[2] * u[0] - h[0] * u[2], h[0] * u[1] - h[1] * u[0]]
    sn, cs = math.sin(math.radians(12)), math.cos(math.radians(12))
    a = s.alt / GR.A16
    for m, length, off in ((0, 0.30, 0.0), (1, 0.40, 0.25)):
        p = [a * uc + length * (cs * hc - sn * uc) + off * sc for uc, hc, sc in zip(u, h, side)]
        n = math.sqrt(sum(c * c for c in p))
        d = tuple(round(c / n * (1 << 14)) for c in p)
        GR.place_ship(g, m, d)
    return g, s


def scenario_hull(rad, w):
    """The battle in space, the laser held: one mothership's hull in the way (clunks and sparks, no
    harm, the beams stopped there), another beside the beam (missed)."""
    g, s = hull_setup(w)
    g.invuln = 1000
    return g, s, lambda f: GR.KEY_FIRE if f < 60 else 0


scenario_hull.frames = 80


def scenario_ram(rad, w):
    """The battle in space, the ship 0.12 rad short of a mothership's centre, at its height, heading
    for it at full thrust: flown into its hull, it crashes (issue #3)."""
    import math
    from phgame import flight_ref as F
    g, s = battle_setup(w, left=(0, 0, 0))
    g.present = [1, 0, 0, 0]
    d = [c / (1 << 14) for c in g.ms_d[0]]
    n = math.sqrt(sum(c * c for c in d))
    d = [c / n for c in d]
    x = [1.0, 0.0, 0.0] if abs(d[0]) < 0.9 else [0.0, 1.0, 0.0]
    k = sum(a * b for a, b in zip(x, d))
    h = [a - k * b for a, b in zip(x, d)]
    m = math.sqrt(sum(c * c for c in h))
    h = [c / m for c in h]
    a = 0.12
    u = [math.cos(a) * dc - math.sin(a) * hc for dc, hc in zip(d, h)]
    hd = [math.sin(a) * dc + math.cos(a) * hc for dc, hc in zip(d, h)]
    s.u = tuple(round(c * (1 << 28)) for c in u)
    s.h = tuple(round(c * (1 << 28)) for c in hd)
    s.alt = s.cam_alt = math.isqrt(sum(c * c for c in g.ms_centre[0])) * 16
    g.invuln = 0
    return g, s, lambda f: F.KEY_THRUST if f < 60 else 0


scenario_ram.frames = 90


def sweep_setup(w, up: float = 0.0):
    """battle_setup with only mothership 0 present, its sweep 40 frames off, and the ship hovering
    0.3 R beside its centre, ``up`` R above its height, vulnerable."""
    import math
    g, s = battle_setup(w, left=(0, 0, 0))
    g.present, g.invuln = [1, 0, 0, 0], 0
    g.sweep[0][0] = 40
    c = [x / GR.S for x in g.ms_centre[0]]
    n = math.sqrt(sum(x * x for x in c))
    u = [x / n for x in c]
    side = [u[1], -u[0], 0.0]
    m = math.sqrt(sum(x * x for x in side))
    side = [x / m for x in side]
    p = [a + 0.3 * b + up * d for a, b, d in zip(c, side, u)]
    n = math.sqrt(sum(x * x for x in p))
    h = [u[1] * side[2] - u[2] * side[1], u[2] * side[0] - u[0] * side[2], u[0] * side[1] - u[1] * side[0]]
    k = sum(a * b / n for a, b in zip(h, p))
    h = [a - k * b / n for a, b in zip(h, p)]
    m = math.sqrt(sum(x * x for x in h))
    s.u = tuple(round(x / n * (1 << 28)) for x in p)
    s.h = tuple(round(x / m * (1 << 28)) for x in h)
    s.alt = s.cam_alt = round(n * GR.A16)
    s.cam_clear = s.alt - GR.A16
    return g, s


def scenario_sweep(rad, w):
    """The battle in space, the ship hovering beside a mothership at its height as it sweeps
    (issue #5): the warning, the turn, the ship caught by a beam; the next sweep 8-10 s on."""
    g, s = sweep_setup(w)
    return g, s, lambda f: 0


scenario_sweep.frames = 200


def scenario_battle(rad, w):
    """The battle in space: the ship hovering, the laser held, two motherships' apexes on its
    beam: hit after hit (each a burst), the nearer destroyed (2000), then the farther; their
    escorts about meanwhile; won: the tally (none to count), then level 3 on a new planetoid (its
    humans back, the next colour), the ship hyperspaced home behind the tally."""
    from phgame import flight_ref as F
    g, s = battle_setup(w)
    g.invuln = GR.INVULN_FRAMES * 20                   # (the escorts' bullets: not yet)
    return g, s, lambda f: GR.KEY_FIRE if f < 400 else 0


scenario_battle.frames = 700


def wrecks_setup(w):
    """battle_setup with all four motherships on the ship's beam (0.20, 0.30, 0.38 and 0.46 R along it),
    one hit each from destruction, two escorts about: four wrecks at once as the laser is held."""
    import math
    from phgame import flight_ref as F
    g, s = battle_setup(w, left=(0, 0, 0))
    u = [c / (1 << 28) for c in s.u]
    h = [c / (1 << 28) for c in s.h]
    sn, cs = math.sin(math.radians(12)), math.cos(math.radians(12))
    a = s.alt / GR.A16
    p = [a * uc + 0.2 * (cs * hc - sn * uc) for uc, hc in zip(u, h)]
    n = math.sqrt(sum(c * c for c in p))
    GR.place_ship(g, 2, tuple(round(c / n * (1 << 14)) for c in p))
    p = [a * uc + 0.38 * (cs * hc - sn * uc) for uc, hc in zip(u, h)]
    n = math.sqrt(sum(c * c for c in p))
    GR.place_ship(g, 3, tuple(round(c / n * (1 << 14)) for c in p))
    g.present, g.hp = [1] * 4, [1] * 4
    for k in (0, 3):
        r = g.raiders[k]
        r.state, r.d, r.alt, r.ground = GR.ESCORT, ahead_dir(s, 0.15, 0.1 * (k - 1)), s.alt, GR.GONE_GROUND * 16
        r.wander, r.target = (0, 300, 1800), 0
    g.shots[0][:] = [16 * c for c in GR.ship_point(s)] + [0, 0, 0, 30]
    return g, s


def scenario_wrecks(rad, w):
    """Four motherships destroyed within a few frames (wrecks_setup): four wrecks breaking up at
    once, the escorts blown up, their bullet gone; the wreck watched, then the tally (a clean slate)
    and level 3 on a new planetoid."""
    g, s = wrecks_setup(w)
    g.invuln = 1000
    return g, s, lambda f: GR.KEY_FIRE if f < 16 else 0


scenario_wrecks.frames = 160


def clean_setup(rad, w):
    """Level 2 departing, a frame from its tally, with a little of everything live: a human
    falling from high, one aboard, one in the tractor beam, one carried by a raider (a level 2
    raider left over), a bullet, a mine, a baiter, particles, a popup, a laser beam in flight, the
    laser cooling, every raider and foe seen."""
    from phgame import flight_ref as F
    g = GR.new_game(w)
    GR.start_level(g, w, 2)
    s = F.Ship.start(alt=1.25)
    g.phase, g.phase_t, g.left, g.present = GR.DEPART, GR.WARP_FRAMES - 3, [0, 0, 0, 0], [0, 0, 0, 0]
    g.humans[0], g.hdrop[0], g.hv[0] = GR.FALLING, g.hr[0] + round(0.5 * GR.A16), 40
    g.hr[0] = g.hdrop[0]
    g.humans[1], g.cargo = GR.CARGO, 1
    g.humans[2], g.hk[2] = GR.TRACTOR, (10, 20, -600)
    g.humans[3] = GR.CARRIED
    r = g.raiders[2]
    r.state, r.d, r.alt, r.carrying = GR.ABDUCT, ahead_dir(s, 0.4), round(1.5 * GR.A16), 3
    r.ground = w.radius(r.d) * 16
    g.shots[1][:] = [16 * c for c in GR.ship_point(s)] + [5, 5, 5, 30]
    g.mines[2][:] = [*(c + 2000 for c in GR.ship_point(s)), 50]
    GR.launch_foe(g, GR.BAITER, ahead_dir(s, 0.3), s.alt)
    GR.explode(g, [16 * c for c in GR.ship_point(s)], *GR.WARP_BURST)
    GR.popup(g, 5, GR.P500)
    g.beams[0][:] = [*GR.ship_point(s), *F.hi(s.h), GR.LASER_LEN, 0, 0, 1]
    g.cool, g.seen = 2, [1] * GR.NSEEN
    return g, s


def scenario_clean(rad, w):
    """A level's end with a little of everything live (clean_setup): its tally on a clean slate,
    and level 3 beginning clean; the ship hovering."""
    g, s = clean_setup(rad, w)
    return g, s, lambda f: 0


scenario_clean.frames = 120


def respawn_setup(rad, w):
    """Level 4 attacking, the ship a frame from its return after a death, with a little of
    everything about it: a human falling, one in the tractor beam, one carried by a raider, a
    raider seeking near the ship, a bullet, a mine, a baiter, a bomber and a swarmer beside it."""
    from phgame import flight_ref as F
    g = GR.new_game(w)
    GR.start_level(g, w, 4)
    s = F.Ship.start(alt=1.25)
    s.speed, s.bank, s.climb = 20000, 3000, 400
    g.phase, g.present, g.left = GR.ATTACK, [1, 1, 0, 0], [3, 3, 0, 0]
    g.dead, g.invuln = 1, 0
    g.humans[0], g.hdrop[0], g.hv[0] = GR.FALLING, g.hr[0] + round(0.3 * GR.A16), 20
    g.hr[0] = g.hdrop[0]
    g.humans[2], g.hk[2] = GR.TRACTOR, (10, 20, -600)
    g.humans[3] = GR.CARRIED
    r = g.raiders[2]
    r.state, r.d, r.alt, r.carrying = GR.ABDUCT, ahead_dir(s, 0.4), round(1.5 * GR.A16), 3
    r.ground = w.radius(r.d) * 16
    r = g.raiders[4]
    r.state, r.d, r.alt, r.target = GR.SEEK, ahead_dir(s, 0.1), s.alt, 7
    r.ground = w.radius(r.d) * 16
    g.shots[1][:] = [16 * c for c in GR.ship_point(s)] + [5, 5, 5, 30]
    g.mines[2][:] = [*(c + 200 for c in GR.ship_point(s)), 50]
    GR.launch_foe(g, GR.BAITER, ahead_dir(s, 0.3), s.alt)
    GR.launch_foe(g, GR.BOMBER, ahead_dir(s, 0.2))
    GR.launch_foe(g, GR.SWARMER, ahead_dir(s, 0.15), s.alt)
    return g, s


def scenario_respawn(rad, w):
    """A death's end in a busy level (respawn_setup), then the ship hovering: the reset (issue #1)."""
    g, s = respawn_setup(rad, w)
    return g, s, lambda f: 0


scenario_respawn.frames = 100


def test_motherships_drift():
    """Attacking, the motherships present drift (issue #11): northwards along great circles from
    their stations at 0.015 rad/s (a step every GROUND_EVERY frames, one a frame), each rebuilt
    where it is (its dock, centre and octahedron with it); back at their stations next level."""
    from phgame import flight_ref as F
    from phgame import motherships_ref as MS
    rad, w, g, s = foe_setup(9)
    frames = 600
    for _ in range(frames):
        GR.game_frame(g, w, s, w.radius(F.hi(s.u)), 0)
    assert g.phase == GR.ATTACK
    for m in range(GR.NSHIPS):
        moved = angle(g.ms_d[m], w.ms_dirs[m])
        assert abs(moved - 0.015 * frames * GR.FRAME_DT) < 0.03, (m, moved)   # (rounding: 2% short)
        assert g.ms_d[m][2] > w.ms_dirs[m][2]                       # (north)
        ms = MS.build_int(g.ms_d[m])
        assert g.ms_geom[m] == MS.geom_words(ms) and g.ms_dock[m] == tuple(ms.verts[1])
    GR.start_level(g, w, 10)
    assert g.ms_d == [tuple(d) for d in w.ms_dirs] and g.ms_h == [tuple(h) for h in w.ms_heads]


def test_the_motherships_sweep():
    """In space each mothership sweeps its beams (issue #5): 8 s into the battle, then every 8-10
    s; a warning (white on odd frames, the mutant sound), then a quarter turn of its octahedron
    over SWEEP_TURN frames (its edges' lengths kept), its four beams drawn while it turns; the
    ship beside it at its height destroyed; 0.08 R above, not."""
    import math
    from phgame import debris_ref as DR
    from phgame import flight_ref as F
    from phgame import motherships_ref as MS
    from phgame.render_ref import Geometry
    rad, w = world()
    geom = Geometry.load(GAME_DIRPATH / "data" / "planetoid-1.geometry.json")
    for up, dies in ((0.0, True), (0.08, False)):
        g, s = sweep_setup(w, up)
        start = list(g.ms_geom[0])
        whites, sounds, drawn, dead = [], 0, [], None
        for f in range(60):
            GR.game_frame(g, w, s, GR.GONE_GROUND, 0)
            whites.append(g.white[0])
            sounds += bool(g.sounds & 1 << GR.SND_MUTANT)
            drawn.append(len(DR.sweep_lines(geom, F.camera_pose(s), g)[1]))
            if g.dead and dead is None:
                dead = f
        span = 39 - GR.SWEEP_SPAN                            # (frame f leaves 39 - f: the warning's first)
        turn = span + GR.SWEEP_WARN
        assert sum(whites[span:turn]) == GR.SWEEP_WARN // 2 and sounds >= 3
        assert not any(drawn[:turn]) and all(drawn[turn:39]) and not any(drawn[39:])
        assert g.sweep[0][0] >= GR.SWEEP_EVERY[0] - 20
        assert (dead is not None) == dies, (up, dead)
        if dies:
            assert turn <= dead < 39
        verts = [g.ms_geom[0][3 * v:3 * v + 3] for v in range(6)]
        c = g.ms_geom[0][50:53]
        assert all(abs(math.dist(v, c) - MS.MS_HALF) < 3 for v in verts[2:])   # (turned, not stretched)
        assert verts[:2] == [start[0:3], start[3:6]]                         # (its apexes kept)
    # the battle's start: the first sweeps 8 s in, 3 s apart
    rad, w, g, s = __import__("test_planet_lost").lost_at_attack(level=5)
    for i in range(GR.NHUMANS):
        g.humans[i] = GR.LOST
    for _ in range(1 + GR.BEAM_FRAMES + GR.SHATTER_FRAMES + 1):
        GR.game_frame(g, w, s, GR.GONE_GROUND, 0)
    ships = GR.present_ships(g)
    assert g.phase == GR.SPACE and len(ships) >= 2
    assert [g.sweep[m][0] for m in ships] == [GR.SWEEP_FIRST + i * GR.SWEEP_STAGGER - 1 for i in range(len(ships))]


def test_escorts_are_catchable_and_erratic():
    """In space the escorts (issue #4) step at most ESC_TOP a frame (0.18 rad/s: the ship, flat
    out at 0.35, gains on them; but a ship too near pushes one off to ESC_KEEP; and towards
    snaps to a target within about 0.02 rad), and now and then take a new rate, either way, and
    range."""
    from phgame import flight_ref as F
    from phgame.radial_ref import radius
    rad, w = world()
    g, s = battle_setup(w, left=(4, 4, 0))
    g.invuln = 100000
    steps, omegas = [], {}
    for f in range(900):
        if GR.ship_flies(g):
            for _ in range(2):
                F.tick(s, F.KEY_THRUST | (F.KEY_LEFT if f % 200 < 40 else 0), lambda d: radius(rad, d))
        before = [(r.state, r.d) for r in g.raiders]
        GR.game_frame(g, w, s, GR.GONE_GROUND, F.KEY_THRUST)
        for k, (r, (st, d)) in enumerate(zip(g.raiders, before)):
            if st == GR.ESCORT and r.state == GR.ESCORT:
                if angle(r.d, F.hi(s.u)) > 0.11:         # (not pushed off by the ship: ESC_KEEP)
                    steps.append(angle(d, r.d))
                omegas.setdefault(k, set()).add(r.wander[1])
    top = GR.ESC_TOP / (1 << 14)
    assert steps and max(steps) < top * 1.05 + 0.006, (max(steps), top)
    assert s.speed == F.MAX_SPEED and top < F.MAX_SPEED / 65536 * GR.FRAME_DT
    assert any(len(o) >= 3 and min(o) < 0 < max(o) for o in omegas.values()), omegas



def test_escorts_circle_the_ships_place_not_its_heading():
    """An escort's bearing is from the ship's place (issue #4): the same ship turned about its up
    (its heading another way) moves the escort just the same, so turning to it faces it."""
    import copy
    rad, w = world()
    g, s = battle_setup(w, left=(4, 4, 0))
    for _ in range(400):
        GR.game_frame(g, w, s, GR.GONE_GROUND, 0)
        if any(r.state == GR.ESCORT for r in g.raiders):
            break
    k = next(k for k, r in enumerate(g.raiders) if r.state == GR.ESCORT)
    h, side, u = GR.ship_axes(s)
    turned = copy.deepcopy(s)
    turned.h = tuple(c << 14 for c in side)                 # a quarter turn about u
    outs = []
    for ship in (s, turned):
        gg = copy.deepcopy(g)
        GR.escort_moves(gg, gg.raiders[k], ship)
        outs.append(gg.raiders[k].d)
    assert outs[0] == outs[1], outs
    assert outs[0] != g.raiders[k].d



def test_none_about_brings_the_next_raider_on():
    """With no raiders about while some are still to launch (issue #16), the soonest due comes
    within EMPTY_LAUNCH (3 s); level 1's launches are otherwise about 19 s apart."""
    from phgame import flight_ref as F
    from phgame.radial_ref import radius
    rad, w = world()
    g = GR.new_game(w)
    GR.start_level(g, w, 1)
    s = F.Ship.start(alt=1.25)
    g.invuln = 10 ** 6
    plan = GR.level_plan(1, len(w.ms_dirs))
    assert plan.interval > 4 * GR.EMPTY_LAUNCH
    gaps, last, t = [], None, 0
    while len(gaps) < 3 and t < 3000:
        t += 1
        ground = radius(rad, F.hi(s.u))
        n = GR.alive(g)
        GR.game_frame(g, w, s, ground, 0)
        if GR.alive(g) > n:
            if last is not None:
                gaps.append(t - last)
            for r in g.raiders:                         # each shot down at once
                r.state, r.target, r.carrying = GR.FREE, -1, -1
            last = t
    assert len(gaps) == 3 and all(gap <= GR.EMPTY_LAUNCH + 1 for gap in gaps), gaps


def test_a_death_resets():
    """The ship's return after a death (Planetoid's cont_level, issue #1): it is stopped (its
    speed, bank and climb); the bullets, mines and baiters are gone; each raider's captive is set
    down where the raider was, and every raider and foe is scattered at least 0.8 rad from the
    ship (a swarmer to its far side), seeking afresh; the humans falling or in the tractor beam are
    set down on the ground where they are; those on the ground stay put."""
    from phgame import flight_ref as F
    from phgame.radial_ref import radius
    rad, w = world()
    g, s = respawn_setup(rad, w)
    carrier_d, starts = g.raiders[2].d, list(g.hd)
    GR.game_frame(g, w, s, radius(rad, F.hi(s.u)), 0)
    assert g.dead == 0 and g.invuln == GR.INVULN_FRAMES
    assert s.speed == s.bank == s.climb == s.aim == 0
    assert not any(b[6] for b in g.shots) and not any(m[3] for m in g.mines)
    assert [f[0] for f in g.foes if f[0]] == [GR.BOMBER, GR.SWARMER]
    u = F.hi(s.u)
    for r in (g.raiders[2], g.raiders[4]):
        assert r.state == GR.SEEK and r.carrying == -1 and angle(r.d, u) > 0.8 - 0.05
    for f in g.foes:
        if f[0]:
            assert angle(f[1:4], u) > (math.pi / 2 if f[0] == GR.SWARMER else 0.8) - 0.05
    assert g.humans[:4] == [GR.MOVED, GR.GROUND, GR.MOVED, GR.MOVED]
    assert g.hd[3] == carrier_d and g.hd[0] == starts[0]
    assert all(g.hr[i] == w.radius(g.hd[i]) * 16 and g.hv[i] == 0 for i in (0, 2, 3))
    assert g.hd[4:] == starts[4:]


def test_a_clean_slate_between_levels():
    """Between levels a clean slate (the prototype's levelReset): at the tally's start each human
    falling, aboard, in the tractor beam or carried is set down on the ground where it is (aboard:
    beneath the ship; carried: beneath its raider), counted as safe; no cargo; nothing in flight
    (raiders, foes, bullets, mines, beams, particles, popups, debris, wrecks), the laser cool, no
    raider or foe seen, no mothership hit, flashing or white; a death in progress cut short (the
    ship returns as the level begins). So for a level's end and for a victory in space; and the
    next level starts so."""
    from phgame import flight_ref as F
    from phgame.radial_ref import radius
    rad, w = world()

    def clean(g):
        assert g.cargo == -1 and all(r.state == GR.FREE for r in g.raiders)
        assert not any(f[0] for f in g.foes) and not any(b[6] for b in g.shots) and not any(m[3] for m in g.mines)
        assert not any(b[9] for b in g.beams) and not any(p[6] for p in g.particles)
        assert not any(p[4] for p in g.popups) and not g.debris and g.wreck == [0, 0, 0, 0]
        assert all(sg == [0] * GR.WRECK_WORDS for sg in g.wsegs) and g.seen == [0] * GR.NSEEN
        assert g.hp == g.flash == g.white == [0, 0, 0, 0] and g.cool == 0
        assert not any(st in (GR.FALLING, GR.CARRIED, GR.TRACTOR, GR.CARGO) for st in g.humans)

    def play(g, s, frames, keys=lambda f: 0, until=None):
        ground = radius(rad, F.hi(s.u))
        for f in range(frames):
            if GR.ship_flies(g):
                for _ in range(2):
                    ground = F.tick(s, keys(f), lambda d: radius(rad, d))
            before = g.phase
            GR.game_frame(g, w, s, ground, keys(f))
            if until and until(before, g):
                return
    # a level's end
    g, s = clean_setup(rad, w)
    carrier_d = g.raiders[2].d
    play(g, s, 2)
    g.dead, lives = 30, g.lives                         # (dying as the level ends)
    play(g, s, 10, until=lambda before, g: g.phase == GR.TALLY)
    assert g.phase == GR.TALLY and g.phase_t == 0
    clean(g)
    assert [g.humans[i] for i in range(4)] == [GR.MOVED] * 4
    assert g.hd[1] == F.hi(s.u) and angle(g.hd[3], carrier_d) < 0.02    # (beneath it, as it flew on)
    assert all(g.hr[i] == w.radius(g.hd[i]) * 16 and g.hv[i] == g.hdrop[i] == 0 for i in range(4))
    assert g.hk[2] == (0, 0, 0) and g.men == GR.NHUMANS and g.dead == 1
    play(g, s, 80, until=lambda before, g: g.phase == GR.ARRIVE)
    assert g.level == 3 and g.phase == GR.ARRIVE
    clean(g)
    play(g, s, 1)
    assert g.dead == 0 and g.lives == lives and g.invuln == GR.INVULN_FRAMES and s.alt >= GR.RESPAWN_ALT
    assert g.humans[:4] == [GR.MOVED] * 4
    # a victory in space: escorts, a bullet, wrecks breaking up, the ship dying
    g, s = wrecks_setup(w)
    g.invuln = 1000
    play(g, s, 16, keys=lambda f: GR.KEY_FIRE)
    assert g.phase == GR.WON and all(g.wreck) and g.debris
    g.dead = 20
    play(g, s, 60, until=lambda before, g: g.phase == GR.TALLY)
    assert g.phase == GR.TALLY and g.dead == 0 and s.alt == round(F.START_ALT * GR.A16) and not s.space
    clean(g)
    play(g, s, 80, until=lambda before, g: g.phase == GR.ARRIVE)
    assert g.level == 3 and g.phase == GR.ARRIVE and g.humans == [GR.GROUND] * GR.NHUMANS
    clean(g)


def shot_events(g: GR.Game, w, before: list, score: int, dead: int) -> set:
    """What the frame did to the bullets (before: their slots before it): ("shot", level, by
    a raider seen), ("foe shot", by a foe seen), ("hit",), ("expired",), ("terrain",),
    ("far",), ("cleared",: everything in flight gone)."""
    out = set()
    for b0, b1 in zip(before, g.shots):
        if b0[6] == 0 and b1[6] > 0:
            p16 = [a - v for a, v in zip(b1[0:3], b1[3:6])]
            by = [k for k, r in enumerate(g.raiders) if [c * 16 for c in GR.position(r)] == p16]
            foes = [GR.MAX_RAIDERS + j for j, f in enumerate(g.foes) if f[0] and angle(f[1:4], p16) < 0.02]
            if by:
                out.add(("shot", g.level, all(g.seen[k] for k in by)))
            elif foes:                                 # (its shooter not since destroyed)
                out.add(("foe shot", any(g.seen[k] for k in foes)))
            assert b1[6] == GR.SHOT_LIFE - 1 and g.sounds & 1 << GR.SND_FIRE
        elif b0[6] > 0 and b1[6] == 0:
            p = [c >> 4 for c in b1[0:3]]
            if b1 == [0] * GR.SHOT_WORDS:
                out.add(("cleared",))
            elif g.dead == GR.DEAD_FRAMES and not dead and g.score >= score + GR.SCORE_SHOT:
                out.add(("hit",))
            elif any(abs(c) >= GR.SHOT_FAR for c in p):
                out.add(("far",))
            elif GR.inside_terrain(w, p):
                out.add(("terrain",))
            else:
                assert b0[6] == 1, (b0, b1)
                out.add(("expired",))
    return out


@pytest.mark.parametrize("scenario", [scenario_play, scenario_collide, scenario_rescue, scenario_shoot,
                                      scenario_levels, scenario_restore, scenario_fire, scenario_flak,
                                      scenario_bombers, scenario_pods, scenario_baiters, scenario_planet_lost,
                                      scenario_battle, scenario_wrecks, scenario_clean, scenario_hull,
                                      scenario_smart, scenario_crash, scenario_one_left, scenario_skip_level, scenario_ram, scenario_respawn, scenario_sweep])
def test_scenarios(scenario):
    """The scenarios do what they are for, in the reference."""
    from phgame import flight_ref as F
    from phgame.radial_ref import radius
    rad, w = world(getattr(scenario, "quick", False))
    g, s, keys = scenario(rad, w)
    ground = radius(rad, F.hi(s.u))
    seen = set()
    for f in range(getattr(scenario, "frames", 1500)):
        if GR.ship_flies(g):
            for _ in range(2):
                ground = F.tick(s, keys(f), lambda d: radius(rad, d))
        if hasattr(scenario, "seen"):
            g.seen = scenario.seen(f + 1)
        before, score, dead = [list(b) for b in g.shots], g.score, g.dead
        hp = list(g.hp)
        mines = [list(m) for m in g.mines]
        GR.game_frame(g, w, s, ground, keys(f))
        seen |= shot_events(g, w, before, score, dead)
        assert sum(b[6] > 0 for b in g.shots) <= GR.MAX_SHOTS
        if g.cool == GR.LASER_COOL:                    # just fired
            seen.add(("fired", F.ship_pitch(s)))
        seen |= {("dead", g.dead > 0), ("lives", g.lives), *(("human", h) for h in g.humans)}
        seen |= {("beam", any(b[9] for b in g.beams))}
        seen |= {("particles", any(p[6] for p in g.particles)), ("level", g.level, g.phase)}
        seen |= {("reward", bool(g.sounds & 1 << GR.SND_REWARD))}
        seen |= {("foe", f[0]) for f in g.foes} | {("mine", any(m[3] for m in g.mines))}
        seen |= {("swarmer sound", bool(g.sounds & 1 << GR.SND_SWARMER))}
        seen |= {("sweep", f[13] != 0) for f in g.foes if f[0] == GR.BAITER}
        if any(m0[3] > 1 and m1[3] == 0 for m0, m1 in zip(mines, g.mines)):
            seen.add(("mine hit",))
        seen |= {("ms hit", m, g.hp[m]) for m in range(GR.NSHIPS) if g.hp[m] < hp[m]}
        seen |= {("escort", r.state == GR.ESCORT) for r in g.raiders if r.state != GR.FREE}
        seen |= {("white", any(g.white)), ("wrecks", sum(1 for k in g.wreck if k))}
        seen |= {("clunk", bool(g.sounds & 1 << GR.SND_CLUNK))}
        seen |= {("humans left", sum(h != GR.LOST for h in g.humans), f)} if f in (39, 42) else set()
        seen |= {("raiders about", f, sum(r.state != GR.FREE for r in g.raiders) > 0)} if f == 119 else set()
        seen |= {("space", s.space, s.alt >= F.SPACE_TOP)} | {("vantage", s.vantage > (1 << 14) * 9 // 10)}
        assert all(m[3] <= max(GR.MINE_LIFE, GR.plan_of(w, g.level).mine_life) for m in g.mines) and sum(f[0] == GR.BAITER for f in g.foes) <= 3
    fired = {e for e in seen if e[0] == "shot"}
    assert all(by_seen for _, by_seen in {e for e in seen if e[0] == "foe shot"})
    assert all(by_seen for _, _, by_seen in fired), fired     # only from raiders seen
    assert all(level >= 2 for _, level, _ in fired), fired    # and never at level 1
    if scenario is scenario_levels:
        assert {("level", n, p) for n in (1, 2) for p in range(4)} <= seen and ("level", 3, GR.ATTACK) in seen
        assert g.lives > 0 and fired
    elif scenario is scenario_fire:
        assert ("hit",) in seen and g.lives < GR.LIVES and g.score >= GR.SCORE_SHOT, seen
    elif scenario is scenario_flak:
        assert {("expired",), ("terrain",), ("far",)} <= seen and len(fired) == 1, seen
    elif scenario is scenario_bombers:
        assert {("foe", GR.BOMBER), ("mine", True), ("mine hit",)} <= seen and g.lives < GR.LIVES - 1, seen
    elif scenario is scenario_smart:
        assert g.bombs == 0 and g.score > 0, (g.bombs, g.score)
    elif scenario is scenario_crash:
        assert g.lives < GR.LIVES - 1, g.lives
    elif scenario is scenario_pods:
        assert {("foe", GR.SWARMER), ("foe shot", True), ("swarmer sound", True)} <= seen, seen
        assert g.score >= 1000 and g.lives < GR.LIVES
    elif scenario is scenario_baiters:
        assert {("foe", GR.BAITER), ("sweep", True), ("foe shot", True)} <= seen and g.score >= 150, (g.score, seen)
    elif scenario is scenario_one_left:
        before = next(n for e, n, f in (x for x in seen if x[0] == "humans left") if f == 39)
        assert before > 1 and ("humans left", 1, 42) in seen, seen
    elif scenario is scenario_skip_level:
        assert ("raiders about", 119, True) in seen, seen
        assert {("level", 2, GR.DEPART), ("level", 2, GR.TALLY), ("level", 3, GR.ATTACK)} <= seen, seen
        assert g.level == 3
    elif scenario is scenario_planet_lost:
        assert {("level", 2, p) for p in (GR.ATTACK, GR.BEAMS, GR.SHATTER, GR.SPACE)} <= seen, seen
        assert {("vantage", True), ("space", 1, True), ("escort", True)} <= seen, seen
        assert g.gone and g.phase == GR.SPACE and g.shift == 0
        assert any(e[0] == "shot" for e in seen), seen        # (the escorts fire)
    elif scenario is scenario_battle:
        assert {("ms hit", 0, 0), ("ms hit", 1, 0), ("level", 2, GR.TALLY), ("level", 3, GR.ATTACK)} <= seen, seen
        assert g.level == 3 and g.shift == 1 and not g.gone and sum(h != GR.LOST for h in g.humans) >= 20
        home = F.Ship.start(alt=F.START_ALT)                 # (hyperspaced home, then hovering)
        assert g.score >= 2 * GR.SCORE_MOTHERSHIP and s.alt == home.alt      # (u, h: renormalised since)
        assert all(abs(a - b) < 64 for a, b in zip(s.u + s.h, home.u + home.h))
        assert not s.space and ("white", True) in seen
        assert dict(GR.palette(g))[GR.TERRAIN] == GR.GREEN_C
    elif scenario is scenario_wrecks:
        assert {("level", 2, GR.WON), ("level", 2, GR.TALLY), ("level", 3, GR.ATTACK), ("wrecks", 4),
                ("cleared",)} <= seen, seen
        assert g.shift == 1 and not g.gone
    elif scenario is scenario_sweep:
        assert ("dead", True) in seen and ("white", True) in seen and g.lives == GR.LIVES - 1, seen
    elif scenario is scenario_respawn:
        assert ("dead", False) in seen and ("human", GR.MOVED) in seen
    elif scenario is scenario_ram:
        assert ("dead", True) in seen and g.lives == GR.LIVES - 1 and g.hp[0] == GR.SPACE_HP, seen
    elif scenario is scenario_hull:
        assert ("clunk", True) in seen and g.hp[:2] == [GR.SPACE_HP] * 2 and g.present[:2] == [1, 1], seen
    elif scenario is scenario_clean:
        assert {("level", 2, GR.TALLY), ("level", 3, GR.ATTACK)} <= seen and g.level == 3
        assert g.humans[:4] == [GR.MOVED] * 4
    elif scenario is scenario_restore:
        assert {("level", 4, GR.TALLY), ("level", 5, GR.ATTACK), ("reward", True)} <= seen
        assert g.level == 5 and g.lives == 4 and any(r.state != GR.FREE for r in g.raiders)
    elif scenario is scenario_play:
        assert ("lives", 0) in seen and ("dead", True) in seen and ("beam", True) in seen
        assert {("fired", -1), ("fired", 0), ("fired", 1)} <= seen, seen  # diving, level, climbing
    elif scenario is scenario_collide:
        assert {("human", GR.MOVED), ("human", GR.FALLING), ("particles", True)} <= seen
        assert g.score >= GR.SCORE_RAIDER
    elif scenario is scenario_shoot:
        assert g.score >= GR.SCORE_RAIDER and ("beam", True) in seen, (g.score, seen)
    else:
        assert {("human", GR.TRACTOR), ("human", GR.CARGO), ("human", GR.MOVED)} <= seen
        assert g.saved >= 1 and g.score >= GR.SCORE_CAUGHT + GR.SCORE_DELIVERED


@pytest.mark.emulator
@pytest.mark.skipif(not os.environ.get("BEEBIUM_AES_SERVER"), reason="BEEBIUM_AES_SERVER not set")
@pytest.mark.parametrize("scenario", [None, scenario_play, scenario_collide, scenario_rescue, scenario_shoot,
                                      scenario_levels, scenario_restore, scenario_fire, scenario_flak,
                                      scenario_late, scenario_four_lost, scenario_bombers, scenario_pods, scenario_baiters, scenario_planet_lost,
                                      scenario_battle, scenario_wrecks, scenario_clean, scenario_hull,
                                      scenario_smart, scenario_crash, scenario_one_left, scenario_skip_level, scenario_ram, scenario_respawn, scenario_sweep])
def test_arm_matches_the_reference(tmp_path, capsys, scenario):
    """The ARM's game frame and the reference's, frame by frame: their blocks, and the ship's
    fields a return sets. (No scenario: the game without a ship.)"""
    from phgame import flight_ref as F
    from phgame.armbuild import build
    from phgame.armtime import ArmBench
    from phgame.emu import Machine
    from phgame.radial_ref import radius
    rad, w = world(getattr(scenario, "quick", False))
    arm = GAME_DIRPATH / "arm"
    GR.write_asm_tables(tmp_path, w)
    b = build([arm / "bench" / "game.s", arm / "game.s", arm / "radial.s", arm / "render.s", arm / "qsmul.s",
               arm / "udiv.s"], tmp_path, "game", 0x20000, include_dirpaths=[tmp_path])
    blob = blob_words(rad)
    blob_address, block_address, flight_address, squares, stack = 0x100000, 0x30000, 0x38000, 0x200000, 0x2FF00
    if scenario is None:
        g, s, keys = GR.new_game(w), None, None
    else:
        g, s, keys = scenario(rad, w)
    ground = radius(rad, F.hi(s.u)) if s else 0
    worst = 0
    frames = 3000 if scenario is None else getattr(scenario, "frames", 1500)
    with Machine() as m:
        m.boot()
        bench = ArmBench(m)
        bench.load(b)
        bench.run(b, "init_entry", "init_done", timeout=120, r11=squares, r13=stack)
        bench.poke(blob_address, struct.pack(f"<{len(blob)}i", *blob))
        words = GR.block_words(g)
        bench.poke(block_address, struct.pack(f"<{len(words)}i", *words))
        for f in range(1, frames + 1):
            if s is not None:
                if GR.ship_flies(g):
                    for _ in range(2):
                        ground = F.tick(s, keys(f - 1), lambda d: radius(rad, d))
                fw = F.block_words(s, keys=keys(f - 1), ground=ground)
                bench.poke(flight_address, struct.pack(f"<{len(fw)}i", *fw))
            if hasattr(scenario, "seen"):              # (as the frame's drawing would have them)
                g.seen = scenario.seen(f)
                bench.poke(block_address + GR.BLOCK["SEEN"], struct.pack(f"<{GR.NSEEN}i", *g.seen))
            t = bench.run(b, "game_entry", "game_done", timeout=30, r1=blob_address, r2=flight_address if s else 0,
                          r11=squares, r12=block_address, r13=stack)
            if os.environ.get("PH_TIMES") and t.ticks * 50e-6 > float(os.environ["PH_TIMES"]):
                print("frame", f, g.phase, g.phase_t, round(t.ticks * 50e-6, 2))
            GR.game_frame(g, w, s, ground, keys(f - 1) if s else 0)
            worst = max(worst, t.ticks)
            if f <= 1000 or f % 50 == 0:
                want = GR.block_words(g)
                got = list(struct.unpack(f"<{len(want)}i", bench.peek(block_address, 4 * len(want))))
                assert got == want, (f, [(k, a, b) for k, (a, b) in enumerate(zip(got, want)) if a != b][:6])
            if s is not None:
                fl = struct.unpack(f"<{F.BLOCK_BYTES // 4}i", bench.peek(flight_address, F.BLOCK_BYTES))
                got_ship = F.ship_from_words(list(fl))
                assert got_ship == s, (f, got_ship, s)
        bench.close()
    with capsys.disabled():
        print(f"\nthe game's frame on the ARM ({scenario.__name__ if scenario else 'no ship'}): at most "
              f"{worst * 50e-6:.2f} ms; lost {g.lost}, lives {g.lives}, score {g.score}")
