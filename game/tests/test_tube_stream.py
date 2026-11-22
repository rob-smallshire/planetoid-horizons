"""Raw-Tube stream, ARM to host through R1: correct, and about 22 host cycles a byte."""

import os
import re
from pathlib import Path

import pytest

pytestmark = [pytest.mark.emulator,
              pytest.mark.skipif(not os.environ.get("BEEBIUM_AES_SERVER"), reason="BEEBIUM_AES_SERVER not set")]
GAME_DIRPATH = Path(__file__).resolve().parents[1]
PAGES = 64


def expected_eor(pages=PAGES, seed=0x12345678):
    x, e = seed, 0
    for _ in range(pages * 256):
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        e ^= x & 0xFF
    return e


def test_stream_disc(tmp_path):
    from phgame import hostbuild
    from phgame.emu import Machine
    from phgame.hwdiscs import stream_aes
    disc_filepath = stream_aes(tmp_path)
    h = hostbuild.build(GAME_DIRPATH / "host" / "hstream.asm", tmp_path / "h2", "hstream.bin")
    with Machine(disc_filepath) as m:
        m.boot()
        m.shift_break()
        t = m.bbc.debugger.measure(h.symbols["stream_start"], h.symbols["stream_done"], timeout=60)
        m.bbc.debugger.ensure_running()
        assert m.run_until(lambda: "Finished after" in m.screen() and m.at_prompt(), 20), m.screen()
        screen = m.screen()
    per_byte = t.cycles / (PAGES * 256)
    print(f"\nhost cycles per byte: {per_byte:.2f}\n{screen}")
    assert 21 <= per_byte < 23
    host = re.search(r"HOST EOR=([0-9A-F]{2}) CS=&([0-9A-F]{4})", screen)
    arm = re.search(r"ARM  EOR=([0-9A-F]{2})", screen)
    assert host and arm, screen
    assert int(host.group(1), 16) == int(arm.group(1), 16) == expected_eor()
    assert 16 <= int(host.group(2), 16) <= 20  # centiseconds for 16 KB: 16384 x 22 cycles at 2 MHz = 18


def test_second_install_is_harmless(tmp_path):
    """A second *RUN HSTREAM must not hook WRCHV to itself (which would hang)."""
    from phgame.emu import Machine
    from phgame.hwdiscs import stream_aes
    with Machine(stream_aes(tmp_path)) as m:
        m.boot()
        m.command("*MOUNT 0")
        m.command("*RUN HSTREAM")
        m.command("*RUN HSTREAM")
        screen = m.command("*RUN STREAM", seconds=20)
    assert "HOST EOR=" in screen and "ARM  EOR=" in screen
