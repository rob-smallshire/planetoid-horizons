"""Discs for the real Master 128 + AES (sent as .adl images to a Gotek).

Each disc boots with Shift-Break and runs by itself, so the person at the
machine only has to select the image and press Shift-Break, then report
what the screen shows. The same image is run in Beebium by the tests.

    uv run python -m phgame.hwdiscs        # writes build/hw/*.adl
"""

from __future__ import annotations

from pathlib import Path

from . import hostbuild
from .armbuild import build
from .disc import BOOT_EXEC, DiscFile, boot_file, make_adl

GAME_DIRPATH = Path(__file__).resolve().parents[2]
HW_DIRPATH = GAME_DIRPATH / "build" / "hw"


def hello_aes(out_dirpath: Path = HW_DIRPATH) -> Path:
    """Hello AES: does the Gotek read our .adl, and does SWI &11 (Exit) return to A*?

    Expected screen: the Executive's banner, then "Hello from the ARM1",
    then "Finished after 0.00 sec.", then the A* prompt.
    """
    b = build([GAME_DIRPATH / "arm" / "hello.s"], out_dirpath / "arm", "hello", 0x8000)
    return make_adl(out_dirpath / "hello-aes.adl",
                    [boot_file("*RUN HELLO"), DiscFile("HELLO", b.data, 0x8000, b.entry)],
                    title="HELLO AES", boot_option=BOOT_EXEC)


def stream_aes(out_dirpath: Path = HW_DIRPATH) -> Path:
    """Raw-Tube stream: 64 pages from the ARM to the host through R1, both sides polling.

    Expected screen, after the two *RUNs:
        HOST EOR=xx CS=&nnnn    (the EOR the host received; the time in hex centiseconds)
        ARM  EOR=xx             (the EOR the ARM sent: the same xx)
        Finished after ...
    In Beebium, xx is the same on both lines and CS is &0012 (18 cs: 22 host cycles a byte at 2 MHz).
    """
    h = hostbuild.build(GAME_DIRPATH / "host" / "hstream.asm", out_dirpath / "host", "hstream.bin")
    a = build([GAME_DIRPATH / "arm" / "stream.s"], out_dirpath / "arm", "stream", 0x8000)
    return make_adl(out_dirpath / "stream-aes.adl",
                    [boot_file("*RUN HSTREAM", "*RUN STREAM"),
                     DiscFile("HSTREAM", h.data, h.io_load, h.io_load),
                     DiscFile("STREAM", a.data, 0x8000, a.entry)],
                    title="STREAM AES", boot_option=BOOT_EXEC)


DISCS = {"hello-aes": hello_aes, "stream-aes": stream_aes}

if __name__ == "__main__":
    for name, make in DISCS.items():
        print(make())
