"""Discs for the real Master 128 + AES (sent as .adl images to a Gotek).

Each disc boots with Shift-Break and runs by itself, so the person at the
machine only has to select the image and press Shift-Break, then report
what the screen shows. The same image is run in Beebium by the tests.

    uv run python -m phgame.hwdiscs        # writes build/hw/*.adl
"""

from __future__ import annotations

from pathlib import Path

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


DISCS = {"hello-aes": hello_aes}

if __name__ == "__main__":
    for name, make in DISCS.items():
        print(make())
