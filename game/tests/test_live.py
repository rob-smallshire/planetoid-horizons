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
