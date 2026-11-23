"""The humans (phgame.humans_ref): their exact hiding test against a fine march of the line of
sight, and the ARM's (arm/humans.s) against the reference, bit for bit."""

import json
import math
import os
import struct
from functools import lru_cache
from pathlib import Path

import pytest

from phgame import flight_ref as F
from phgame import humans_ref as HR
from phgame.live import demo_keys
from phgame.radial_ref import Radial, blob_words, radius
from phgame.render_ref import Geometry
from phgame.sprites import game_sprites

GAME_DIRPATH = Path(__file__).resolve().parents[1]
GEOMETRY_FILEPATH = GAME_DIRPATH / "data" / "planetoid-1.geometry.json"
S = 8192


@lru_cache(maxsize=1)
def world():
    doc = json.loads(GEOMETRY_FILEPATH.read_text())
    g = Geometry.load(GEOMETRY_FILEPATH)
    rad = Radial.from_geometry(doc)
    return g, rad, HR.starts(doc, rad, g), game_sprites()


def route_poses(alt: float, every: int, ticks: int):
    """Poses along the demo route at an altitude: every ``every`` ticks."""
    g, rad, humans, sprites = world()
    s = F.Ship.start(alt=alt)
    out = []
    for t in range(ticks):
        F.tick(s, demo_keys(t), lambda d: radius(rad, d))
        if t % every == every - 1:
            out.append(F.camera_pose(s))
    return out


def clearance(rad, eye, p, step=0.001 * S) -> float:
    """The least height above the terrain along the sight line, marched (world units)."""
    d = [b - a for a, b in zip(eye, p)]
    n = max(2, math.ceil(math.sqrt(sum(c * c for c in d)) / step))
    best = math.inf
    for i in range(1, n - 3):
        q = [a + c * i / n for a, c in zip(eye, d)]
        r = math.sqrt(sum(c * c for c in q))
        best = min(best, r - radius(rad, [round(c / r * 16384) for c in q]))
    return best


def test_hiding_agrees_with_a_fine_march():
    """Every human in view on the demo route: the exact test agrees with a march in 0.001 R
    steps, except within 0.005 R of grazing (the core's sphere-like test)."""
    g, rad, humans, sprites = world()
    tested = 0
    for alt in (1.2, 1.36):
        for pose in route_poses(alt, 24, 1200):
            for c in HR.candidates(g, pose, humans, sprites):
                h = humans[c.index]
                vis = HR.visible(rad, pose, h)
                cl = clearance(rad, pose["eye"], h.top)
                assert vis == (cl > 0) or abs(cl) < 0.005 * S, (alt, c.index, vis, cl / S)
                tested += 1
    assert tested > 300


def test_blockers_are_all_that_can_hide():
    """A pyramid the segment from the eye to a human passes through is one of the human's
    blockers, unless the core hides the human anyway."""
    g, rad, humans, sprites = world()
    checked = 0
    for alt in (1.15, 1.2, 1.36, 1.45):
        for pose in route_poses(alt, 40, 1200):
            for h in humans:
                if HR.core_hides(rad, h, pose["eye"]):
                    continue
                for k, pyr in enumerate(rad.pyramids):
                    if HR.segment_in_pyramid(pyr, pose["eye"], h.top):
                        assert k in h.blockers, (alt, k, h.blockers)
                checked += 1
    assert checked > 100


def test_horizon_cull_is_sound():
    """Every human the horizon cull skips is hidden: the march finds the terrain across its
    line of sight, and the core's test agrees."""
    g, rad, humans, sprites = world()
    hz = HR.horizon(rad, humans)
    culled = 0
    for alt in (1.15, 1.2, 1.36, 1.45):
        for pose in route_poses(alt, 60, 1200):
            threshold = HR.horizon_threshold(hz, pose["eye"])
            for h in humans:
                if HR.beyond_horizon(threshold, pose["eye"], h.d):
                    assert HR.core_hides(rad, h, pose["eye"])
                    assert clearance(rad, pose["eye"], h.top, step=0.004 * S) < 0
                    culled += 1
    assert culled > 300


def test_humans_start_on_low_ground():
    g, rad, humans, sprites = world()
    assert len(humans) == 24
    assert all(h.r < 1.03 * S for h in humans)
    assert all(len(h.blockers) <= HR.MAX_BLOCKERS for h in humans)


def arm_poses():
    """Demo-route poses with humans in view, some drawn and some hidden (by the core and by
    pyramids)."""
    g, rad, humans, sprites = world()
    out = []
    for alt in (1.2, 1.36):
        for pose in route_poses(alt, 8, 1200):
            cands = HR.candidates(g, pose, humans, sprites)
            if cands:
                out.append(pose)
    return out[::max(1, len(out) // 24)]


@pytest.mark.emulator
@pytest.mark.skipif(not os.environ.get("BEEBIUM_AES_SERVER"), reason="BEEBIUM_AES_SERVER not set")
def test_arm_matches_the_reference(tmp_path, capsys):
    from phgame import sprites as SP
    from phgame.armbuild import build
    from phgame.armgeom import CTX, Layout, context, geometry_blob
    from phgame.armtime import ArmBench
    from phgame.emu import Machine
    g, rad, humans, sprites = world()
    arm = GAME_DIRPATH / "arm"
    SP.write_asm_tables(tmp_path)
    HR.write_asm_tables(tmp_path, humans, rad)
    from phgame import game_ref as GR
    doc = json.loads(GEOMETRY_FILEPATH.read_text())
    GR.write_asm_tables(tmp_path, GR.world_from(doc, g, rad))
    from phgame import motherships_ref as MS
    MS.write_asm_tables(tmp_path, MS.build(doc))
    b = build([arm / "bench" / "humans.s", arm / "render.s", arm / "radial.s", arm / "humans.s", arm / "sprite.s",
               arm / "game.s", arm / "motherships.s", arm / "qsmul.s", arm / "udiv.s"], tmp_path, "humans", 0x20000,
              include_dirpaths=[tmp_path])
    lay = Layout()
    places = lay.place(g)
    blob_address, list_address = 0x300000, 0x2F0000
    blob = blob_words(rad)
    poses = arm_poses()
    hz = HR.horizon(rad, humans)
    drawn = worst = 0
    with Machine() as m:
        m.boot()
        bench = ArmBench(m)
        bench.load(b)
        bench.run(b, "init_entry", "init_done", timeout=120, r11=lay.squares, r13=lay.stack_top)
        bench.poke(lay.geom, geometry_blob(g, places))
        bench.poke(places["cam"], bytes(places["end"] - places["cam"]))
        bench.poke(blob_address, struct.pack(f"<{len(blob)}i", *blob))
        for stamp, pose in enumerate(poses, 1):
            keep = bench.peek(lay.ctx + CTX["PEYE"], 16)
            ctx = bytearray(context(g, pose, stamp, places))
            ctx[CTX["PEYE"]:CTX["PEYE"] + 16] = keep
            bench.poke(lay.ctx, bytes(ctx))
            bench.run(b, "render_entry", "render_done", timeout=120, r10=lay.ctx, r11=lay.squares, r13=lay.stack_top)
            bench.poke(list_address, bytes(4))
            t = bench.run(b, "humans_entry", "humans_done", timeout=60, r9=list_address, r10=lay.ctx,
                          r11=lay.squares, r12=blob_address, r13=lay.stack_top)
            (n,) = struct.unpack("<i", bench.peek(list_address, 4))
            got = [struct.unpack_from("<5i", bench.peek(list_address + 4 + 20 * k, 20)) for k in range(n)]
            want = [(left, top, k, sprites[k].w, sprites[k].h)
                    for left, top, k in HR.frame_humans(g, rad, pose, humans, sprites, hz)]
            assert want == [(left, top, k, sprites[k].w, sprites[k].h)
                            for left, top, k in HR.frame_humans(g, rad, pose, humans, sprites)]
            assert got == want, stamp
            drawn += n
            worst = max(worst, t.ticks)
        bench.close()
    with capsys.disabled():
        print(f"\nhumans on the ARM: {len(poses)} frames, {drawn} drawn; at most {worst * 50e-6:.2f} ms a frame")
