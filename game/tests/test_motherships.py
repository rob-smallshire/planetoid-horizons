"""The motherships (phgame.motherships_ref): above the camera, so never in front of terrain;
and the ARM's lines (arm/motherships.s) against the reference, bit for bit."""

import json
import math
import os
import struct
from functools import lru_cache
from pathlib import Path

import pytest

from phgame import flight_ref as F
from phgame import motherships_ref as M
from phgame.live import demo_keys
from phgame.radial_ref import Radial, radius
from phgame.render_ref import Geometry, render_frame

GAME_DIRPATH = Path(__file__).resolve().parents[1]
GEOMETRY_FILEPATH = GAME_DIRPATH / "data" / "planetoid-1.geometry.json"
S = 8192


@lru_cache(maxsize=1)
def world():
    doc = json.loads(GEOMETRY_FILEPATH.read_text())
    g = Geometry.load(GEOMETRY_FILEPATH)
    return g, Radial.from_geometry(doc), M.build(doc)


def route_poses(alt: float, every: int, ticks: int, keys_or: int = 0):
    g, rad, ships = world()
    s = F.Ship.start(alt=alt)
    out = []
    for t in range(ticks):
        F.tick(s, demo_keys(t) | keys_or, lambda d: radius(rad, d))
        if t % every == every - 1:
            out.append(F.camera_pose(s))
    return out


def test_motherships_are_above_the_camera():
    """Their lowest point is above the highest the camera goes (holding climb at the
    ceiling, then diving), so no sight line to terrain passes one."""
    g, rad, ships = world()
    lowest = min(math.dist(v, (0, 0, 0)) for ms in ships for v in ms.verts)
    highest = 0.0
    for keys in (F.KEY_UP, F.KEY_UP | F.KEY_THRUST, F.KEY_UP | F.KEY_LEFT | F.KEY_THRUST, F.KEY_UP | F.KEY_REVERSE):
        s = F.Ship.start(alt=1.36)
        for t in range(3000):
            F.tick(s, keys if t < 2000 else F.KEY_DOWN, lambda d: radius(rad, d))
            highest = max(highest, math.dist(F.camera_pose(s)["eye"], (0, 0, 0)))
    assert highest < lowest - 0.02 * S, (highest / S, lowest / S)


def arm_poses():
    """Poses with a mothership on screen (climbing at the ceiling brings them into view)."""
    g, rad, ships = world()
    out = []
    for alt, keys in ((1.2, 0), (1.45, F.KEY_UP), (1.36, 0)):
        for pose in route_poses(alt, 10, 1500, keys):
            sk = []
            render_frame(g, pose, skyline=sk)
            if any(M.frame_lines(g, pose, ships, sk)):
                out.append(pose)
    return out[::max(1, len(out) // 20)]


@pytest.mark.emulator
@pytest.mark.skipif(not os.environ.get("BEEBIUM_AES_SERVER"), reason="BEEBIUM_AES_SERVER not set")
def test_arm_matches_the_reference(tmp_path, capsys):
    from phgame.armbuild import build
    from phgame.armgeom import CTX, Layout, context, geometry_blob
    from phgame.armtime import ArmBench
    from phgame.emu import Machine
    g, rad, ships = world()
    arm = GAME_DIRPATH / "arm"
    M.write_asm_tables(tmp_path, ships)
    b = build([arm / "bench" / "motherships.s", arm / "render.s", arm / "motherships.s", arm / "qsmul.s",
               arm / "udiv.s"], tmp_path, "motherships", 0x20000, include_dirpaths=[tmp_path])
    lay = Layout()
    places = lay.place(g)
    poses = arm_poses()
    drawn = worst = terrain_differs = 0
    with Machine() as m:
        m.boot()
        bench = ArmBench(m)
        bench.load(b)
        bench.run(b, "init_entry", "init_done", timeout=120, r11=lay.squares, r13=lay.stack_top)
        bench.poke(lay.geom, geometry_blob(g, places))
        bench.poke(places["cam"], bytes(places["end"] - places["cam"]))
        for stamp, pose in enumerate(poses, 1):
            keep = bench.peek(lay.ctx + CTX["PEYE"], 16)
            ctx = bytearray(context(g, pose, stamp, places))
            ctx[CTX["PEYE"]:CTX["PEYE"] + 16] = keep
            bench.poke(lay.ctx, bytes(ctx))
            bench.run(b, "render_entry", "render_done", timeout=120, r10=lay.ctx, r11=lay.squares, r13=lay.stack_top)
            (n_terrain,) = struct.unpack("<i", bench.peek(places["lines"], 4))
            t = bench.run(b, "ms_entry", "ms_done", timeout=60, r10=lay.ctx, r11=lay.squares, r13=lay.stack_top)
            (n,) = struct.unpack("<i", bench.peek(places["lines"], 4))
            raw = bench.peek(places["lines"] + 4, 4 * n)
            got = [tuple(raw[4 * i:4 * i + 4]) for i in range(n)]
            sk = []
            terrain = render_frame(g, pose, skyline=sk)
            yellow, green, _ = M.frame_lines(g, pose, ships, sk)
            # the lines after the terrain's (on a few poses the ARM's terrain differs: see
            # docs/runtime/toolchain.md, "Known issue"; the terrain's own are test_arm_render's)
            assert got[n_terrain:] == M.marked([(M.YELLOW, yellow), (M.GREEN, green)]), stamp
            terrain_differs += got[:n_terrain] != terrain
            drawn += len(yellow) + len(green)
            worst = max(worst, t.ticks)
        bench.close()
    with capsys.disabled():
        print(f"\nmotherships on the ARM: {len(poses)} frames, {drawn} lines; at most {worst * 50e-6:.2f} ms a frame; "
              f"terrain differs on {terrain_differs}")
