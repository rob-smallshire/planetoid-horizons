"""The planet lost (docs/progression.md, "Planet lost: the battle in space"; game_ref's BEAMS,
SHATTER and SPACE, debris_ref): in the reference, phase by phase; and the ARM's frame in those
phases (its lines and sprites: the beams, the debris, the HUD in space, the battle's words)
against the reference, bit for bit. (The game's own frame there: test_game's scenario_planet_lost
and scenario_battle.)"""

import json
import math
import os
import struct
from functools import lru_cache
from pathlib import Path

import pytest

from phgame import debris_ref as DR
from phgame import flight_ref as F
from phgame import game_ref as GR
from phgame import hud_ref as HUD
from phgame import motherships_ref as MS
from phgame import objects_ref as OR
from phgame import sprites as SP
from phgame.radial_ref import Radial, radius
from phgame.render_ref import Geometry
from phgame.sprites import TEXT_FIRST as T
from test_game import battle_setup, scenario_planet_lost, world

GAME_DIRPATH = Path(__file__).resolve().parents[1]
GEOMETRY_FILEPATH = GAME_DIRPATH / "data" / "planetoid-1.geometry.json"


@lru_cache(maxsize=1)
def geometry():
    return Geometry.load(GEOMETRY_FILEPATH)


@lru_cache(maxsize=1)
def segments():
    return DR.segments(geometry())


def lost_at_attack(level: int = 2, quick: bool = True, alt: float = 1.25):
    """A level's game attacking, every human lost, the ship hovering: the frame after, the
    planet lost."""
    rad, w = world(quick)
    g = GR.new_game(w)
    GR.start_level(g, w, level)
    s = F.Ship.start(alt=alt)
    g.phase = GR.ATTACK
    g.present = [1 if m < GR.plan_of(w, level).ships else 0 for m in range(GR.NSHIPS)]
    g.foes[3][:] = [GR.BOMBER, *F.hi(s.u), *F.hi(s.h), s.alt, s.alt] + [0] * (GR.FOE_WORDS - 9)
    g.mines[0][:] = [*GR.ship_point(s), 9]
    g.shots[1][:] = [16 * c for c in GR.ship_point(s)] + [0, 0, 0, 9]
    return rad, w, g, s


def run(rad, w, g, s, frames: int, keys=lambda f: 0, seen: bool = False, each=None):
    ground = radius(rad, F.hi(s.u))
    for f in range(frames):
        if GR.ship_flies(g):
            for _ in range(2):
                ground = F.tick(s, keys(f), lambda d: radius(rad, d))
        if seen:
            g.seen = [1] * GR.NSEEN
        GR.game_frame(g, w, s, ground, keys(f))
        if each:
            each(f, ground)
    return ground


def test_the_planet_lost():
    """The last human lost while attacking: the next frame the beams begin; the foes, mines and
    bullets gone; the two motherships warped (a burst each, the warp sound) to stations ahead of
    the ship, 0.7 rad along its heading and 0.35 rad apart across it, their octahedra rebuilt
    there (as the fixed stations' are built, to the rounding), their beams' feet the terrain's
    radius beneath them."""
    rad, w, g, s = lost_at_attack()
    for i in range(GR.NHUMANS):
        g.humans[i] = GR.LOST
    run(rad, w, g, s, 1)
    assert g.phase == GR.BEAMS and g.phase_t == 0
    assert not any(f[0] for f in g.foes) and not any(m[3] for m in g.mines) and not any(b[6] for b in g.shots)
    assert g.sounds & 1 << GR.SND_WARP and sum(p[6] > 0 for p in g.particles) == 32
    u = [c / (1 << 28) for c in s.u]
    h = [c / (1 << 28) for c in s.h]
    d = [[c / (1 << 14) for c in g.ms_d[m]] for m in (0, 1)]
    ang = lambda a, b: math.acos(max(-1, min(1, sum(x * y for x, y in zip(a, b)))))
    assert all(abs(ang(dm, u) - math.hypot(0.7, 0.175)) < 0.01 for dm in d), [ang(dm, u) for dm in d]
    assert all(sum(x * y for x, y in zip(dm, h)) > 0.6 for dm in d)
    assert abs(ang(d[0], d[1]) - 0.35) < 0.01
    for m in (0, 1):
        want = MS.build({"motherships": [d[m]]})[0]
        got = MS.from_geom(g.ms_geom[m])
        assert all(abs(a - b) <= 2 for v, wv in zip(got.verts, want.verts) for a, b in zip(v, wv))
        assert all(abs(a - b) <= 4 for (n, o), (wn, wo) in zip(got.faces, want.faces) for a, b in zip(n, wn))
        assert g.ms_dock[m] == got.verts[1] and g.ms_centre[m] == tuple(g.ms_geom[m][50:53])
        assert g.foot[m] == w.radius(g.ms_d[m])
    assert g.ms_d[2] == tuple(w.ms_dirs[2])                 # (absent: where it was)


def test_the_beams():
    """The beams' 6.8 s: the camera easing out to the vantage (its weight towards 1, time constant 0.6 s);
    the motherships holding at their stations for 3 s while the music fades and is silent (hushed:
    issue #18), then their lines (four a mothership, the land's complement: cyan on red), the
    battle's music, and Planetoid's mutant sound every 0.64 s; the landscape white on alternate
    frames while they fire (not before); then the
    break-up: the terrain gone (nothing inside it, the ground 0.5 R), the ship's band opened,
    Planetoid's ship-destroyed sound; and 3 s later the battle in space: each mothership
    SPACE_HP hits from destruction, its first escort staggered after 12 s."""
    rad, w, g, s = lost_at_attack()
    for i in range(GR.NHUMANS):
        g.humans[i] = GR.LOST
    run(rad, w, g, s, 1)
    lifts, mutants, flashes, beams = [], [], [], []
    g2 = geometry()

    def each(f, ground):
        lifts.append(s.vantage)
        if g.sounds & 1 << GR.SND_MUTANT:
            mutants.append(g.phase_t)
        if g.phase == GR.BEAMS:
            flashes.append((g.phase_t, dict(GR.palette(g))[GR.TERRAIN], GR.music_byte(g)))
            colour, lines = DR.beam_lines(g2, F.camera_pose(s), g)
            beams.append((g.phase_t, colour, len(lines)))
    run(rad, w, g, s, GR.BEAM_FRAMES - 1, each=each)
    assert g.phase == GR.BEAMS and not g.gone
    k = math.exp(-GR.FRAME_DT / 0.6)
    assert abs(lifts[-1] - (1 << 14) * (1 - k ** len(lifts))) < 40, lifts[-1]
    assert mutants == list(range(GR.CLOSE_IN + 1, GR.BEAM_FRAMES, GR.MUTANT_EVERY))
    held = [(c, m) for t, c, m in flashes if t <= GR.CLOSE_IN]
    firing = [(c, m) for t, c, m in flashes if t > GR.CLOSE_IN]
    assert held and set(held) == {(GR.RED, GR.MUSIC_HUSH)}
    assert {m for _, m in firing} == {GR.MUSIC_BATTLE} and firing[0][0] != firing[1][0]
    assert {c for c, _ in firing} == {GR.WHITE, GR.RED}
    assert GR.CLOSE_IN * GR.FRAME_DT >= 3.0 - GR.FRAME_DT / 2
    assert all(c == GR.CYAN for _, c, _ in beams)
    assert all(n == 0 for t, _, n in beams if t <= GR.CLOSE_IN) and any(n == 8 for t, _, n in beams)
    run(rad, w, g, s, 1)
    assert g.phase == GR.SHATTER and g.gone and g.debris == 1 and s.space and g.sounds & 1 << GR.SND_SHIP
    assert GR.terrain_at(g, w, F.hi(s.u)) == GR.GONE_GROUND and not GR.inside(g, w, (0, 0, 0))
    run(rad, w, g, s, GR.SHATTER_FRAMES)
    assert g.phase == GR.SPACE and g.hp == [GR.SPACE_HP, GR.SPACE_HP, 0, 0] and g.debris == GR.SHATTER_FRAMES + 1
    assert g.spawn[:2] == [150, 194]


def prototype_vantage(s, ms):
    """The prototype's vantage (its render), in floats, with flight_ref's VANTAGE_R: (eye, R; forward;
    up hint)."""
    def unit(v):
        n = math.sqrt(sum(c * c for c in v))
        return [c / n for c in v]
    u = [c / (1 << 28) for c in s.u]
    M = unit([sum(m[k] for m in ms) for k in range(3)])
    c = sum(a * b for a, b in zip(u, M))
    away = unit([a - b * c for a, b in zip(u, M)])
    ang = math.acos(max(-1, min(1, c))) + 0.15
    ed = [a * math.cos(ang) + b * math.sin(ang) for a, b in zip(M, away)]
    eye = [x * F.VANTAGE_R / GR.S for x in ed]
    return eye, unit([m * F.VANTAGE_LOOK / GR.S - e for m, e in zip(M, eye)]), ed


@pytest.mark.parametrize("level", [5, 9])
def test_the_vantage(level):
    """The planetoid's destruction watched from a vantage (the prototype's, replacing the tilt up):
    through the beams and the break-up the camera eases out (its weight towards 1, time constant
    0.6 s, through a smoothstep) to a point above the motherships' height, back past the ship from
    their middle, looking at a point between them and the surface: the prototype's to within a
    hundredth of an R; every mothership drawn there, unhidden (the eye above them), the surface in
    view, no HUD, the frame within its 254 lines; then back to the ship's camera exactly, in the
    battle."""
    rad, w, g, s = lost_at_attack(level=level)
    for i in range(GR.NHUMANS):
        g.humans[i] = GR.LOST
    run(rad, w, g, s, 1)
    assert sum(g.present) == GR.plan_of(w, level).ships
    g2 = geometry()
    ks = []
    run(rad, w, g, s, GR.BEAM_FRAMES - 4, each=lambda f, ground: ks.append(F.vantage_k(s)))
    assert ks == sorted(ks) and ks[-1] > (1 << 14) - 4 and ks[0] < 2500    # (two frames in)
    ms = [[c / (1 << 14) for c in g.ms_d[m]] for m in range(GR.NSHIPS) if g.present[m]]
    pose = F.camera_pose(s)
    eye, fwd, ed = prototype_vantage(s, ms)
    assert math.dist([c / GR.S for c in pose["eye"]], eye) < 0.01
    assert math.dist([c / (1 << 14) for c in pose["basis"][2]], fwd) < 0.01
    r, up, f = ([c / (1 << 14) for c in row] for row in pose["basis"])
    assert all(abs(sum(a * b for a, b in zip(x, y)) - (x is y)) < 0.01 for x in (r, up, f) for y in (r, up, f))
    assert sum(a * b for a, b in zip(up, ed)) > 0.5                    # (up its own radial's way)
    assert abs(math.hypot(*pose["eye"]) / GR.S - 2.4) < 0.01 and MS.above(pose["eye"])
    ground = radius(rad, F.hi(s.u))
    ships = [MS.from_geom(x) for x in g.ms_geom]
    for m in GR.present_ships(g):                                      # every mothership in view
        y, gr, _ = MS.frame_lines(g2, pose, ships, [0] * 160, [int(k == m) for k in range(GR.NSHIPS)])
        assert len(y) + len(gr) >= 8, m
    lines = OR.frame_lines(g2, rad, pose, ships, g, s, ground, cap=None, segs=segments())
    from phgame.render_ref import render_frame
    assert len(render_frame(g2, pose)) > 80 and F.vantage_hides_hud(s)
    assert len(lines) <= 254 and lines[-len(OR.tail_lines(g)):] == OR.tail_lines(g)
    if level == 5:                                                     # (level 9's beams are blue)
        assert (255, HUD.BLUE, 0, 0) not in lines                      # (no HUD)
    run(rad, w, g, s, 4 + GR.SHATTER_FRAMES)                           # the battle: back
    assert g.phase == GR.SPACE
    run(rad, w, g, s, 100)
    assert F.vantage_k(s) == 0 and F.camera_pose(s) == F.camera_pose(F.Ship(**{**vars(s), "vantage": 0}))


def test_the_frame_keeps_its_tail():
    """A frame with more lines than the 254 the host takes keeps its palette's and sounds' lines:
    those before are cut to leave them room (objects_ref.fit)."""
    tail = [(254, 0, 0, 0), (253, 3, 0, 0)]
    assert OR.fit([(1, 2, 3, 4)] * 300, tail, 254) == [(1, 2, 3, 4)] * 252 + tail
    assert OR.fit([(1, 2, 3, 4)] * 3, tail, 254) == [(1, 2, 3, 4)] * 3 + tail


def test_the_shell_and_the_altimeter_in_space():
    """In space the ship flies in a shell about the motherships' height, 1.5 of their diameters
    above and below it (1.54-2.26 R): below it as the planetoid breaks up, it is dragged up at
    0.2 R/s; the camera's clearance from 1.0 R; the altimeter reads the shell, 0.02 R beyond it
    each way (a tick every 0.1 R, its floor and top long, the motherships' height in magenta; no
    terrain bar, no warning); PLANET LOST no longer shown, but DESTROY THE MOTHERSHIPS for 4 s,
    and TRACTOR FIELD blinking at the shell's edges (within 0.005 R)."""
    assert (F.SPACE_FLOOR, F.SPACE_TOP) == ((MS.MS_RADIUS - 3 * MS.MS_HALF) * 16, (MS.MS_RADIUS + 3 * MS.MS_HALF) * 16)
    assert abs(F.SPACE_FLOOR / GR.A16 - 1.54) < 0.001 and abs(F.SPACE_TOP / GR.A16 - 2.26) < 0.001
    assert F.SPACE_PULL * F.TICK_HZ == pytest.approx(0.2 * GR.A16, rel=1e-3)
    rad, w, g, s = lost_at_attack()
    for i in range(GR.NHUMANS):
        g.humans[i] = GR.LOST
    run(rad, w, g, s, 1 + GR.BEAM_FRAMES)
    assert g.phase == GR.SHATTER and s.space
    alt0, alts = s.alt, []
    run(rad, w, g, s, GR.SHATTER_FRAMES, each=lambda f, ground: alts.append(s.alt))
    assert alts == [min(F.SPACE_FLOOR, alt0 + 2 * (k + 1) * F.SPACE_PULL) for k in range(len(alts))]
    assert alts[-1] == F.SPACE_FLOOR
    assert g.phase == GR.SPACE and g.phase_t == 0
    texts = OR.text_sprites(g, s, 0)
    assert [n for _, _, n in texts] == ([T, T + 1, T + 2] if g.frame & 4 else [T, T + 1])
    run(rad, w, g, s, 400, keys=lambda f: F.KEY_UP)
    assert s.alt == F.SPACE_TOP and abs(s.cam_clear - (s.cam_alt - GR.A16)) < GR.A16 // 50
    assert OR.text_sprites(g, s, 0) == ([(*SP.TEXT_AT[2], T + 2)] if g.frame & 4 else [])
    items = HUD.hud_items(g, s, GR.GONE_GROUND)
    blue = [l for c, l in items if c == HUD.BLUE]
    assert blue == HUD.static_lines(True)
    ticks = [l for l in blue if l[0] < HUD.ALT_X and l[1] == l[3]]
    assert [l[1] for l in ticks if l[0] == HUD.ALT_X - 1] == [25, 22, 19, 16, 13, 10, 7]      # 1.6-2.2 R
    assert [l[1] for l in ticks if l[0] == HUD.ALT_X - 2] == [27, 5]                          # the shell's edges
    assert (HUD.ALT_X + 1, 27, HUD.ALT_X + 2, 27) in blue and (HUD.ALT_X + 1, 5, HUD.ALT_X + 2, 5) in blue
    assert HUD.space_row(HUD.SPACE_LO) == HUD.ALT_BOT and HUD.space_row(HUD.SPACE_HI) == 4
    assert (HUD.MAGENTA, (HUD.ALT_X - 2, 16, HUD.ALT_X - 1, 16)) in items  # 1.9 R
    assert (HUD.WHITE, (HUD.ALT_X + 2, 5, HUD.ALT_X + 3, 5)) in items     # the ship, at the top
    assert not any(c == HUD.RED for c, _ in items)
    run(rad, w, g, s, 300, keys=lambda f: F.KEY_DOWN)
    assert s.alt == F.SPACE_FLOOR
    assert OR.text_sprites(g, s, 0) == ([(*SP.TEXT_AT[2], T + 2)] if g.frame & 4 else [])
    run(rad, w, g, s, 20, keys=lambda f: F.KEY_UP if f < 3 else 0)
    assert F.SPACE_FLOOR + GR.TRACTOR_EDGE < s.alt < F.SPACE_TOP - GR.TRACTOR_EDGE
    assert OR.text_sprites(g, s, 0) == []


def test_debris():
    """The debris table: every other of the prototype's 374 segments, each slot in the ring (3.0 R
    about z, 0.3 R thick), settling in 4-7 s; a segment starts as its terrain edge, flies out (smoothly: no
    step longer than its flight's share), settles exactly in its slot, then tumbles, its length
    kept; the prototype's debrisSegment (the ring's turn applied to the whole: debris_ref) to
    within a few hundredths of an R."""
    g = geometry()
    segs = segments()
    table = DR.ring_table(g)[::2]
    assert len(DR.ring_table(g)) == 374 and len(segs) == len(table) == 187
    for sg in segs:
        r = math.hypot(sg.slot[0], sg.slot[1])
        assert (r - 3 * GR.S) ** 2 + sg.slot[2] ** 2 <= (0.3 * GR.S + 2) ** 2
        assert 50 <= sg.settle <= 88
    edges = [e for k, e in enumerate(g.edges) if e["drawable"] and k % 4 == 0][::2]
    for sg, e, t in zip(segs[::9], edges[::9], table[::9]):
        a, b = (g.vertices[v] for v in e["v"])
        mid, half = DR.segment_ends(sg, 0)
        assert all(abs(m - (x + y) / 2) <= 2 for m, x, y in zip(mid, a, b))
        assert all(abs(hk - (y - x) / 2) <= 2 for hk, x, y in zip(half, a, b))
        length = math.dist(a, b) / 2
        prev = mid
        for f in range(1, 140):
            m2, h2 = DR.segment_ends(sg, f)
            assert abs(math.hypot(*h2) - length) < 6
            if f >= sg.settle:
                assert m2 == list(sg.slot)
            assert math.dist(m2, prev) < 0.2 * GR.S
            prev = m2
            want = prototype_segment(t, f * GR.FRAME_DT)
            phi = DR.ring_turn(f) * 2 * math.pi / 65536     # (the ring's turn, here on the whole)
            c, sn = math.cos(phi), math.sin(phi)
            turned = [[(p[0] * c - p[1] * sn) * GR.S, (p[0] * sn + p[1] * c) * GR.S, p[2] * GR.S] for p in want]
            mw = [(x + y) / 2 for x, y in zip(*turned)]
            mg = [(m2[0] * c - m2[1] * sn), (m2[0] * sn + m2[1] * c), m2[2]]
            if f < sg.settle:                                  # (moving: its path, not the turn's start)
                assert math.dist(mg, mw) < 0.08 * GR.S, (f, mg, mw)
            else:
                assert math.dist(mg, mw) < 0.01 * GR.S, (f, mg, mw)


def prototype_segment(b: dict, t: float):
    """The prototype's debrisSegment, in floats (R), but its slot unturned (the turn applied by the
    caller to the whole)."""
    def turn_about(v, k, a):
        c, s = math.cos(a), math.sin(a)
        kv = sum(x * y for x, y in zip(k, v))
        cr = [k[1] * v[2] - k[2] * v[1], k[2] * v[0] - k[0] * v[2], k[0] * v[1] - k[1] * v[0]]
        return [x * c + y * s + kk * kv * (1 - c) for x, y, kk in zip(v, cr, k)]
    x = min(1, max(0, t / b["settle"]))
    e = x * x * (3 - 2 * x)
    slot = b["slot"]
    r0, r1 = math.hypot(*b["mid0"]), math.hypot(*slot)
    d0, d1 = [c / r0 for c in b["mid0"]], [c / r1 for c in slot]
    ang = math.acos(max(-1, min(1, sum(p * q for p, q in zip(d0, d1)))))
    w = [q - math.cos(ang) * p for p, q in zip(d0, d1)]
    n = math.hypot(*w)
    dirn = [p * math.cos(ang * e) + q / n * math.sin(ang * e) for p, q in zip(d0, w)]
    mid = [c * (r0 + (r1 - r0) * e) for c in dirn]
    half = turn_about(b["half0"], b["axis"], b["spin"] * e + 0.3 * max(0, t - b["settle"]))
    return [m + h for m, h in zip(mid, half)], [m - h for m, h in zip(mid, half)]


def test_escorts_swarm():
    """In space the motherships' raiders launch after 12 s of calm, one every 7 s, at most 4 about,
    and swarm: each circling the ship 0.1-0.3 rad from it (left behind while it flies flat out:
    issue #4), at its beam's height (give or take)
    within the shell, and shooting while seen (at level 1 too)."""
    rad, w, g, s = lost_at_attack(level=1)
    for i in range(GR.NHUMANS):
        g.humans[i] = GR.LOST
    g.left = [6, 0, 0, 0]
    run(rad, w, g, s, 1 + GR.BEAM_FRAMES + GR.SHATTER_FRAMES + 1)
    assert g.phase == GR.SPACE and GR.alive(g) == 0
    launches, offs, shots = [], [], 0

    def each(f, ground):
        nonlocal shots
        if g.sounds & 1 << GR.SND_WARP:
            launches.append(g.phase_t)
        if g.sounds & 1 << GR.SND_FIRE:
            shots += 1
        u = F.hi(s.u)
        assert all(F.SPACE_FLOOR <= r.alt <= F.SPACE_TOP for r in g.raiders if r.state == GR.ESCORT)
        for r in g.raiders:
            if r.state == GR.ESCORT and g.phase_t > 150 + 88 * 4 + 100:
                offs.append(math.acos(min(1, GR.dot28(r.d, u) / (1 << 28))))
        assert GR.alive(g) <= GR.MAX_ESCORTS
    run(rad, w, g, s, 1000, seen=True, each=each, keys=lambda f: F.KEY_THRUST if f % 300 < 100 else 0)
    assert launches[:4] == [150, 238, 326, 414], launches
    assert all(r.state == GR.ESCORT for r in g.raiders if r.state != GR.FREE)
    assert offs and 0.095 < min(offs) and max(offs) < 1.5, (min(offs), max(offs))   # (left behind a while
    assert sorted(offs)[len(offs) // 2] < 0.35, sorted(offs)[len(offs) // 2]           # by the ship flat out)
    assert shots > 0 or g.dead


def test_hit_flashes():
    """A mothership hit at its weak spot is white for 0.16 s (2 frames: all its lines white, after
    the others'), its flash counting down in space; from 3 hits left it is white on odd frames
    too (frantic); never while not in space (no hits then)."""
    rad, w = world()
    g, s = battle_setup(w, left=(0, 0, 0))
    frames = []

    def each(f, ground):
        if g.phase == GR.SPACE:
            frames.append((g.frame, list(g.white), list(g.hp)))
        else:
            assert g.white == [0, 0, 0, 0]
    run(rad, w, g, s, 120, keys=lambda f: GR.KEY_FIRE, each=each)
    hit = {(m, f) for (f, _, hp), (_, _, hp0) in zip(frames[1:], frames) for m in (0, 1) if hp[m] < hp0[m]}
    seen = set()
    for frame, wh, hp in frames[1:]:
        for m in (0, 1):
            flashing = (m, frame) in hit or (m, frame - 1) in hit
            want = flashing or hp[m] <= GR.FRANTIC and frame & 1 == 1
            assert wh[m] == want, (frame, m, wh, hp)
            if hp[m] > 0:
                seen.add((flashing, hp[m] <= GR.FRANTIC, wh[m]))
    assert {(True, False, 1), (False, False, 0), (False, True, 0), (False, True, 1)} <= seen, seen
    assert GR.MS_FLASH == 2
    # its lines: all white, after the others' yellow and green
    g2 = geometry()
    g, s = battle_setup(w)
    pose = F.camera_pose(s)
    ships = [MS.from_geom(wd) for wd in g.ms_geom]
    sky = [4095] * 160
    y0, gr0, w0 = MS.frame_lines(g2, pose, ships, sky, g.present)
    y1, gr1, w1 = MS.frame_lines(g2, pose, ships, sky, g.present, [1, 0, 0, 0])
    alone_y, alone_g, _ = MS.frame_lines(g2, pose, ships, sky, [1, 0, 0, 0])
    assert not w0 and w1 and len(w1) == len(alone_y) + len(alone_g)
    assert len(y1) + len(gr1) + len(w1) == len(y0) + len(gr0)
    g.white = [1, 0, 0, 0]
    lines = OR.frame_lines(g2, rad, pose, ships, g, s, F.GONE_GROUND, cap=None)
    k = lines.index((MS.MARKER, MS.WHITE, 0, 0))
    assert lines[k + 1:k + 1 + len(w1)] == w1 and lines.index((MS.MARKER, MS.GREEN, 0, 0)) < k


def test_weak_spots_found_by_ear():
    """In space a beam reaching a mothership's weak spot (its lower apex) hits it: Planetoid's
    explosion (its hit and destroyed sounds), a burst of 20 (white, yellow, magenta, red), white for
    2 frames, a hit less. Its hull elsewhere (the beam's nearest to its centre inside the
    octahedron) stops the beam there, harmless: a clunk (sound 20) and a spark of 4 (blue and
    white), no flash. Beside it, the beam runs on: nothing."""
    from test_game import hull_setup
    rad, w = world()
    for kind in ("weak", "hull"):
        if kind == "weak":
            g, s = battle_setup(w, left=(0, 0, 0))
            g.present = [1, 0, 0, 0]
        else:
            g, s = hull_setup(w)
        g.invuln = 1000
        hp, events = list(g.hp), []

        def each(f, ground):
            events.append((g.sounds, sum(1 for p in g.particles if p[6]), {p[7] for p in g.particles if p[6]},
                           list(g.flash), list(g.hp), [list(b) for b in g.beams]))
        run(rad, w, g, s, 12, keys=lambda f: GR.KEY_FIRE if f == 0 else 0, each=each)
        hit = next(k for k, e in enumerate(events) if e[0] & (1 << GR.SND_HIT | 1 << GR.SND_CLUNK))
        sounds, n, colours, flash, hp1, beams = events[hit]
        beam = next(b for b in beams if b[6] < GR.LASER_LEN)
        if kind == "weak":
            assert sounds & 1 << GR.SND_HIT and sounds & 1 << GR.SND_EXPLODE and not sounds & 1 << GR.SND_CLUNK
            assert n == 20 and colours == {GR.WHITE, GR.YELLOW, GR.MAGENTA, GR.RED}
            assert hp1[0] == hp[0] - 1 and flash[0] == GR.MS_FLASH
            assert abs(beam[6] - 0.301 * GR.S) < 0.02 * GR.S
        else:
            assert sounds & 1 << GR.SND_CLUNK and not sounds & (1 << GR.SND_HIT | 1 << GR.SND_EXPLODE)
            assert n == 4 and colours == {GR.BLUE, GR.WHITE}
            assert hp1 == hp and flash == [0, 0, 0, 0] and g.hp == hp and g.white == [0, 0, 0, 0]
            assert abs(beam[6] - 0.30 * GR.S) < 0.02 * GR.S        # (stopped at the hull)
            assert sum(1 for e in events if e[0] & 1 << GR.SND_CLUNK) == 1
            assert (OR.SOUND, GR.SND_CLUNK, 0, 0) in OR.sound_lines(GR.Game(rng=1, sounds=sounds))
    # beside it: the beam runs its full length, nothing hit
    g, s = hull_setup(w)
    g.present = [0, 1, 0, 0]
    g.invuln = 1000
    beams = []
    run(rad, w, g, s, 6, keys=lambda f: GR.KEY_FIRE if f == 0 else 0,
        each=lambda f, ground: beams.append([list(b) for b in g.beams if b[9]]))
    assert all(b[6] == GR.LASER_LEN for bs in beams for b in bs) and g.hp[1] == GR.SPACE_HP


def test_victory_hyperspaces_home():
    """Every mothership destroyed: the wreck watched for 3 s, then, behind the tally (which has no
    humans to count: none left), the ship is cut back to where a game starts: its place, heading and height, the
    camera's as at a new game, at rest, out of space, the camera the ship's (no vantage); then the next level on
    a new planetoid: the terrain back, the next colour (red to green, before level 5's), its
    humans restored, the motherships home; the ship invulnerable for 2 s; no mothership white;
    the debris gone."""
    rad, w = world()
    g, s = battle_setup(w)
    g.hp = [1, 1, 0, 0]
    g.left = [0, 0, 0, 0]
    s.speed, s.bank, s.climb, s.cam_climb, s.aim, s.vantage = 9000, 3000, 200, 50, 4000, 7
    events, arrived, won = [], [], []

    def each(f, ground):
        events.append((g.phase, g.level, g.score))
        if g.phase == GR.TALLY and not won:
            won.append(F.ship_from_words(F.block_words(s)))
        if g.phase == GR.ARRIVE and not arrived:
            arrived.append((GR.game_from_words(GR.block_words(g)), F.ship_from_words(F.block_words(s))))
    run(rad, w, g, s, 60 + GR.WON_FRAMES, keys=lambda f: GR.KEY_FIRE, each=each)
    assert sum(e[0] == GR.WON for e in events) == GR.WON_FRAMES
    home = F.Ship.start(alt=F.START_ALT)
    assert won[0] == home and won[0].alt == home.cam_alt == round(1.36 * GR.A16)
    g, ship = arrived[0]
    assert ship == home                                 # (the world frozen through the tally)
    assert g.level == 3 and g.shift == 1 and not g.gone and not g.debris
    assert g.score == 2 * GR.SCORE_MOTHERSHIP and g.men == 0
    assert g.humans == [GR.GROUND] * GR.NHUMANS and g.ms_d == [tuple(d) for d in w.ms_dirs]
    assert g.invuln == GR.INVULN_FRAMES and g.flash == [0, 0, 0, 0] and g.white == [0, 0, 0, 0]
    assert dict(GR.palette(g))[GR.TERRAIN] == GR.GREEN_C
    assert GR.land_colour(5, g.shift) == GR.YELLOW
    tally = [e for e in events if e[0] == GR.TALLY]
    assert len(tally) == GR.TALLY_PAUSE


def test_the_wreck_and_won():
    """A mothership destroyed breaks up: its octahedron's 12 edges, where they were (8 yellow, 4
    green, as drawn), each flying out from its centre at 0.03-0.08 R/s, tumbling about its own axis
    at 1-3 rad/s either way, its length kept, gone after 3.5 s; unhidden lines. The last destroyed:
    the escorts blown up (no score) and gone, their bullets too; 3 s watching the wreck ("won": the
    ship still in the shell, the ring still turning; no PLANET LOST, no battle words, no flashes),
    then the tally."""
    from test_game import wrecks_setup
    rad, w = world()
    g, s = wrecks_setup(w)
    g.invuln = 1000
    geom = [list(x) for x in g.ms_geom]
    first, at_won = {}, []

    def each(f, ground):
        for m in range(GR.NSHIPS):
            if g.wreck[m] and m not in first:
                first[m] = (f, [list(sg) for sg in g.wsegs[12 * m:12 * m + 12]])
        if g.phase == GR.WON and not at_won:
            at_won.append((f, [list(p) for p in g.particles], g.score))
    score0 = g.score
    run(rad, w, g, s, 16, keys=lambda f: GR.KEY_FIRE, each=each)
    assert sorted(first) == [0, 1, 2, 3] and g.phase == GR.WON and all(g.wreck)
    won_f, particles, score = at_won[0]
    assert score == score0 + 4 * GR.SCORE_MOTHERSHIP                 # (the escorts: none)
    assert any(p[6] and p[7] == GR.GREEN_C for p in particles)       # (their bursts)
    for m, (f, segs) in first.items():
        assert g.wreck[m] >= 2
        c = geom[m][50:53]
        for e, ((a, b, *_), sg) in enumerate(zip(MS.EDGES, segs)):
            va, vb = geom[m][3 * a:3 * a + 3], geom[m][3 * b:3 * b + 3]
            v16 = sg[3:6]
            mid = [(x - v) / 16 for x, v in zip(sg[0:3], v16)]          # (a step out already)
            assert math.dist(mid, [(x + y) / 2 for x, y in zip(va, vb)]) <= 2
            speed = math.hypot(*v16) / 16 / GR.S / GR.FRAME_DT
            assert 0.0295 < speed < 0.0805, speed
            out = [x - y for x, y in zip(mid, c)]
            assert sum(x * y for x, y in zip(out, v16)) / math.hypot(*out) / math.hypot(*v16) > 0.999
            spin = abs(sg[15]) * 2 * math.pi / 65536 / GR.FRAME_DT
            assert 0.99 < spin < 3.01, spin
            length = math.dist(va, vb) / 2
            for age in range(0, 44, 5):
                assert abs(math.hypot(*DR.wreck_half(sg, age)) - length) < 6
            h0 = DR.wreck_half(sg, 0)
            assert math.dist(h0, [(y - x) / 2 for x, y in zip(va, vb)]) <= 2
    assert {sg[15] > 0 for sg in g.wsegs} == {True, False}
    # won: the escorts blown up (green among the particles), no score for them, no bullets
    assert all(r.state == GR.FREE for r in g.raiders) and not any(b[6] for b in g.shots)
    pose = F.camera_pose(s)
    OR.set_top(geometry(), g, pose)                             # (the HUD's clip, as frame_lines sets it)
    yellow, green = DR.wreck_lines(geometry(), pose, g)
    assert yellow and green
    lines = OR.frame_lines(geometry(), rad, pose, [MS.from_geom(x) for x in g.ms_geom], g, s, GR.GONE_GROUND,
                           cap=None, segs=segments())
    k = lines.index((MS.MARKER, MS.YELLOW, 0, 0))
    assert lines[k + 1:k + 1 + len(yellow)] == yellow           # (no mothership left: the wreck's first)
    phases, ages = [], []

    def watch(f, ground):
        phases.append(g.phase)
        ages.append(list(g.wreck))
        if g.phase == GR.WON:
            assert s.space and g.gone and g.debris and F.SPACE_FLOOR <= s.alt <= F.SPACE_TOP
            assert OR.text_sprites(g, s, 0) == [] and g.white == [0, 0, 0, 0]
            assert not any(c == HUD.RED for c, _ in HUD.hud_items(g, s, GR.GONE_GROUND))   # (no PLANET LOST)
    run(rad, w, g, s, 60, keys=lambda f: F.KEY_UP if f % 20 < 5 else 0, each=watch)
    assert phases.count(GR.WON) + 16 - won_f == GR.WON_FRAMES and phases[phases.count(GR.WON)] == GR.TALLY
    assert all(a[m] <= GR.WRECK_FRAMES for a in ages for m in range(GR.NSHIPS))
    k = phases.index(GR.TALLY)
    assert all(a == [0, 0, 0, 0] for a in ages[k:])
    # a wreck alone: drawn for 3.5 s (43 frames: its age 1 to 43), its middles flying out
    g, s = wrecks_setup(w)
    g.present = [1, 1, 0, 0]
    GR.wreck_mothership(g, 2)
    ages, dists = [], []
    c = g.ms_geom[2][50:53]

    def alone(f, ground):
        ages.append(g.wreck[2])
        if g.wreck[2]:
            dists.append(math.dist([x / 16 for x in g.wsegs[24][0:3]], c))
    run(rad, w, g, s, 50, each=alone)
    assert ages[:44] == list(range(2, 45)) + [0] and all(b > a for a, b in zip(dists, dists[1:]))


def test_the_quick_key():
    """On the quick disc, H pressed while Z and X are held loses every human at once (the planet
    lost next frame, each mothership present holding four raiders for escorts); else H shows and
    hides the HUD, as ever."""
    for quick in (True, False):
        rad, w, g, s = lost_at_attack(quick=quick)
        g.left = [1, 0, 0, 0]
        run(rad, w, g, s, 3, keys=lambda f: GR.KEY_BOTH | GR.KEY_HUD if f else 0)
        if quick:
            assert g.phase == GR.BEAMS and g.hud == 1 and g.left == [4, 4, 0, 0]
        else:
            assert g.phase == GR.ATTACK and g.hud == 0


def phases(every: int = 4):
    """Frames from scenario_planet_lost (the beams, the break-up, the battle) and from the battle
    (motherships hit and destroyed, the victory): (pose, ship, ground, game) every ``every``."""
    from phgame import flight_ref as F
    out = []
    rad, w = world(True)
    g, s, keys = scenario_planet_lost(rad, w)
    ground = radius(rad, F.hi(s.u))
    for f in range(700):
        if GR.ship_flies(g):
            for _ in range(2):
                ground = F.tick(s, keys(f), lambda d: radius(rad, d))
        g.seen = [1] * GR.NSEEN
        pose = F.camera_pose(s)
        GR.game_frame(g, w, s, ground, keys(f))
        if f >= 36 and f % every == 0:
            out.append((pose, F.ship_from_words(F.block_words(s)), ground, GR.game_from_words(GR.block_words(g))))
    rad, w = world()
    g, s = battle_setup(w)
    for f in range(160):
        if GR.ship_flies(g):
            for _ in range(2):
                ground = F.tick(s, GR.KEY_FIRE, lambda d: radius(rad, d))
        pose = F.camera_pose(s)
        GR.game_frame(g, w, s, ground, GR.KEY_FIRE)
        if f % every == 0 and g.phase != GR.TALLY:      # (the tally's frame: test_live's)
            out.append((pose, F.ship_from_words(F.block_words(s)), ground, GR.game_from_words(GR.block_words(g))))
    from test_game import wrecks_setup
    g, s = wrecks_setup(w)                              # four wrecks at once, every frame of them
    g.invuln = 1000
    for f in range(56):
        if GR.ship_flies(g):
            for _ in range(2):
                ground = F.tick(s, GR.KEY_FIRE if f < 16 else F.KEY_UP, lambda d: radius(rad, d))
        pose = F.camera_pose(s)
        GR.game_frame(g, w, s, ground, GR.KEY_FIRE if f < 16 else 0)
        if g.phase != GR.TALLY:
            out.append((pose, F.ship_from_words(F.block_words(s)), ground, GR.game_from_words(GR.block_words(g))))
    return rad, w, out


@pytest.mark.emulator
@pytest.mark.skipif(not os.environ.get("BEEBIUM_AES_SERVER"), reason="BEEBIUM_AES_SERVER not set")
def test_arm_matches_the_reference(tmp_path, capsys):
    """The frame's lines and sprites in the planet lost's phases, the ARM's (debris.s, motherships.s
    from the game's octahedra, humans.s, hud.s) against the reference's (objects_ref.frame_lines,
    frame_sprites and the rest): the beams, the debris, the HUD in space, the battle's words, the
    motherships white when hit."""
    from phgame import humans_ref as HR
    from phgame import sprites as SP
    from phgame.armbuild import build
    from phgame.armgeom import CTX, Layout, context, geometry_blob
    from phgame.armtime import ArmBench
    from phgame.emu import Machine
    from phgame.radial_ref import blob_words
    g = geometry()
    rad, w, frames = phases()
    sprites = SP.game_sprites()
    hz = HR.horizon(rad, w.humans)
    segs = segments()
    arm = GAME_DIRPATH / "arm"
    SP.write_asm_tables(tmp_path)
    HR.write_asm_tables(tmp_path, w.humans, rad)
    GR.write_asm_tables(tmp_path, w)
    ships = MS.build(json.loads(GEOMETRY_FILEPATH.read_text()))
    MS.write_asm_tables(tmp_path, ships)
    HUD.write_asm_tables(tmp_path, HUD.ms_centres(ships))
    DR.write_asm_tables(tmp_path, segs)
    b = build([arm / "bench" / "planet.s", arm / "render.s", arm / "radial.s", arm / "humans.s", arm / "sprite.s",
               arm / "game.s", arm / "motherships.s", arm / "hud.s", arm / "debris.s", arm / "qsmul.s",
               arm / "udiv.s"], tmp_path, "planet", 0x20000, include_dirpaths=[tmp_path])
    lay = Layout(ctx=0xC0000, stack_top=0xBFF00, work=0xC1000, geom=0x60000)   # (the program is long)
    places = lay.place(g)
    assert 0x20000 + len(b.data) < lay.geom
    blob_address, list_address, game_address, flight_address = 0x300000, 0x2F0000, 0x2E0000, 0x2D0000
    blob = blob_words(rad)
    seen = {}
    worst_debris = worst = worst_wreck = worst_vantage = most_lines = 0
    from phgame.render_ref import render_frame
    with Machine() as m:
        m.boot()
        bench = ArmBench(m)
        bench.load(b)
        bench.run(b, "init_entry", "init_done", timeout=120, r11=lay.squares, r13=lay.stack_top)
        bench.poke(lay.geom, geometry_blob(g, places))
        bench.poke(places["cam"], bytes(places["end"] - places["cam"]))
        bench.poke(blob_address, struct.pack(f"<{len(blob)}i", *blob))
        bench.poke(b.symbols["human_states"], struct.pack("<i", game_address + GR.BLOCK["HUMANS"]))
        bench.poke(b.symbols["ms_present"], struct.pack("<i", game_address + GR.BLOCK["PRESENT"]))
        bench.poke(b.symbols["ms_geom"], struct.pack("<i", game_address + GR.BLOCK["MSGEOM"]))
        bench.poke(b.symbols["ms_white"], struct.pack("<i", game_address + GR.BLOCK["WHITE"]))
        for stamp, (pose, s, ground, game) in enumerate(frames, 1):
            keep = bench.peek(lay.ctx + CTX["PEYE"], 16)
            ctx = bytearray(context(g, pose, stamp, places))
            ctx[CTX["PEYE"]:CTX["PEYE"] + 16] = keep
            ctx[CTX["TOP"]:CTX["TOP"] + 4] = struct.pack("<i", HUD.TOP_Y16 if game.hud else 0)
            ctx[CTX["FAR"]:CTX["FAR"] + 4] = struct.pack("<i", MS.FAR if game.gone else 0)
            bench.poke(lay.ctx, bytes(ctx))
            words = GR.block_words(game)
            bench.poke(game_address, struct.pack(f"<{len(words)}i", *words))
            fw = F.block_words(s, ground=ground)
            fw[F.BLOCK["VIEW"] // 4] = F.view_step(s)
            bench.poke(flight_address, struct.pack(f"<{len(fw)}i", *fw))
            base = dict(r10=lay.ctx, r11=lay.squares, r13=lay.stack_top)
            if game.gone:
                tr = bench.run(b, "space_entry", "space_done", timeout=60, **base)
            else:
                tr = bench.run(b, "render_entry", "render_done", timeout=120, **base)
            if game.phase == GR.BEAMS and F.vantage_hides_hud(s):
                worst_vantage = max(worst_vantage, tr.ticks)
                most_lines = max(most_lines, len(OR.frame_lines(g, rad, pose, ships, game, s, ground, cap=None,
                                                                segs=segs)))
            (n_terrain,) = struct.unpack("<i", bench.peek(places["lines"], 4))
            tm = bench.run(b, "ms_entry", "ms_done", timeout=60, r8=game_address, **base)
            bench.poke(list_address, bytes(4))
            regs = dict(r9=list_address, r12=blob_address, **base)
            bench.run(b, "humans_entry", "humans_done", timeout=60, **regs)
            t = bench.run(b, "objects_entry", "objects_done", timeout=60, r8=game_address, r7=flight_address, **regs)
            bench.run(b, "effects_entry", "effects_done", timeout=60, r8=game_address, r7=flight_address, **regs)
            if game.shown:
                bench.run(b, "ship_entry", "ship_done", timeout=60, **{**regs, "r12": flight_address})
            if GR.flying(game):
                bench.run(b, "reticle_entry", "reticle_done", timeout=60, **{**regs, "r12": flight_address})
            bench.run(b, "popups_entry", "popups_done", timeout=60, r8=game_address, r7=flight_address, **regs)
            if game.hud:
                bench.run(b, "hud_entry", "hud_done", timeout=60, r8=game_address, r7=flight_address, **regs)
            td = bench.run(b, "debris_entry", "debris_done", timeout=60, r8=game_address, **regs)
            (n,) = struct.unpack("<i", bench.peek(list_address, 4))
            got = [struct.unpack_from("<5i", bench.peek(list_address + 4 + 20 * k, 20)) for k in range(n)]
            boxes = OR.Boxes(g, pose)
            ship = SP.ship_sprite(g, s, pose, sprites) if game.shown else None
            listed = OR.frame_sprites(g, rad, pose, w.humans, game, sprites, ship, OR.ship_depth(pose, s), hz, boxes)
            reticle = SP.reticle_sprite(g, s, pose, sprites) if GR.flying(game) else None
            listed += [reticle] if reticle else []
            listed += OR.shrapnel_sprites(g, pose, game, sprites, len(listed))
            listed += OR.popup_sprites(g, pose, game, sprites, len(listed))
            listed += OR.text_sprites(game, s, len(listed))
            want = [(left, top, k, sprites[k].w, sprites[k].h) for left, top, k in listed]
            assert got == want, (stamp, game.phase, got, want)
            (n,) = struct.unpack("<i", bench.peek(places["lines"], 4))
            raw = bench.peek(places["lines"] + 4, 4 * n)
            got_lines = [tuple(raw[4 * i:4 * i + 4]) for i in range(n)]
            if game.gone:
                want_lines = OR.frame_lines(g, rad, pose, ships, game, s, ground, boxes, cap=254, segs=segs)
                assert got_lines[:254] == want_lines, (stamp, game.phase, len(got_lines), len(want_lines),
                    [(i, a, c) for i, (a, c) in enumerate(zip(got_lines, want_lines)) if a != c][:6])
            else:
                want_lines = OR.frame_lines(g, rad, pose, ships, game, s, ground, boxes, cap=None, segs=segs)
                terrain = render_frame(g, pose)
                assert got_lines[n_terrain:] == want_lines[len(terrain):], (stamp, game.phase)
            g.top = 0
            debris = sum(1 for k, l in enumerate(want_lines) if l[0] < 253 and game.gone
                         and any(x == (255, GR.TERRAIN, 0, 0) for x in want_lines[:k]))
            key = (game.phase, game.gone)
            seen[key] = seen.get(key, 0) + 1
            seen["debris"] = seen.get("debris", 0) + debris
            seen["beams"] = seen.get("beams", 0) + len(DR.beam_lines(g, pose, game)[1])
            seen["texts"] = seen.get("texts", 0) + len(OR.text_sprites(game, s, 0))
            seen["white"] = seen.get("white", 0) + any(game.white[m] and game.present[m] for m in range(GR.NSHIPS))
            wy, wg = DR.wreck_lines(g, pose, game)
            seen["wreck"] = seen.get("wreck", 0) + len(wy) + len(wg)
            if all(game.wreck):
                seen["wrecks4"] = seen.get("wrecks4", 0) + 1
                worst_wreck = max(worst_wreck, tm.ticks)
            worst_debris = max(worst_debris, td.ticks)
            if os.environ.get("PH_TIMES"):
                print("debris", game.phase, game.debris, round(td.ticks * 50e-6, 2), debris)
            worst = max(worst, t.ticks)
        bench.close()
    with capsys.disabled():
        print(f"\nthe planet lost on the ARM: {len(frames)} frames {seen}; the debris and palette at most "
              f"{worst_debris * 50e-6:.2f} ms, the objects {worst * 50e-6:.2f} ms, the motherships, "
              f"their wrecks and beams with four wrecks {worst_wreck * 50e-6:.2f} ms; the terrain from the "
              f"vantage {worst_vantage * 50e-6:.2f} ms, its frames' lines at most {most_lines}")
    assert worst_vantage and most_lines <= 254
    assert seen["wreck"] > 100 and seen["wrecks4"] > 10
    assert seen["debris"] > 100 and seen["beams"] > 20 and seen["texts"] > 5 and seen["white"] > 5
    assert all(seen.get((p, gone), 0) for p, gone in ((GR.BEAMS, 0), (GR.SHATTER, 1), (GR.SPACE, 1)))
