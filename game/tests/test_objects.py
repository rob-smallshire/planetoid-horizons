"""The frame's sprites with the game playing (phgame.objects_ref): the humans on the ground,
the raiders and their captives, the bullets, far to near, and which raiders were seen; the
ARM's (humans.s object_sprites) against the reference, bit for bit."""

import json
import math
import os
import struct
from pathlib import Path

import pytest

from phgame import flight_ref as F
from phgame import game_ref as GR
from phgame import humans_ref as HR
from phgame import objects_ref as OR
from phgame.live import demo_keys
from phgame.radial_ref import Radial, blob_words, radius
from phgame.render_ref import Geometry
from phgame.sprites import game_sprites

GAME_DIRPATH = Path(__file__).resolve().parents[1]
GEOMETRY_FILEPATH = GAME_DIRPATH / "data" / "planetoid-1.geometry.json"


def played(frames: int, every: int, alt: float = 1.2, dive_every: int = 0, rescue_at: int = -1, level: int = 6,
           fire: bool = False):
    """The demo route flown (diving into the terrain for 100 frames in every dive_every, if
    any; at frame rescue_at, a human dropped just beneath the ship, for the tractor beam) and
    the game played from the start of a level (6: three motherships, the raiders at the
    prototype's speeds; with ``fire``, every raider taken as seen, so that they shoot):
    (pose, ship, ground, game) every ``every`` frames."""
    doc = json.loads(GEOMETRY_FILEPATH.read_text())
    g = Geometry.load(GEOMETRY_FILEPATH)
    rad = Radial.from_geometry(doc)
    w = GR.world_from(doc, g, rad)
    game = GR.new_game(w)
    GR.start_level(game, w, level)
    s = F.Ship.start(alt=alt)
    ground = radius(rad, F.hi(s.u))
    out = []
    tick = 0
    keys = 0
    for f in range(frames):
        if GR.ship_flies(game):
            for k in range(2):
                keys = demo_keys(tick) | (GR.KEY_FIRE if f % 50 < 30 else 0) | (GR.KEY_HUD if f % 300 == 150 else 0)
                if dive_every and f % dive_every >= dive_every - 100:
                    keys = F.KEY_DOWN | F.KEY_THRUST
                ground = F.tick(s, keys, lambda d: radius(rad, d))
                tick += 1
        if f == rescue_at:
            game.humans[7] = GR.FALLING
            game.hd[7] = F.hi(s.u)
            game.hr[7] = game.hdrop[7] = s.alt - round(0.08 * GR.A16)
        if fire:
            game.seen = [1] * GR.NSEEN
        GR.game_frame(game, w, s, ground, keys)
        if f % every == every - 1:
            out.append((F.camera_pose(s), F.ship_from_words(F.block_words(s)), ground,
                        GR.game_from_words(GR.block_words(game))))
    return g, rad, w, out


def test_raiders_are_drawn():
    g, rad, w, frames = played(1500, 10)
    sprites = game_sprites()
    hz = HR.horizon(rad, w.humans)
    raiders = sum(1 for pose, s, ground, game in frames
                  for sp in OR.frame_sprites(g, rad, pose, w.humans, game, sprites, None, OR.ship_depth(pose, s), hz)
                  if sp[2] >= OR.RAIDER_FIRST)
    assert raiders > 5


def staged_brackets(frames: list, n: int = 6) -> list:
    """n frames (of played's, the ship flying) each with raider 0 on the beam (0.1-0.45 R along
    it, in reach), raider 1 just behind the ship and raider 2 0.3 R ahead and 0.09 R up (in reach, high
    on the screen, out of the brackets' band), the others gone: the range brackets, for sure."""
    import math
    out = []
    for pose, s, ground, game in [fr for fr in frames if GR.flying(fr[3])][:n]:
        gm = GR.game_from_words(GR.block_words(game))
        for r in gm.raiders[3:]:
            r.state = GR.FREE
        u, h = F.hi(s.u), F.hi(s.h)
        cos14, sin14 = GR.beam_tilt(s)
        beam = [(hc * cos14 + uc * sin14) / (1 << 28) for uc, hc in zip(u, h)]
        at = [c / GR.S for c in GR.ship_point(s)]
        for k, (t, way) in enumerate(((0.1 + 0.07 * len(out), beam), (-0.04, [c / (1 << 14) for c in h]),
                                      (0.3, [(hc + 0.3 * uc) / (1 << 14) for hc, uc in zip(h, u)]))):
            p = [a + t * b for a, b in zip(at, way)]
            m = math.sqrt(sum(c * c for c in p))
            r = gm.raiders[k]
            r.state, r.d, r.alt = GR.PATROL, tuple(round(c / m * (1 << 14)) for c in p), round(m * GR.A16)
            r.ground = 0
        out.append((pose, s, ground, gm))
    return out


def test_the_range_brackets():
    """Brackets (issues #7, #9) only about raiders centred in the middle third across and in a third
    of the height about the aim (objects_ref.BRACKET_X, BRACKET_Y): green within the beam's reach,
    yellow (dotted, 12 lines) behind the ship; beyond its reach, none (no red); none high on the
    screen."""
    import math
    g, rad, w, frames = played(400, 40)
    sprites = game_sprites()
    staged = staged_brackets(frames[2:], 4)
    assert len(staged) == 4
    for pose, s, ground, game in staged:
        OR.set_top(g, game)
        boxes = OR.Boxes(g, pose)
        shown = OR.visible_raiders(g, rad, pose, game, sprites, OR.ship_depth(pose, s), boxes)
        assert len(shown) == 3 and min(top for _, top, _, _ in shown) < OR.BRACKET_Y[0] - 8, shown
        groups = dict(OR.bracket_lines(g, rad, pose, game, s, sprites, boxes))
        assert set(groups) == {OR.BRACKET_GREEN, OR.BRACKET_YELLOW}
        assert len(groups[OR.BRACKET_GREEN]) == 8 and len(groups[OR.BRACKET_YELLOW]) == 12, groups
        far = GR.game_from_words(GR.block_words(game))       # raider 0 beyond reach: none
        u, h = F.hi(s.u), F.hi(s.h)
        cos14, sin14 = GR.beam_tilt(s)
        p = [a / GR.S + 0.7 * (hc * cos14 + uc * sin14) / (1 << 28) for a, uc, hc in zip(GR.ship_point(s), u, h)]
        m = math.sqrt(sum(c * c for c in p))
        far.raiders[0].d, far.raiders[0].alt = tuple(round(c / m * (1 << 14)) for c in p), round(m * GR.A16)
        groups = dict(OR.bracket_lines(g, rad, pose, far, s, sprites, boxes))
        assert groups[OR.BRACKET_GREEN] == [] and len(groups[OR.BRACKET_YELLOW]) == 12
        foes = GR.game_from_words(GR.block_words(far))      # a bomber in reach (issue #8): bracketed;
        for kind, t in ((GR.BOMBER, 0.25), (GR.SWARMER, 0.35)):     # a swarmer: not
            q = [a / GR.S + t * (hc * cos14 + uc * sin14) / (1 << 28) for a, uc, hc in zip(GR.ship_point(s), u, h)]
            m = math.sqrt(sum(c * c for c in q))
            GR.launch_foe(foes, kind, tuple(round(c / m * (1 << 14)) for c in q), round(m * GR.A16))
        kinds = {HR.SP.foe_of(n)[0] for _, _, n in OR.frame_sprites(g, rad, pose, w.humans, foes, sprites, None,
                                                                   OR.ship_depth(pose, s), None, boxes)
                 if HR.SP.foe_of(n)}
        assert kinds == {GR.BOMBER, GR.SWARMER}, kinds
        groups = dict(OR.bracket_lines(g, rad, pose, foes, s, sprites, boxes))
        assert len(groups[OR.BRACKET_GREEN]) == 8 and len(groups[OR.BRACKET_YELLOW]) == 12


def far_side(pose: dict, s, ahead: float = 0.0) -> tuple:
    """The point 1.1 R from the centre where the line of sight to the planetoid's 1 R sphere
    beneath the ship (or ``ahead`` rad ahead of it) comes out of the far side."""
    import math
    e = [c / GR.S for c in pose["eye"]]
    f = [(u * math.cos(ahead) + h * math.sin(ahead)) / (1 << 28) - a for u, h, a in zip(s.u, s.h, e)]
    n = math.sqrt(sum(c * c for c in f))
    f = [c / n for c in f]
    b = sum(a * c for a, c in zip(e, f))
    t = -b + math.sqrt(b * b - (sum(a * a for a in e) - 1.1 ** 2))
    return tuple(round((a + c * t) * GR.S) for a, c in zip(e, f))


@pytest.mark.emulator
@pytest.mark.skipif(not os.environ.get("BEEBIUM_AES_SERVER"), reason="BEEBIUM_AES_SERVER not set")
def test_arm_matches_the_reference(tmp_path, capsys):
    from phgame import sprites as SP
    from phgame.armbuild import build
    from phgame.armgeom import CTX, Layout, context, geometry_blob
    from phgame.armtime import ArmBench
    from phgame.emu import Machine
    g, rad, w, frames = played(1000, 2, dive_every=700, rescue_at=100, fire=True)
    frames += staged_brackets(frames)
    frames += played(900, 30, level=14)[3]               # (more raiders and foes)
    sprites = game_sprites()
    hz = HR.horizon(rad, w.humans)
    from phgame import motherships_ref as MS
    ships = MS.build(json.loads(GEOMETRY_FILEPATH.read_text()))
    arm = GAME_DIRPATH / "arm"
    SP.write_asm_tables(tmp_path)
    HR.write_asm_tables(tmp_path, w.humans, rad)
    GR.write_asm_tables(tmp_path, w)
    MS.write_asm_tables(tmp_path, ships)
    from phgame import hud_ref as HUD
    HUD.write_asm_tables(tmp_path, HUD.ms_centres(ships))
    b = build([arm / "bench" / "objects.s", arm / "render.s", arm / "radial.s", arm / "humans.s", arm / "sprite.s",
               arm / "game.s", arm / "motherships.s", arm / "hud.s", arm / "qsmul.s", arm / "udiv.s"], tmp_path,
              "objects", 0x20000, include_dirpaths=[tmp_path])
    lay = Layout()
    places = lay.place(g)
    blob_address, list_address, game_address, flight_address = 0x300000, 0x2F0000, 0x2E0000, 0x2D0000
    blob = blob_words(rad)
    drawn = worst = effects = terrain_differs = popups = shrapnel = reticles = brackets = names = 0
    bullets = hidden_bullets = seen = foes_seen = mines = 0
    steps, leaning = set(), 0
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
        bench.poke(b.symbols["ms_geom"], struct.pack("<i", game_address + GR.BLOCK["MSGEOM"]))   # (drifting)
        for stamp, (pose, s, ground, game) in enumerate(frames, 1):
            keep = bench.peek(lay.ctx + CTX["PEYE"], 16)
            ctx = bytearray(context(g, pose, stamp, places))
            ctx[CTX["PEYE"]:CTX["PEYE"] + 16] = keep
            ctx[CTX["TOP"]:CTX["TOP"] + 4] = struct.pack("<i", HUD.TOP_Y16 if game.hud else 0)
            bench.poke(lay.ctx, bytes(ctx))
            OR.set_top(g, game)
            if stamp % 5 == 0 and game.shots[1][6] == 0:  # a bullet beyond the planetoid, ahead: hidden
                game.shots[1][:] = [c * 16 for c in far_side(pose, s)] + [0, 0, 0, 5]
            if stamp % 3 == 0:                            # a swarmer and a baiter ahead, near and far
                for k, kind in ((14, GR.SWARMER), (15, GR.BAITER)):
                    a = 0.05 + 0.1 * ((stamp // 3 + k) % 4)
                    u, h = F.hi(s.u), F.hi(s.h)
                    d = [uc * math.cos(a) + hc * math.sin(a) for uc, hc in zip(u, h)]
                    game.foes[k][:] = [kind, *(round(c) for c in d), *h, s.alt - 2000, 0, 0, 0, 0, 0, 0, 0]
            words = GR.block_words(game)
            bench.poke(game_address, struct.pack(f"<{len(words)}i", *words))
            fw = F.block_words(s, ground=ground)
            fw[F.BLOCK["VIEW"] // 4] = F.view_step(s)       # (camera_pose's, which live.s runs first)
            bench.poke(flight_address, struct.pack(f"<{len(fw)}i", *fw))
            bench.run(b, "render_entry", "render_done", timeout=120, r10=lay.ctx, r11=lay.squares, r13=lay.stack_top)
            (n_terrain,) = struct.unpack("<i", bench.peek(places["lines"], 4))
            bench.run(b, "ms_entry", "ms_done", timeout=60, r10=lay.ctx, r11=lay.squares, r13=lay.stack_top)
            bench.poke(list_address, bytes(4))
            regs = dict(r9=list_address, r10=lay.ctx, r11=lay.squares, r12=blob_address, r13=lay.stack_top)
            bench.run(b, "humans_entry", "humans_done", timeout=60, **regs)
            t2 = bench.run(b, "objects_entry", "objects_done", timeout=60, r8=game_address, r7=flight_address, **regs)
            t3 = bench.run(b, "effects_entry", "effects_done", timeout=60, r8=game_address, r7=flight_address, **regs)
            if game.shown:
                bench.run(b, "ship_entry", "ship_done", timeout=60, **{**regs, "r12": flight_address})
            if GR.flying(game):
                bench.run(b, "reticle_entry", "reticle_done", timeout=60, **{**regs, "r12": flight_address})
            bench.run(b, "popups_entry", "popups_done", timeout=60, r8=game_address, **regs)
            if game.hud:
                bench.run(b, "hud_entry", "hud_done", timeout=60, r8=game_address, r7=flight_address, **regs)
            bench.run(b, "palette_entry", "palette_done", timeout=60, r8=game_address, **regs)
            (n,) = struct.unpack("<i", bench.peek(list_address, 4))
            got = [struct.unpack_from("<5i", bench.peek(list_address + 4 + 20 * k, 20)) for k in range(n)]
            boxes = OR.Boxes(g, pose)
            ship = SP.ship_sprite(g, s, pose, sprites) if game.shown else None
            listed = OR.frame_sprites(g, rad, pose, w.humans, game, sprites, ship, OR.ship_depth(pose, s), hz, boxes)
            reticle = SP.reticle_sprite(g, s, pose, sprites) if GR.flying(game) else None
            listed += [reticle] if reticle else []
            reticles += reticle is not None
            listed += OR.shrapnel_sprites(g, pose, game, sprites, len(listed))
            shrapnel += sum(1 for _, _, k in listed if k == SP.SHRAP_SPRITE)
            listed += OR.popup_sprites(g, pose, game, sprites, len(listed))
            popups += sum(1 for _, _, k in listed if SP.POPUP_FIRST <= k < SP.SHRAP_SPRITE)
            want = [(left, top, k, sprites[k].w, sprites[k].h) for left, top, k in listed]
            assert got == want, (stamp, got, want)
            got_seen = list(struct.unpack(f"<{GR.NSEEN}i", bench.peek(game_address + GR.BLOCK["SEEN"],
                                                                         4 * GR.NSEEN)))
            assert got_seen == game.seen, (stamp, got_seen, game.seen)        # (frame_sprites sets them)
            seen += sum(game.seen[:GR.MAX_RAIDERS])
            foes_seen += sum(game.seen[GR.MAX_RAIDERS:])
            steps |= {SP.foe_of(k) for _, _, k in listed if SP.foe_of(k)}
            leaning += sum(1 for _, _, k in listed if k > SP.BOMBER_FIRST and SP.foe_of(k)
                           and (k - SP.BOMBER_FIRST - 1) % 5 != 2)
            if any(m[3] for m in game.mines):           # (the mines drawn: as bullets, the bullets left out)
                alone = GR.game_from_words(GR.block_words(game))
                alone.shots = [[0] * GR.SHOT_WORDS for _ in range(GR.MAX_SHOTS)]
                mines += sum(1 for _, _, k in OR.frame_sprites(g, rad, pose, w.humans, alone, sprites, None,
                                                               OR.ship_depth(pose, s), hz, boxes)
                             if k == SP.BULLET_SPRITE)
            bullets += sum(1 for _, _, k in listed if k == SP.BULLET_SPRITE)
            hidden_bullets += sum(1 for c in OR.object_candidates(g, pose, game, sprites, OR.ship_depth(pose, s))
                                  if c[1][2] == SP.BULLET_SPRITE) - sum(1 for _, _, k in listed if k == SP.BULLET_SPRITE)
            (n,) = struct.unpack("<i", bench.peek(places["lines"], 4))
            raw = bench.peek(places["lines"] + 4, 4 * n)
            got_lines = [tuple(raw[4 * i:4 * i + 4]) for i in range(n)]
            want_lines = OR.frame_lines(g, rad, pose, ships, game, s, ground, boxes, cap=None)
            terrain = render_frame(g, pose)
            named = len(HUD.name_items(game)) + 1 if game.hud and HUD.name_items(game) else 0
            if named and n_terrain + len(want_lines) - len(terrain) > 254:     # the level's name: only if
                at = len(want_lines) - len(OR.tail_lines(game)) - named       # room with the ARM's terrain
                want_lines = want_lines[:at] + want_lines[at + named:]
            elif named:
                names += 1
            g.top = 0
            # the lines after the terrain's (the terrain's own are test_arm_render's; on a few
            # poses the ARM's terrain differs: see docs/runtime/toolchain.md)
            # (cut to the frame's cap as the ARM cuts its own, from its own terrain: fit)
            tail = OR.tail_lines(game)
            whole = got_lines[:n_terrain] + want_lines[len(terrain):]
            want_lines = terrain + OR.fit(whole[:len(whole) - len(tail)], tail, 254)[n_terrain:]
            assert got_lines[n_terrain:] == want_lines[len(terrain):], (stamp, [(i, a, b) for i, (a, b) in enumerate(zip(got_lines[n_terrain:], want_lines[len(terrain):])) if a != b][:6], len(got_lines) - n_terrain, len(want_lines) - len(terrain))
            terrain_differs += got_lines[:n_terrain] != terrain
            drawn += sum(1 for x in got if OR.RAIDER_FIRST <= x[2] < SP.POPUP_FIRST)
            effects += sum(1 for x in want_lines if x[0] == 255 and x[1] != 3 and x[1] != 2)
            brackets += sum(len(lines) for _, lines in OR.bracket_lines(g, rad, pose, game, s, sprites, boxes)) // 8
            worst = max(worst, t2.ticks + t3.ticks)
        bench.close()
    with capsys.disabled():
        print(f"\nobjects on the ARM: {len(frames)} frames, {drawn} raiders drawn, {effects} effect groups; "
              f"at most {worst * 50e-6:.2f} ms a frame; terrain differs on {terrain_differs} frames; "
              f"{names} level names, {popups} score popups, {shrapnel} blocks of shrapnel, {reticles} reticles, about {brackets} brackets drawn; "
              f"{bullets} bullets drawn, {hidden_bullets} hidden; {seen} raiders seen; {foes_seen} foes seen, "
              f"their sprites {sorted(steps)}, {leaning} bombers leaning; {mines} mines drawn")
    assert popups > 0 and shrapnel > 0 and reticles > 0 and brackets > 0 and bullets > 0 and hidden_bullets > 0
    assert seen > 0 and foes_seen > 0 and mines > 0 and leaning > 0 and names > 0
    assert {s for _, s in steps} == {0, 1, 2} and {k for k, _ in steps} == {1, 2, 3, 4}


def test_the_level_shown():
    """The level (issue #10): ATTACK WAVE and its number just below the HUD for a level's first
    4 s (the tally's sprites), if the list has room for them all; and L with two digits in the
    HUD, cyan, beside the humans left."""
    from phgame import hud_ref as HUD
    from phgame import sprites as SP
    doc = json.loads(GEOMETRY_FILEPATH.read_text())
    rad = Radial.from_geometry(doc)
    w = GR.world_from(doc, Geometry.load(GEOMETRY_FILEPATH), rad)
    game = GR.new_game(w)
    GR.start_level(game, w, 12)
    s = F.Ship.start()
    shown = []
    for f in range(60):
        GR.game_frame(game, w, s, radius(rad, F.hi(s.u)), 0)
        shown.append(OR.text_sprites(game, s, 0))
    want = [(OR.BANNER_X, OR.BANNER_ROW, SP.TALLY_FIRST), (OR.BANNER_NUM_X, OR.BANNER_ROW, SP.TALLY_DIGITS + 1),
            (OR.BANNER_NUM_X + 4, OR.BANNER_ROW, SP.TALLY_DIGITS + 2)]
    art = SP.tally_sprites()
    want = [(x - art[n - SP.TALLY_FIRST].ax, y - art[n - SP.TALLY_FIRST].ay, n) for x, y, n in want]
    assert shown[:OR.BANNER_FRAMES - 1] == [want] * (OR.BANNER_FRAMES - 1) and shown[OR.BANNER_FRAMES:] == [[]] * 10
    assert OR.text_sprites(game, s, SP.MAX_SPRITES - 2) == [] or game.level_t >= OR.BANNER_FRAMES
    game.level_t = 0
    assert OR.text_sprites(game, s, SP.MAX_SPRITES - 2) == [] and OR.text_sprites(game, s, SP.MAX_SPRITES - 3) == want
    cyan = [l for c, l in HUD.hud_items(game, s, radius(rad, F.hi(s.u))) if c == HUD.CYAN and l[1] >= 20]
    assert cyan[:len(HUD.text("L12", 20, 20))] == HUD.text("L12", 20, 20)


def test_the_level_named():
    """The level's name (issue #17) beneath the banner, while it shows, in the flashing colour,
    centred: the 16 in turn, then again with Roman numerals (to level 99, the HUD's two
    digits); after the HUD's lines, and only if the frame has room for them all."""
    from phgame import hud_ref as HUD
    assert HUD.level_name(1) == "LEARNING TO FLY" and HUD.level_name(16) == "THE FINAL COUNTDOWN"
    assert HUD.level_name(17) == "LEARNING TO FLY II" and HUD.level_name(41) == "CATCH ME NOW I'M FALLING III"
    assert HUD.level_name(64) == "THE FINAL COUNTDOWN IV" and HUD.level_name(150) == HUD.level_name(99)
    for level in range(1, HUD.NAMED + 1):
        name = HUD.level_name(level)
        x = HUD.name_x(name, level)
        right = OR.BANNER_NUM_X + 4 * len(str(level)) - 2                # the banner's last pixel
        assert x + x + 4 * len(name) - 2 == OR.BANNER_X + right and x >= 0  # centred beneath it
    doc = json.loads(GEOMETRY_FILEPATH.read_text())
    rad = Radial.from_geometry(doc)
    w = GR.world_from(doc, Geometry.load(GEOMETRY_FILEPATH), rad)
    game = GR.new_game(w)
    GR.start_level(game, w, 9)
    s = F.Ship.start()
    GR.game_frame(game, w, s, radius(rad, F.hi(s.u)), 0)
    items = HUD.name_items(game)
    assert items == [(GR.FLASH, l) for l in HUD.text("CATCH ME NOW I'M FALLING", 36, HUD.NAME_ROW)]
    assert all(l[1] >= HUD.NAME_ROW and l[3] < HUD.NAME_ROW + 5 for _, l in items)
    game.level_t = OR.BANNER_FRAMES
    assert HUD.name_items(game) == []
