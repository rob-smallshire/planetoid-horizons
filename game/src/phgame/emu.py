"""Test harness: a BBC Master 128 with the ARM Evaluation System, in Beebium.

The server is the beebium-server package's, which has the AES and its ROM; or
``BEEBIUM_AES_SERVER``, the path of another (see docs/runtime/toolchain.md). The
machine is described by ``presets/planetoid-master-128-aes.json``.

Two ways in:

* **The Executive:** boot to the ``A*`` prompt, type commands (``*RUN`` a
  program from the disc) and read the MODE 7 screen.
* **The debugger** (``aes``): read and write the ARM's RAM and registers
  directly, set breakpoints, and count crystal ticks (50 ns each). This is
  how ARM routines are unit-tested: poke a binary, set registers, run to a
  breakpoint, read results and time.
"""

from __future__ import annotations

import os
from contextlib import contextmanager
from pathlib import Path

from beebium.client import Beebium
from beebium.client.screen import read_mode7_cells

GAME_DIRPATH = Path(__file__).resolve().parents[2]
PRESET_FILEPATH = GAME_DIRPATH / "presets" / "planetoid-master-128-aes.json"
TICK_S = 50e-9  # one tick of the AES's 20 MHz crystal
PROMPT = "A*"

os.environ.setdefault("BEEBIUM_NO_PACING", "1")  # run as fast as the host allows; emulated time is what counts


def server_filepath() -> str | None:
    """The server to run: None, the beebium-server package's, unless BEEBIUM_AES_SERVER names another."""
    return os.environ.get("BEEBIUM_AES_SERVER") or None


class Machine:
    """A launched Master 128 + AES."""

    def __init__(self, disc_filepath: Path | None = None, start_stopped: bool = False, extra_args=(),
                 preset_filepath: Path = PRESET_FILEPATH):
        self.preset_filepath = preset_filepath
        self.args = list(extra_args)
        if disc_filepath:
            # absolute: alongside --preset, relative paths resolve from the preset's directory
            self.args += ["--floppy", f"0:{Path(disc_filepath).resolve()}"]
        self.start_stopped = start_stopped
        self.bbc: Beebium | None = None

    def __enter__(self) -> "Machine":
        self.bbc = Beebium.launch(server=server_filepath(), variant="master-128", preset=str(self.preset_filepath),
                                  extra_args=self.args, startup_timeout=30.0, start_stopped=self.start_stopped)
        return self

    def __exit__(self, *exc):
        if self.bbc is not None:
            self.bbc.close()

    # -- the screen and the Executive ------------------------------------------------
    def rows(self) -> list[str]:
        return [row.rstrip(b" ").decode("latin-1") for row in read_mode7_cells(self.bbc)]

    def screen(self) -> str:
        return "\n".join(self.rows())

    def at_prompt(self) -> bool:
        rows = [r for r in self.rows() if r.strip()]
        return bool(rows) and rows[-1].strip().endswith(PROMPT)

    def run_until(self, done, seconds: float, chunk: float = 0.02) -> bool:
        return self.bbc.run_until_or_timeout(done, emulated_seconds=seconds, chunk_seconds=chunk)

    def settle(self, seconds: float = 0.2) -> None:
        self.run_until(lambda: False, seconds)

    def boot(self, seconds: float = 20.0) -> "Machine":
        if not self.run_until(self.at_prompt, seconds):
            raise TimeoutError(f"no {PROMPT} prompt:\n{self.screen()}")
        self.settle()
        return self

    def shift_break(self) -> None:
        """Shift-Break: reset both processors and boot the disc's !BOOT."""
        self.bbc.debugger.ensure_running()
        self.bbc.keyboard.shift_break()

    def play(self, seconds: float = 150.0) -> None:
        """After Shift-Break on a play disc: the title (MODE 1), then the session's keys screen
        (MODE 7, host/session.asm); SPACE, held until the game's MODE 2."""
        mode = lambda: self.host_peek(0x355, 1)[0]    # noqa: E731 (the MOS's MODE)
        if not (self.run_until(lambda: mode() == 1, 30) and self.run_until(lambda: mode() == 7, seconds)):
            raise TimeoutError(f"no keys screen (MODE {mode()})")
        self.settle(0.2)                              # (SPACE seen up first: a press, not one held)
        self.bbc.keyboard.key_down(" ")
        ok = self.run_until(lambda: mode() == 2, 5)
        self.bbc.keyboard.key_up(" ")
        if not ok:
            raise TimeoutError("SPACE did not start the game")

    def type(self, text: str) -> None:
        self.bbc.keyboard.type(text)

    def command(self, line: str, seconds: float = 30.0) -> str:
        """Type a line at the prompt and run to the next prompt; return the screen."""
        self.type(line + "\r")
        idle = lambda: self.bbc.keyboard.typing_status().idle
        if not self.run_until(lambda: idle() and self.at_prompt(), seconds):
            raise TimeoutError(f"{line!r} did not return to the prompt:\n{self.screen()}")
        self.settle()
        return self.screen()

    # -- the ARM, through AESulator's debugger -----------------------------------------
    @contextmanager
    def aes(self):
        with self.bbc.coprocessor() as aes:
            yield aes

    def host_peek(self, address: int, length: int) -> bytes:
        return bytes(self.bbc.memory.address.peek[address:address + length])

    def board_audio(self, seconds: float = 3.0) -> list[tuple[int, int]]:
        """The Music 5000's output (its field of the audio stream: sources 2, left and right) over
        the last second of ``seconds`` of real-time running (the stream starts with what it had
        buffered: silence), at speed 1.0; the machine left stopped, at its pacing again."""
        import struct
        self.bbc.system.set_speed_multiplier(1.0)
        self.bbc.debugger.ensure_running()
        fmt = self.bbc.audio.format
        assert fmt.source_count >= 3
        frames = []
        for chunk in self.bbc.audio.subscribe(chunk_size=1024):
            for i in range(chunk.sample_count):
                frames.append(struct.unpack_from(f"<{fmt.source_count * 2}h", chunk.samples, i * fmt.source_count * 4))
            if len(frames) >= seconds * 48000:
                break
        self.bbc.debugger.ensure_stopped()
        self.bbc.system.set_speed_multiplier(0.0)
        return [(f[4], f[5]) for f in frames[-48000:]]
