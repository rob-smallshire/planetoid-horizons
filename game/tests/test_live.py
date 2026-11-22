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
    (radial.s): the last frame is the reference's, rendering the pose phgame.flight_ref
    flies to, pixel for pixel."""
    from phgame import flight_ref as F
    from phgame.emu import Machine
    from phgame.hwdiscs import fly_aes
    import json
    from phgame.live import FLY_START_ALT, GEOMETRY_FILEPATH, demo_keys
    from phgame.radial_ref import Radial, radius
    g = Geometry.load(GEOMETRY_FILEPATH)
    rad = Radial.from_geometry(json.loads(GEOMETRY_FILEPATH.read_text()))
    s = F.Ship.start(alt=FLY_START_ALT)
    for tick in range(2 * 250):
        F.tick(s, demo_keys(tick), lambda d: radius(rad, d))
    want_lines = render_frame(g, F.camera_pose(s))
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
    print(f"\nflying: {drawn} frames in {cs} cs: {drawn / cs * 100:.2f} fps; last frame {len(want_lines)} lines")
    assert drawn == 250
    mem = [0] * 0x10000
    mem[0x3000:0x8000] = list(screen)
    got = {p: c for p, c in mode2_pixels(mem).items() if p[1] >= TEXT_ROWS}
    want = {p: c for p, c in expected_pixels(want_lines, tmp_path).items() if p[1] >= TEXT_ROWS}
    assert got == want
