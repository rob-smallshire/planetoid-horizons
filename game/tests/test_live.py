"""The live orbit end to end: the ARM renders each frame (arm/render.s), streams it through
R1, and the host draws it (host/hframe.asm).

The last frame (249) is left in main RAM; it must match line2 drawing the reference
renderer's lines for that pose in py65, pixel for pixel.
"""

import os
from pathlib import Path

import pytest

from phgame import hostbuild
from phgame.m6502 import mode2_pixels
from phgame.render_ref import Geometry, render_frame
from test_frames import TEXT_ROWS, expected_pixels

pytestmark = [pytest.mark.emulator,
              pytest.mark.skipif(not os.environ.get("BEEBIUM_AES_SERVER"), reason="BEEBIUM_AES_SERVER not set")]
GAME_DIRPATH = Path(__file__).resolve().parents[1]


def test_live_orbit(tmp_path):
    from phgame.emu import Machine
    from phgame.hwdiscs import live_aes
    from phgame.live import GEOMETRY_FILEPATH
    g = Geometry.load(GEOMETRY_FILEPATH)
    disc_filepath = live_aes(tmp_path)
    h = hostbuild.build(GAME_DIRPATH / "host" / "hframe.asm", tmp_path / "h2", "hframe.bin")
    with Machine(disc_filepath) as m:
        m.boot()
        m.shift_break()
        m.bbc.debugger.run_to(h.symbols["finish"] + 8, timeout=600)
        screen = bytes(m.host_peek(0x3000, 0x5000))
        m.bbc.debugger.ensure_running()
        m.settle(1.0)
        f, t = m.host_peek(0x71, 2), m.host_peek(h.symbols["t1"], 2)
    drawn, cs = f[0] | f[1] << 8, t[0] | t[1] << 8
    print(f"\n{drawn} frames in {cs} cs: {drawn / cs * 100:.2f} fps")
    assert drawn == 250
    mem = [0] * 0x10000
    mem[0x3000:0x8000] = list(screen)
    got = {p: c for p, c in mode2_pixels(mem).items() if p[1] >= TEXT_ROWS}
    want = {p: c for p, c in expected_pixels(render_frame(g, g.poses[249]), tmp_path).items() if p[1] >= TEXT_ROWS}
    assert got == want


def test_flying(tmp_path):
    """The ship flown by the demo keys, the camera's clearance from the terrain beneath it
    (radial.s): the last frame is the reference's, pixel for pixel: the terrain from the pose
    phgame.flight_ref flies to, the motherships, and over it the humans, raiders and captives in
    sight as the game (phgame.game_ref) has them (phgame.objects_ref), and the ship."""
    from phgame import flight_ref as F
    from phgame.emu import Machine
    from phgame.hwdiscs import fly_aes
    import json
    from phgame.live import FLY_START_ALT, GEOMETRY_FILEPATH, demo_keys
    from phgame.radial_ref import Radial, radius
    g = Geometry.load(GEOMETRY_FILEPATH)
    rad = Radial.from_geometry(json.loads(GEOMETRY_FILEPATH.read_text()))
    from phgame import game_ref as GR
    from phgame import objects_ref as OR
    world = GR.world_from(json.loads(GEOMETRY_FILEPATH.read_text()), g, rad)
    game = GR.new_game(world)
    s = F.Ship.start(alt=FLY_START_ALT)
    ground, tick = radius(rad, F.hi(s.u)), 0
    for frame in range(250):
        if GR.ship_flies(game):              # (the demo's keys run only while the ship flies)
            for _ in range(2):
                ground = F.tick(s, demo_keys(tick), lambda d: radius(rad, d))
                tick += 1
        GR.game_frame(game, world, s, ground)
    pose = F.camera_pose(s)
    from phgame import motherships_ref as MS
    boxes = OR.Boxes(g, pose)
    want_lines = OR.frame_lines(g, rad, pose, MS.build(json.loads(GEOMETRY_FILEPATH.read_text())), game, s, ground,
                                boxes)
    yellow = green = [l for l in want_lines if l[0] == 255]
    from phgame import humans_ref as HR
    from phgame.sprites import draw, game_sprites, ship_sprite
    sprites = game_sprites()
    ship = ship_sprite(g, s, pose, sprites) if game.shown else None
    on_screen = OR.frame_sprites(g, rad, pose, world.humans, game, sprites, ship, OR.ship_depth(pose, s),
                                 boxes=boxes)
    from phgame.sprites import reticle_sprite
    reticle = reticle_sprite(g, s, pose, sprites) if GR.flying(game) else None
    on_screen += [reticle] if reticle else []
    on_screen += OR.shrapnel_sprites(g, pose, game, sprites, len(on_screen))
    on_screen += OR.popup_sprites(g, pose, game, sprites, len(on_screen))
    disc_filepath = fly_aes(tmp_path)
    h = hostbuild.build(GAME_DIRPATH / "host" / "hframe.asm", tmp_path / "h2", "hframe.bin")
    with Machine(disc_filepath) as m:
        m.boot()
        m.shift_break()
        m.bbc.debugger.run_to(h.symbols["finish"] + 8, timeout=600)
        screen = bytes(m.host_peek(0x3000, 0x5000))
        m.bbc.debugger.ensure_running()
        m.settle(1.0)
        f, t = m.host_peek(0x71, 2), m.host_peek(h.symbols["t1"], 2)
    drawn, cs = f[0] | f[1] << 8, t[0] | t[1] << 8
    print(f"\nflying: {drawn} frames in {cs} cs: {drawn / cs * 100:.2f} fps; last frame {len(want_lines)} lines, "
          f"{len(on_screen) - 1} sprites but the ship, {len(yellow)} colour groups, lives {game.lives}")
    assert drawn == 250
    mem = [0] * 0x10000
    mem[0x3000:0x8000] = list(screen)
    got = {p: c for p, c in mode2_pixels(mem).items() if p[1] >= TEXT_ROWS}
    want_px = expected_pixels(want_lines, tmp_path)
    for left, top, n in on_screen:
        draw(want_px, sprites[n], left, top)
    want = {p: c for p, c in want_px.items() if p[1] >= TEXT_ROWS and c}
    got = {p: c for p, c in got.items() if c}
    assert got == want


@pytest.mark.xdist_group("quick")
def test_keys_fly_the_ship(new_game):
    """The host reads the keys each frame and sends them through R2; the ARM flies by them:
    Z with Space banks left and speeds up; then Space alone levels out; then nothing, a hover."""
    from phgame import flight_ref as F
    p, kb = new_game, new_game.m.bbc.keyboard
    assert p.until_frames(5, 30)
    assert p.ship().speed == 0
    kb.key_down("z")
    kb.key_down(" ")
    p.until_frames(30)
    s = p.ship()
    assert s.bank > 0.9 * F.ONE and s.speed > 0.5 * F.MAX_SPEED, (s.bank, s.speed)
    kb.key_up("z")
    p.until_frames(30)
    s = p.ship()
    assert abs(s.bank) < 0.1 * F.ONE and s.speed == F.MAX_SPEED, (s.bank, s.speed)
    kb.key_up(" ")
    p.until_frames(60)
    assert p.ship().speed < 0.05 * F.MAX_SPEED


@pytest.mark.xdist_group("quick")
def test_tab_smart_bombs(new_game):
    """Tab pressed (not held) is a smart bomb: the host sends BOMB once, the ARM the keys held
    with KEY_BOMB for a frame; Space held through it still thrusts."""
    p, kb = new_game, new_game.m.bbc.keyboard
    assert p.until_frames(5, 30)
    assert p.game().bombs == 3
    tab = (6, 0)
    kb.key_down(" ")
    kb.matrix_down(*tab)
    assert p.until(lambda: p.game().bombs == 2, 3)
    p.until_frames(25)                                      # (held 2 s, then let go: one bomb)
    kb.matrix_up(*tab)
    p.until_frames(2)                                       # (seen let go)
    assert p.game().bombs == 2
    assert p.press("tab", lambda: p.game().bombs == 1, 3)
    p.until_frames(5)
    kb.key_up(" ")
    assert p.game().bombs == 1 and p.ship().speed > 0


@pytest.mark.xdist_group("quick")
def test_the_game_plays_its_music(new_game):
    """A game's first frames ask for flight's piece (its MUSIC line), and the music plays it from
    flight's own bank (7: its waves written to the board), the board sounding on both sides;
    Escape back to the screens between games, the title's again, from the music bank (6)."""
    p = new_game
    hf = p.disc.hframe
    bank = lambda: p.m.host_peek(hf["music_bank"], 1)[0]                    # noqa: E731
    assert p.until_frames(5, 30)
    assert p.m.host_peek(hf["music_piece"], 1)[0] == 1 and p.m.host_peek(hf["music_playing"], 1)[0] == 1
    assert p.m.host_peek(hf["flight_bank"], 1)[0] == 7 and bank() == 7
    rms = lambda xs: (sum(x * x for x in xs) / len(xs) - (sum(xs) / len(xs)) ** 2) ** 0.5                # noqa: E731
    heard = p.m.board_audio()
    assert rms([l for l, _ in heard]) > 30 and rms([r for _, r in heard]) > 30
    p.to_screens()
    p.run(0.2)
    assert p.m.host_peek(hf["music_piece"], 1)[0] == 0 and p.m.host_peek(hf["music_playing"], 1)[0] == 1
    assert bank() == 6


@pytest.mark.xdist_group("quick")
def test_sound_and_music_keys(new_game):
    """1 turns the sound on and off (the MOS's suppression, *FX210: &0262), 2 the music (HFRAME's
    music_on, heard only while the sound is on too), in flight and on the keys screen; each a
    press, not held; kept from game to game."""
    p = new_game
    suppressed = lambda: p.m.host_peek(0x0262, 1)[0]                        # noqa: E731
    music = lambda: p.m.host_peek(p.disc.hframe["music_on"], 1)[0]        # noqa: E731
    assert p.until_frames(3, 30)
    assert suppressed() == 0 and music() == 1
    assert p.press("1", lambda: suppressed() != 0, 3)
    p.until_frames(2)
    assert suppressed() != 0                                               # (held: once)
    assert p.press("2", lambda: music() == 0, 3)
    p.until_frames(2)
    p.to_screens()
    assert p.press("1", lambda: suppressed() == 0, 3)                     # on the keys screen
    p.run(0.2)
    assert p.press("2", lambda: music() == 1, 3)
    p.run(0.2)
    assert suppressed() == 0 and music() == 1


@pytest.mark.xdist_group("quick")
def test_p_pauses(new_game):
    """P pauses the game (issue #15): no frames drawn (the ARM waiting), the music silent (the
    board quiet) and its tick held; P again plays on, the music back."""
    p = new_game
    music = lambda: p.m.host_peek(p.disc.hframe["music_on"], 1)[0]        # noqa: E731
    assert p.until_frames(5, 30) and music() == 1
    assert p.press("p", lambda: music() == 0, 3)
    f0 = p.frames()
    p.run(1.0)
    heard = p.m.board_audio(1.5)[-12000:]   # (the newest 0.25 s: the stream starts with what it had
                                            # buffered, the music from before the pause)
    assert p.frames() == f0 and music() == 0
    rms = lambda xs: (sum(x * x for x in xs) / len(xs) - (sum(xs) / len(xs)) ** 2) ** 0.5                # noqa: E731
    assert rms([l for l, _ in heard]) < 3 and rms([r for _, r in heard]) < 3
    assert p.press("p", lambda: music() == 1, 3)
    assert p.until_frames(5, 10)
    heard = p.m.board_audio(1.5)
    assert rms([l for l, _ in heard]) > 30


def test_tally_screen(tmp_path):
    """Planetoid's tally on the host: level 12's motherships departing as the demo route is flown,
    then the tally; the last frame (250) is its words, numbers and humans (sprites), over the
    HUD, and nothing of the world, pixel for pixel as phgame.objects_ref has it."""
    import json
    from phgame import flight_ref as F
    from phgame import game_ref as GR
    from phgame import motherships_ref as MS
    from phgame import objects_ref as OR
    from phgame.emu import Machine
    from phgame.hwdiscs import fly_aes
    from phgame.live import FLY_START_ALT, GEOMETRY_FILEPATH, demo_keys
    from phgame.radial_ref import Radial, radius
    from phgame.sprites import TALLY_MAN, draw, game_sprites
    doc = json.loads(GEOMETRY_FILEPATH.read_text())
    g = Geometry.load(GEOMETRY_FILEPATH)
    rad = Radial.from_geometry(doc)
    world = GR.world_from(doc, g, rad)
    game = GR.new_game(world)
    GR.start_level(game, world, 12)
    game.phase, game.phase_t, game.left, game.present = GR.DEPART, -200, [0, 0, 0, 0], [0, 0, 0, 0]
    for i in range(0, 24, 3):
        game.humans[i] = GR.LOST                        # 16 humans left
    start = GR.game_from_words(GR.block_words(game))
    s = F.Ship.start(alt=FLY_START_ALT)
    ground, tick = radius(rad, F.hi(s.u)), 0
    for frame in range(250):
        if GR.ship_flies(game):
            for _ in range(2):
                ground = F.tick(s, demo_keys(tick), lambda d: radius(rad, d))
                tick += 1
        GR.game_frame(game, world, s, ground)
    assert game.phase == GR.TALLY and game.tallied == 16 and game.level == 12, (game.phase, game.tallied)
    sprites = game_sprites()
    want_lines = OR.frame_lines(g, rad, F.camera_pose(s), MS.build(doc), game, s, ground)
    on_screen = OR.tally_sprites(game, sprites)
    assert sum(1 for _, _, n in on_screen if n == TALLY_MAN) == 16
    disc_filepath = fly_aes(tmp_path, game=start)
    h = hostbuild.build(GAME_DIRPATH / "host" / "hframe.asm", tmp_path / "h2", "hframe.bin")
    with Machine(disc_filepath) as m:
        m.boot()
        m.shift_break()
        m.bbc.debugger.run_to(h.symbols["finish"] + 8, timeout=600)
        screen = bytes(m.host_peek(0x3000, 0x5000))
        m.bbc.debugger.ensure_running()
        m.settle(1.0)
        f = m.host_peek(0x71, 2)
    assert f[0] | f[1] << 8 == 250
    mem = [0] * 0x10000
    mem[0x3000:0x8000] = list(screen)
    got = {p: c for p, c in mode2_pixels(mem).items() if p[1] >= TEXT_ROWS and c}
    want_px = expected_pixels(want_lines, tmp_path)
    for left, top, n in on_screen:
        draw(want_px, sprites[n], left, top)
    want = {p: c for p, c in want_px.items() if p[1] >= TEXT_ROWS and c}
    assert got == want
    art = {c for _, _, n in on_screen for row in sprites[n].px for c in row if c not in (0, 8)}
    assert art <= set(got.values())                     # (every colour of the art: drawn)
    assert GR.TERRAIN not in got.values()               # (no terrain)


def test_bullet(tmp_path):
    """A raider's bullet on the host: one hanging 0.15 R ahead of where the demo route takes the
    ship by the last frame (250), another beyond the planetoid; the last frame pixel for pixel as
    phgame.objects_ref has it: the first drawn (Planetoid's 2 x 2 imgKugel, white), the second
    hidden by the terrain."""
    import json
    from phgame import flight_ref as F
    from phgame import game_ref as GR
    from phgame import motherships_ref as MS
    from phgame import objects_ref as OR
    from phgame.emu import Machine
    from phgame.hwdiscs import fly_aes
    from phgame.live import FLY_START_ALT, GEOMETRY_FILEPATH, demo_keys
    from phgame.radial_ref import Radial, radius
    from phgame.sprites import BULLET_SPRITE, draw, game_sprites, reticle_sprite, ship_sprite
    doc = json.loads(GEOMETRY_FILEPATH.read_text())
    g = Geometry.load(GEOMETRY_FILEPATH)
    rad = Radial.from_geometry(doc)
    world = GR.world_from(doc, g, rad)

    def fly(game):
        s = F.Ship.start(alt=FLY_START_ALT)
        ground, tick = radius(rad, F.hi(s.u)), 0
        for frame in range(250):
            if GR.ship_flies(game):
                for _ in range(2):
                    ground = F.tick(s, demo_keys(tick), lambda d: radius(rad, d))
                    tick += 1
            GR.game_frame(game, world, s, ground)
        return s, ground
    s, _ = fly(GR.new_game(world))                      # where the ship will be
    u, h = F.hi(s.u), F.hi(s.h)
    ahead = [(c * (s.alt >> 4) >> 14) + (k * round(0.15 * GR.S) >> 14) for c, k in zip(u, h)]
    from test_objects import far_side
    beyond = far_side(F.camera_pose(s), s, 0.3)         # in line with the ground ahead of the ship
    start = GR.new_game(world)
    start.shots = [[c * 16 for c in ahead] + [0, 0, 0, 255], [c * 16 for c in beyond] + [0, 0, 0, 255]]
    game = GR.game_from_words(GR.block_words(start))
    s, ground = fly(game)
    assert GR.flying(game)
    assert [b[6] for b in game.shots] == [5, 5]
    pose = F.camera_pose(s)
    boxes = OR.Boxes(g, pose)
    want_lines = OR.frame_lines(g, rad, pose, MS.build(doc), game, s, ground, boxes)
    sprites = game_sprites()
    ship = ship_sprite(g, s, pose, sprites) if game.shown else None
    on_screen = OR.frame_sprites(g, rad, pose, world.humans, game, sprites, ship, OR.ship_depth(pose, s), boxes=boxes)
    reticle = reticle_sprite(g, s, pose, sprites) if GR.flying(game) else None
    on_screen += [reticle] if reticle else []
    on_screen += OR.shrapnel_sprites(g, pose, game, sprites, len(on_screen))
    on_screen += OR.popup_sprites(g, pose, game, sprites, len(on_screen))
    assert sum(1 for _, _, n in on_screen if n == BULLET_SPRITE) == 1
    assert sum(1 for c in OR.object_candidates(g, pose, game, sprites, OR.ship_depth(pose, s))
               if c[1][2] == BULLET_SPRITE) == 2                      # (the other on the screen, but hidden)
    disc_filepath = fly_aes(tmp_path, game=start)
    h2 = hostbuild.build(GAME_DIRPATH / "host" / "hframe.asm", tmp_path / "h2", "hframe.bin")
    with Machine(disc_filepath) as m:
        m.boot()
        m.shift_break()
        m.bbc.debugger.run_to(h2.symbols["finish"] + 8, timeout=600)
        screen = bytes(m.host_peek(0x3000, 0x5000))
        m.bbc.debugger.ensure_running()
        m.settle(1.0)
        f = m.host_peek(0x71, 2)
    assert f[0] | f[1] << 8 == 250
    mem = [0] * 0x10000
    mem[0x3000:0x8000] = list(screen)
    got = {p: c for p, c in mode2_pixels(mem).items() if p[1] >= TEXT_ROWS and c}
    want_px = expected_pixels(want_lines, tmp_path)
    for left, top, n in on_screen:
        draw(want_px, sprites[n], left, top)
    want = {p: c for p, c in want_px.items() if p[1] >= TEXT_ROWS and c}
    assert got == want
    left, top, _ = next(sp for sp in on_screen if sp[2] == BULLET_SPRITE)
    assert all(got.get((left + i, top + j)) == 7 for i in range(2) for j in range(2))


def test_foes_drawn(tmp_path):
    """Planetoid's bomber and pod on the host: each placed to fly to just ahead of where the demo
    route takes the ship by the last frame (250); the last frame pixel for pixel as
    phgame.objects_ref has it: both drawn, upright, in their size steps, the bomber in the
    rotating colours (logical 9-11) and magenta, the pod red and the flashing colour (12)."""
    import json
    import math
    from phgame import flight_ref as F
    from phgame import game_ref as GR
    from phgame import humans_ref as HR
    from phgame import motherships_ref as MS
    from phgame import objects_ref as OR
    from phgame import sprites as SP
    from phgame.emu import Machine
    from phgame.hwdiscs import fly_aes
    from phgame.live import FLY_START_ALT, GEOMETRY_FILEPATH, demo_keys
    from phgame.radial_ref import Radial, radius
    from phgame.sprites import draw, game_sprites, reticle_sprite, ship_sprite
    doc = json.loads(GEOMETRY_FILEPATH.read_text())
    g = Geometry.load(GEOMETRY_FILEPATH)
    rad = Radial.from_geometry(doc)
    world = GR.world_from(doc, g, rad)

    sprites = game_sprites()
    hz = HR.horizon(rad, world.humans)

    def fly(game, see=False):
        s = F.Ship.start(alt=FLY_START_ALT)
        ground, tick = radius(rad, F.hi(s.u)), 0
        for frame in range(250):
            if GR.ship_flies(game):
                for _ in range(2):
                    ground = F.tick(s, demo_keys(tick), lambda d: radius(rad, d))
                    tick += 1
            GR.game_frame(game, world, s, ground)
            if see:                                     # (as the ARM: a bomber drawn lays mines)
                pose = F.camera_pose(s)
                OR.frame_sprites(g, rad, pose, world.humans, game, sprites, None, OR.ship_depth(pose, s), hz)
        return s, ground
    s, _ = fly(GR.new_game(world))                      # where the ship will be
    u, h = [c / (1 << 28) for c in s.u], [c / (1 << 28) for c in s.h]
    side = [h[1] * u[2] - h[2] * u[1], h[2] * u[0] - h[0] * u[2], h[0] * u[1] - h[1] * u[0]]
    start = GR.new_game(world)
    plan = GR.plan_of(world, 1)
    for k, (kind, step, lateral) in enumerate(((GR.BOMBER, plan.bomb_step, -0.06), (GR.POD, plan.pod_step, 0.06))):
        t = [uc + 0.13 * hc + lateral * sc for uc, hc, sc in zip(u, h, side)]   # (where it is to be)
        n = math.sqrt(sum(c * c for c in t))
        t = [c / n for c in t]
        a = 250 * math.asin(step[1] / (1 << 14))        # flown back along a heading across it
        d = [tc * math.cos(a) - sc * math.sin(a) for tc, sc in zip(t, side)]
        hd = [tc * math.sin(a) + sc * math.cos(a) for tc, sc in zip(t, side)]
        alt = s.alt - round(0.02 * GR.A16)
        start.foes[k][:] = [kind, *(round(c * (1 << 14)) for c in d), *(round(c * (1 << 14)) for c in hd),
                            alt, alt, 0, 0, 0, 0, 0, 0]
    game = GR.game_from_words(GR.block_words(start))
    s, ground = fly(game, see=True)
    assert GR.flying(game)
    pose = F.camera_pose(s)
    boxes = OR.Boxes(g, pose)
    want_lines = OR.frame_lines(g, rad, pose, MS.build(doc), game, s, ground, boxes)
    ship = ship_sprite(g, s, pose, sprites) if game.shown else None
    on_screen = OR.frame_sprites(g, rad, pose, world.humans, game, sprites, ship, OR.ship_depth(pose, s), boxes=boxes)
    reticle = reticle_sprite(g, s, pose, sprites) if GR.flying(game) else None
    on_screen += [reticle] if reticle else []
    on_screen += OR.shrapnel_sprites(g, pose, game, sprites, len(on_screen))
    on_screen += OR.popup_sprites(g, pose, game, sprites, len(on_screen))
    foes = [sp for sp in on_screen if SP.foe_of(sp[2])]
    assert sorted(SP.foe_of(n)[0] for _, _, n in foes) == [1, 2], on_screen
    disc_filepath = fly_aes(tmp_path, game=start)
    h2 = hostbuild.build(GAME_DIRPATH / "host" / "hframe.asm", tmp_path / "h2", "hframe.bin")
    with Machine(disc_filepath) as m:
        m.boot()
        m.shift_break()
        m.bbc.debugger.run_to(h2.symbols["finish"] + 8, timeout=600)
        screen = bytes(m.host_peek(0x3000, 0x5000))
        m.bbc.debugger.ensure_running()
        m.settle(1.0)
        f = m.host_peek(0x71, 2)
    assert f[0] | f[1] << 8 == 250
    mem = [0] * 0x10000
    mem[0x3000:0x8000] = list(screen)
    got = {p: c for p, c in mode2_pixels(mem).items() if p[1] >= TEXT_ROWS and c}
    want_px = expected_pixels(want_lines, tmp_path)
    for left, top, n in on_screen:
        draw(want_px, sprites[n], left, top)
    want = {p: c for p, c in want_px.items() if p[1] >= TEXT_ROWS and c}
    assert got == want
    for left, top, n in foes:
        sp = sprites[n]
        drawn = {got.get((left + i, top + j)) for j in range(sp.h) for i in range(sp.w) if sp.px[j][i]}
        drawn = {got[(left + i, top + j)] for j in range(sp.h) for i in range(sp.w) if sp.px[j][i]}
        assert drawn == {c for row in sp.px for c in row if c}, (n, drawn)


def planet_lost_frame(tmp_path, start, ship, colours: set):
    """The demo route flown from ``start`` (the game) and ``ship`` (its flight), 250 frames, on the
    host: the last frame pixel for pixel as the reference has it (objects_ref: the frame's lines,
    with the debris, and its sprites, with the battle's words); -> the reference's lines."""
    import json
    from phgame import debris_ref as DR
    from phgame import flight_ref as F
    from phgame import game_ref as GR
    from phgame import motherships_ref as MS
    from phgame import objects_ref as OR
    from phgame.emu import Machine
    from phgame.hwdiscs import fly_aes
    from phgame.live import GEOMETRY_FILEPATH, demo_keys
    from phgame.radial_ref import Radial, radius
    from phgame.sprites import draw, game_sprites, reticle_sprite, ship_sprite
    doc = json.loads(GEOMETRY_FILEPATH.read_text())
    g = Geometry.load(GEOMETRY_FILEPATH)
    rad = Radial.from_geometry(doc)
    world = GR.world_from(doc, g, rad)
    game = GR.game_from_words(GR.block_words(start))
    s = F.ship_from_words(F.block_words(ship))
    ground, tick = radius(rad, F.hi(s.u)), 0
    for frame in range(250):
        if GR.ship_flies(game):
            for _ in range(2):
                ground = F.tick(s, demo_keys(tick), lambda d: radius(rad, d))
                tick += 1
        GR.game_frame(game, world, s, ground)
    pose = F.camera_pose(s)
    boxes = OR.Boxes(g, pose)
    want_lines = OR.frame_lines(g, rad, pose, MS.build(doc), game, s, ground, boxes, segs=DR.segments(g))
    sprites = game_sprites()
    shown = ship_sprite(g, s, pose, sprites) if game.shown else None
    on_screen = OR.frame_sprites(g, rad, pose, world.humans, game, sprites, shown, OR.ship_depth(pose, s),
                                 boxes=boxes)
    reticle = reticle_sprite(g, s, pose, sprites) if GR.flying(game) else None
    on_screen += [reticle] if reticle else []
    on_screen += OR.shrapnel_sprites(g, pose, game, sprites, len(on_screen))
    on_screen += OR.popup_sprites(g, pose, game, sprites, len(on_screen))
    on_screen += OR.text_sprites(game, s, len(on_screen))
    disc_filepath = fly_aes(tmp_path, game=start, ship=ship)
    h2 = hostbuild.build(GAME_DIRPATH / "host" / "hframe.asm", tmp_path / "h2", "hframe.bin")
    with Machine(disc_filepath) as m:
        m.boot()
        m.shift_break()
        m.bbc.debugger.run_to(h2.symbols["finish"] + 8, timeout=600)
        screen = bytes(m.host_peek(0x3000, 0x5000))
        m.bbc.debugger.ensure_running()
        m.settle(1.0)
        f, t = m.host_peek(0x71, 2), m.host_peek(h2.symbols["t1"], 2)
    drawn, cs = f[0] | f[1] << 8, t[0] | t[1] << 8
    print(f"\nthe planet lost (phase {game.phase}): 250 frames in {cs} cs: {drawn / cs * 100:.2f} fps; last frame "
          f"{len(want_lines)} lines")
    assert drawn == 250
    mem = [0] * 0x10000
    mem[0x3000:0x8000] = list(screen)
    got = {p: c for p, c in mode2_pixels(mem).items() if p[1] >= TEXT_ROWS and c}
    want_px = expected_pixels(want_lines, tmp_path)
    for left, top, n in on_screen:
        draw(want_px, sprites[n], left, top)
    want = {p: c for p, c in want_px.items() if p[1] >= TEXT_ROWS and c}
    assert got == want
    assert colours <= set(got.values()), set(got.values())
    return game, want_lines, on_screen


def test_the_beams_drawn(tmp_path):
    """The motherships' great beams on the host: level 2's two motherships warped ahead of where the
    demo route takes the ship by the last frame (250), firing (the camera tilted up to them):
    their four turning lines each, cyan (the red planetoid's complement), pixel for pixel."""
    import math
    from phgame import debris_ref as DR
    from phgame import flight_ref as F
    from phgame import game_ref as GR
    from phgame.live import FLY_START_ALT, demo_keys
    from test_planet_lost import geometry
    from test_game import world
    rad, w = world()
    s = F.Ship.start(alt=FLY_START_ALT)                 # where the ship will be
    game = GR.new_game(w)
    from phgame.radial_ref import radius
    tick = 0
    for frame in range(250):
        for _ in range(2):
            F.tick(s, demo_keys(tick), lambda d: radius(rad, d))
            tick += 1
    start = GR.new_game(w)
    GR.start_level(start, w, 2)
    for i in range(GR.NHUMANS):
        start.humans[i] = GR.LOST
    start.phase, start.phase_t, start.present = GR.BEAMS, 40 - 250, [1, 1, 0, 0]
    h, side, u = GR.ship_axes(s)
    for m, b in ((0, -0.175), (1, 0.175)):
        v = [uc * math.cos(0.5) + hc * math.sin(0.5) + sc * b for uc, hc, sc in zip(u, h, side)]
        n = math.sqrt(sum(c * c for c in v))
        GR.place_ship(start, m, tuple(round(c / n * (1 << 14)) for c in v))
        start.foot[m] = w.radius(start.ms_d[m])
    game, lines, _ = planet_lost_frame(tmp_path, start, F.Ship.start(alt=FLY_START_ALT), {6})
    assert game.phase == GR.BEAMS and game.phase_t == 40
    colour, beams = DR.beam_lines(geometry(), F.camera_pose(F.Ship.start()), game)
    assert colour == GR.CYAN and (255, GR.CYAN, 0, 0) in lines


def test_the_ring_drawn(tmp_path):
    """The debris ring on the host: the battle in space, the ship flying the demo route at 2.2 R
    (near the shell's top),
    the debris settled (250 frames after the break-up) and turning, in the planetoid's colour; the
    altimeter's space scale (the shell's); DESTROY THE MOTHERSHIPS; pixel for pixel."""
    from phgame import flight_ref as F
    from phgame import game_ref as GR
    from test_game import world
    rad, w = world()
    start = GR.new_game(w)
    GR.start_level(start, w, 2)
    for i in range(GR.NHUMANS):
        start.humans[i] = GR.LOST
    start.phase, start.phase_t, start.gone, start.debris = GR.SPACE, 20 - 250, 1, 1
    start.present, start.hp = [1, 0, 0, 0], [GR.SPACE_HP, 0, 0, 0]
    start.left = [0, 0, 0, 0]        # (no escorts: seen on the ARM they shoot; the reference here sees none)
    ship = F.Ship.start(alt=2.2)
    ship.space, ship.cam_clear = 1, ship.alt - GR.A16
    game, lines, sprites = planet_lost_frame(tmp_path, start, ship, {12, GR.TERRAIN})
    assert game.phase == GR.SPACE and game.debris == 251
    marker = lines.index((255, GR.TERRAIN, 0, 0))
    assert sum(1 for l in lines[marker:] if l[0] < 253) >= 10
    from phgame.sprites import TEXT_FIRST
    assert {TEXT_FIRST, TEXT_FIRST + 1} <= {n for _, _, n in sprites}


@pytest.mark.xdist_group("quick")
def test_the_quick_key_loses_the_planet(new_game):
    """On the quick disc, H pressed while Z and X are held (the motherships attacking) loses every
    human: the beams (the music hushed while the motherships hold, issue #18: faded out, the
    board silent; then the battle's as they fire), then the break-up and the battle in space."""
    from phgame import game_ref as GR
    p, kb = new_game, new_game.m.bbc.keyboard
    assert p.until(lambda: p.frames() > GR.WARP_FRAMES + 5, 120)
    assert p.game().phase == GR.ATTACK
    kb.key_down("z")
    kb.key_down("x")
    p.until_frames(3)
    kb.key_down("h")
    p.until_frames(5)
    for k in "zxh":
        kb.key_up(k)
    g = p.game()
    assert g.phase == GR.BEAMS and all(h == GR.LOST for h in g.humans) and g.hud == 1, (g.phase, g.hud)
    hf = p.disc.hframe
    piece = lambda: p.m.host_peek(hf["music_piece"], 1)[0]                  # noqa: E731
    assert p.until(lambda: p.game().phase_t >= 15, 30)                       # (1.2 s: faded)
    assert piece() == GR.MUSIC_HUSH
    heard = p.m.board_audio(1.5)[-12000:]           # (the newest 0.25 s: the stream starts with what
    assert p.game().phase == GR.BEAMS and p.game().phase_t <= GR.CLOSE_IN, p.game().phase_t   # (held)
    rms = lambda xs: (sum(x * x for x in xs) / len(xs) - (sum(xs) / len(xs)) ** 2) ** 0.5                # noqa: E731   it had
    assert rms([l for l, _ in heard]) < 3 and rms([r for _, r in heard]) < 3, (rms([l for l, _ in heard]),)  # buffered)
    assert p.until(lambda: p.game().phase_t > GR.CLOSE_IN + 2, 30)
    assert piece() == GR.MUSIC_BATTLE
    p.until_frames(GR.BEAM_FRAMES + GR.SHATTER_FRAMES + 5, 120)
    g = p.game()
    assert g.phase == GR.SPACE and g.gone and g.left[0] >= 3, (g.phase, g.left)
