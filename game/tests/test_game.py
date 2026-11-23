"""The game (phgame.game_ref): the raiders take humans at the prototype's pace; and the ARM's
frame (arm/game.s) against the reference, bit for bit."""

import json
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


@lru_cache(maxsize=1)
def world():
    doc = json.loads(GEOMETRY_FILEPATH.read_text())
    g = Geometry.load(GEOMETRY_FILEPATH)
    rad = Radial.from_geometry(doc)
    return rad, GR.world_from(doc, g, rad)


def test_raiders_take_humans_at_the_prototypes_pace():
    """Undefended: about 6 humans lost in the first minute, then about 3 a minute; the
    planet lost in about 7 minutes (docs/gameplay.md)."""
    rad, w = world()
    g = GR.new_game(w)
    lost = {}
    for f in range(1, 12 * 750 + 1):
        GR.game_frame(g, w)
        if f % 750 == 0:
            lost[f // 750] = g.lost
    assert 4 <= lost[1] <= 8, lost
    assert 2 <= (lost[4] - lost[1]) / 3 <= 4, lost
    assert lost[12] == 24 and lost[6] < 24, lost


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


@pytest.mark.parametrize("scenario", [scenario_play, scenario_collide, scenario_rescue, scenario_shoot])
def test_scenarios(scenario):
    """The scenarios do what they are for, in the reference."""
    from phgame import flight_ref as F
    from phgame.radial_ref import radius
    rad, w = world()
    g, s, keys = scenario(rad, w)
    ground = radius(rad, F.hi(s.u))
    seen = set()
    for f in range(1500):
        if GR.flying(g):
            for _ in range(2):
                ground = F.tick(s, keys(f), lambda d: radius(rad, d))
        GR.game_frame(g, w, s, ground, keys(f))
        if g.cool == GR.LASER_COOL:                    # just fired
            seen.add(("fired", F.ship_pitch(s)))
        seen |= {("dead", g.dead > 0), ("lives", g.lives), *(("human", h) for h in g.humans)}
        seen |= {("beam", any(b[9] for b in g.beams))}
        seen |= {("particles", any(p[6] for p in g.particles))}
    if scenario is scenario_play:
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
@pytest.mark.parametrize("scenario", [None, scenario_play, scenario_collide, scenario_rescue, scenario_shoot])
def test_arm_matches_the_reference(tmp_path, capsys, scenario):
    """The ARM's game frame and the reference's, frame by frame: their blocks, and the ship's
    fields a return sets. (No scenario: the game without a ship.)"""
    from phgame import flight_ref as F
    from phgame.armbuild import build
    from phgame.armtime import ArmBench
    from phgame.emu import Machine
    from phgame.radial_ref import radius
    rad, w = world()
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
    frames = 3000 if scenario is None else 1500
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
                if GR.flying(g):
                    for _ in range(2):
                        ground = F.tick(s, keys(f - 1), lambda d: radius(rad, d))
                fw = F.block_words(s, keys=keys(f - 1), ground=ground)
                bench.poke(flight_address, struct.pack(f"<{len(fw)}i", *fw))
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
