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
    """The prototype's levelPlan: motherships 1, then 2 to level 4, then 3; raiders 8 + 2 a level
    to 24, shared out; launched over about 150 s; the raiders' speeds from half the
    prototype's, 0.1 more a level, to 1.2 of it at level 8; from level NPLANS on, the last."""
    rad, w = world()
    ships = [GR.plan_of(w, n).ships for n in range(1, 12)]
    assert ships == [1, 2, 2, 2, 3, 3, 3, 3, 3, 3, 3]
    raiders = [sum(GR.plan_of(w, n).left) for n in range(1, 12)]
    assert raiders == [8, 10, 12, 14, 16, 18, 20, 22, 24, 24, 24]
    for n in range(1, 12):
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
                assert g.present == [1 if m < GR.plan_of(w, g.level).ships else 0 for m in range(3)]
                assert g.sounds & 1 << GR.SND_WARP and sum(p[6] > 0 for p in g.particles) >= 16
            elif g.phase == GR.DEPART:
                assert g.present == [0, 0, 0] and g.lost == 8 and g.sounds & 1 << GR.SND_WARP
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
    g.phase, g.left = GR.ATTACK, [0, 0, 0]
    g.present = [1, 1, 0]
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
    assert g.phase == GR.ARRIVE and g.left == GR.plan_of(w, 5).left and g.present == [0, 0, 0]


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
    at most two bullets, each aimed at the ship at the distance over 1.28 s or the level's
    least speed (0.12 R/s at level 2, 0.03 more a level), living 3.2 s; Planetoid's sound."""
    assert GR.plan_of(world()[1], 1).shoot == 0 and GR.plan_of(world()[1], 2).shoot == 1
    assert [GR.plan_of(world()[1], n).shot_speed for n in (2, 3, 9, 12)] == [
        round(v * GR.S * GR.FRAME_DT * 16) for v in (0.12, 0.15, 0.33, 0.33)]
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
    while not g.shots[0][6]:
        GR.maybe_shoot(g, w, 5, r, s)
    v, gap = g.shots[0][3:6], [a - b for a, b in zip(GR.ship_point(s), GR.position(r))]
    dist = math.sqrt(sum(c * c for c in gap))
    assert abs(math.sqrt(sum(c * c for c in v)) - dist) < 4          # 0.3 R in 1.28 s: the distance a frame (16ths)
    assert sum(a * b for a, b in zip(v, gap)) > 0.9999 * dist * math.sqrt(sum(c * c for c in v))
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
scenario_levels.seen = lambda f: [1] * GR.MAX_RAIDERS      # (every raider seen: level 1's still never shoot)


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


scenario_fire.seen = lambda f: [(f // 50 + k) % 2 for k in range(GR.MAX_RAIDERS)]


def scenario_flak(rad, w):
    """Level 9 (the bullets fastest), every raider seen, the ship flying the demo route low:
    bullets miss and run out of time, fly out of the band, or into the terrain."""
    from phgame import flight_ref as F
    from phgame.live import demo_keys
    g = GR.new_game(w)
    GR.start_level(g, w, 9)
    s = F.Ship.start(alt=1.1)
    return g, s, lambda f: demo_keys(2 * f)


scenario_flak.seen = lambda f: [1] * GR.MAX_RAIDERS


def scenario_restore(rad, w):
    """Level 4's end, humans lost, one falling and one the ship's cargo, the score short of
    10,000 by less than the tally's bonus: its tally (an extra life), then level 5 (the humans
    restored, three motherships launching, the ship hovering among their raiders)."""
    from phgame import flight_ref as F
    g = GR.new_game(w)
    s = F.Ship.start(alt=1.2)
    GR.start_level(g, w, 4)
    g.phase, g.left, g.present = GR.ATTACK, [0, 0, 0], [1, 1, 0]
    for i in range(0, 20, 2):
        g.humans[i] = GR.LOST
    g.humans[1], g.hr[1], g.hdrop[1] = GR.FALLING, g.hr[1] + 500, g.hr[1] + 500
    g.humans[3], g.cargo = GR.CARGO, 3
    g.score = 10000 - 3 * 400 - 250 + 1
    return g, s, lambda f: 0


def shot_events(g: GR.Game, w, before: list, score: int, dead: int) -> set:
    """What the frame did to the bullets (before: their slots before it): ("shot", level, by
    a raider seen), ("hit",), ("expired",), ("terrain",), ("far",)."""
    out = set()
    for b0, b1 in zip(before, g.shots):
        if b0[6] == 0 and b1[6] > 0:
            p16 = [a - v for a, v in zip(b1[0:3], b1[3:6])]
            by = [k for k, r in enumerate(g.raiders) if [c * 16 for c in GR.position(r)] == p16]
            out.add(("shot", g.level, bool(by) and all(g.seen[k] for k in by)))
            assert b1[6] == GR.SHOT_LIFE - 1 and g.sounds & 1 << GR.SND_FIRE
        elif b0[6] > 0 and b1[6] == 0:
            p = [c >> 4 for c in b1[0:3]]
            if g.dead == GR.DEAD_FRAMES and not dead and g.score >= score + GR.SCORE_SHOT:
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
                                      scenario_levels, scenario_restore, scenario_fire, scenario_flak])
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
        GR.game_frame(g, w, s, ground, keys(f))
        seen |= shot_events(g, w, before, score, dead)
        assert sum(b[6] > 0 for b in g.shots) <= GR.MAX_SHOTS
        if g.cool == GR.LASER_COOL:                    # just fired
            seen.add(("fired", F.ship_pitch(s)))
        seen |= {("dead", g.dead > 0), ("lives", g.lives), *(("human", h) for h in g.humans)}
        seen |= {("beam", any(b[9] for b in g.beams))}
        seen |= {("particles", any(p[6] for p in g.particles)), ("level", g.level, g.phase)}
        seen |= {("reward", bool(g.sounds & 1 << GR.SND_REWARD))}
    fired = {e for e in seen if e[0] == "shot"}
    assert all(by_seen for _, _, by_seen in fired), fired     # only from raiders seen
    assert all(level >= 2 for _, level, _ in fired), fired    # and never at level 1
    if scenario is scenario_levels:
        assert {("level", n, p) for n in (1, 2) for p in range(4)} <= seen and ("level", 3, GR.ATTACK) in seen
        assert g.lives > 0 and fired
    elif scenario is scenario_fire:
        assert ("hit",) in seen and g.lives < GR.LIVES and g.score >= GR.SCORE_SHOT, seen
    elif scenario is scenario_flak:
        assert {("expired",), ("terrain",), ("far",)} <= seen and len(fired) == 1, seen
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
                                      scenario_levels, scenario_restore, scenario_fire, scenario_flak])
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
                bench.poke(block_address + GR.BLOCK["SEEN"], struct.pack(f"<{GR.MAX_RAIDERS}i", *g.seen))
            t = bench.run(b, "game_entry", "game_done", timeout=30, r1=blob_address, r2=flight_address if s else 0,
                          r11=squares, r12=block_address, r13=stack)
            GR.game_frame(g, w, s, ground, keys(f - 1) if s else 0)
            worst = max(worst, t.ticks)
            if f <= 1000 or f % 50 == 0:
                want = GR.block_words(g)
                got = list(struct.unpack(f"<{len(want)}i", bench.peek(block_address, 4 * len(want))))
                assert got == want, (f, [(k, a, b) for k, (a, b) in enumerate(zip(got, want)) if a != b][:6])
            if s is not None:
                fl = struct.unpack("<16i", bench.peek(flight_address, 64))
                assert (fl[F.BLOCK["ALT"] // 4], fl[F.BLOCK["CAM_ALT"] // 4], fl[F.BLOCK["SPEED"] // 4],
                        fl[F.BLOCK["CLIMB"] // 4]) == (s.alt, s.cam_alt, s.speed, s.climb), f
        bench.close()
    with capsys.disabled():
        print(f"\nthe game's frame on the ARM ({scenario.__name__ if scenario else 'no ship'}): at most "
              f"{worst * 50e-6:.2f} ms; lost {g.lost}, lives {g.lives}, score {g.score}")
