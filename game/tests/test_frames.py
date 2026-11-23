"""Terrain frames end to end: ARM -> raw Tube -> host clear + line2 -> shadow-RAM flip.

The last odd frame (249) is left in main RAM; it must match line2 drawing that
frame's lines in py65, pixel for pixel. And the orbit must run at 12 fps or more.
"""

import os
from pathlib import Path

import pytest

from phgame import hostbuild
from phgame.m6502 import Host6502, mode2_pixels

pytestmark = [pytest.mark.emulator,
              pytest.mark.skipif(not os.environ.get("BEEBIUM_AES_SERVER"), reason="BEEBIUM_AES_SERVER not set")]
GAME_DIRPATH = Path(__file__).resolve().parents[1]
TEXT_ROWS = 32  # the report's text, at the top


def frames(data: bytes):
    i, out = 0, []
    while i < len(data):
        n = data[i]
        out.append([tuple(data[i + 1 + 4 * k:i + 5 + 4 * k]) for k in range(n)])
        i += 1 + 4 * n
    return out


def expected_pixels(lines, tmp_path):
    """The lines as the host draws them: in the terrain's logical colour (game_ref.TERRAIN), but
    after a colour marker (x0 = 255) its colour (y0); palette settings (x0 = 254) and sounds
    (253) drawn as nothing."""
    from phgame.game_ref import TERRAIN
    b = hostbuild.build(GAME_DIRPATH / "host" / "line2_bench.asm", tmp_path / "l2", "line2.bin")
    cpu = Host6502(b)
    cpu.mem[0x3000:0x8000] = [0] * 0x5000
    cpu.call(b.symbols["line_colour"], a=TERRAIN)
    for line in lines:
        if line[0] == 255:
            cpu.call(b.symbols["line_colour"], a=line[1])
            continue
        if line[0] in (253, 254):             # (a sound, a palette setting)
            continue
        cpu.mem[0x80:0x84] = list(line)
        cpu.call(b.symbols["line"])
    return mode2_pixels(cpu.mem)


def test_terrain_orbit(tmp_path):
    from phgame.emu import Machine
    from phgame.hwdiscs import DATA_DIRPATH, frame_aes
    recorded = frames((DATA_DIRPATH / "terrain-mode2.bin").read_bytes())
    assert len(recorded) == 250
    disc_filepath = frame_aes(tmp_path)
    h = hostbuild.build(GAME_DIRPATH / "host" / "hframe.asm", tmp_path / "h2", "hframe.bin")
    with Machine(disc_filepath) as m:
        m.boot()
        m.shift_break()
        # stop just after finish's LDA/AND/STA ACCCON (8 bytes), before the report is printed
        m.bbc.debugger.run_to(h.symbols["finish"] + 8, timeout=300)
        screen = bytes(m.host_peek(0x3000, 0x5000))  # main RAM: the ACCCON X bit is clear at finish
        m.bbc.debugger.ensure_running()
        m.settle(1.0)
        f, t = m.host_peek(0x71, 2), m.host_peek(h.symbols["t1"], 2)
    drawn, cs = f[0] | f[1] << 8, t[0] | t[1] << 8
    print(f"\n{drawn} frames in {cs} cs: {drawn / cs * 100:.2f} fps")
    assert drawn == 250
    assert drawn / cs * 100 >= 12.0
    mem = [0] * 0x10000
    mem[0x3000:0x8000] = list(screen)
    got = {p: c for p, c in mode2_pixels(mem).items() if p[1] >= TEXT_ROWS}
    want = {p: c for p, c in expected_pixels(recorded[249], tmp_path).items() if p[1] >= TEXT_ROWS}
    assert got == want
