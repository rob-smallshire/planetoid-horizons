"""Fixtures shared by the suite: the play discs, built once a session, and one quick-disc
machine, booted and loaded once, on which each test that needs a game gets a fresh one
(Escape quits whatever game is on, SPACE starts another: arm/live.s makes each new game
from its copy of the program as loaded, so it is the cold boot's first game, word for word;
test_session checks it).

The tests on that machine are marked ``xdist_group("quick")``: under pytest-xdist
(``--dist loadgroup``, the default here) they share one worker, so it is loaded once.
"""

import os
import struct
from dataclasses import dataclass
from pathlib import Path

import pytest

VDU_MODE = 0x355                # the MOS's current MODE
FRAMES = 0x71                   # HFRAME's frames drawn (2 bytes; from 0 each game)

needs_emulator = [pytest.mark.emulator,
                  pytest.mark.skipif(not os.environ.get("BEEBIUM_AES_SERVER"), reason="BEEBIUM_AES_SERVER not set")]


@dataclass
class Disc:
    filepath: Path
    symbols: dict               # the ARM program's
    hframe: dict                # the host's (hframe.asm)


def _disc(tmp_path_factory, quick: bool) -> Disc:
    from phgame import hostbuild
    from phgame.hwdiscs import GAME_DIRPATH, play_aes
    from phgame.live import build_live
    dirpath = tmp_path_factory.mktemp("quick" if quick else "play")
    disc_filepath = play_aes(dirpath, quick=quick)
    symbols = build_live(dirpath / "again", loops=0, name="play", fly=True, demo=False, quick=quick,
                         session=True).symbols
    hframe = hostbuild.build(GAME_DIRPATH / "host" / "hframe.asm", dirpath / "h2", "hframe.bin").symbols
    return Disc(disc_filepath, symbols, hframe)


@pytest.fixture(scope="session")
def play_disc(tmp_path_factory) -> Disc:
    """The play disc, as play_aes builds it (its program's and HFRAME's symbols with it)."""
    return _disc(tmp_path_factory, quick=False)


@pytest.fixture(scope="session")
def quick_disc(tmp_path_factory) -> Disc:
    """The quick disc (play_quick_aes): quick levels, and Z X H loses the planet."""
    return _disc(tmp_path_factory, quick=True)


class Play:
    """A play disc's machine: its MODE 7 screens, its games, the ARM's blocks."""

    def __init__(self, m, disc: Disc):
        self.m, self.disc, self.symbols = m, disc, disc.symbols
        self.hz = m.bbc.system.clock_speed_hz or 2_000_000
        self.games = 0                                  # games started (the Hall of Fame's "play again")

    def now(self) -> float:
        return self.m.bbc.debugger.cycle_count / self.hz

    def mode(self) -> int:
        return self.m.host_peek(VDU_MODE, 1)[0]

    def screen(self) -> bytes:
        from phgame import halloffame as HF
        return self.m.host_peek(HF.MODE7_SCREEN, HF.COLS * HF.ROWS)

    def frames(self) -> int:
        f = self.m.host_peek(FRAMES, 2)
        return f[0] | f[1] << 8

    def run(self, seconds: float) -> None:
        self.m.run_until(lambda: False, seconds)

    def until(self, done, seconds: float) -> bool:
        return self.m.run_until(done, seconds)

    def until_frames(self, n: int, seconds: float = 60) -> bool:
        """Until n more frames have been drawn."""
        f0 = self.frames()
        return self.until(lambda: self.frames() >= f0 + n, seconds)

    def arm_words(self, at: int, nbytes: int) -> list:
        with self.m.aes() as aes:
            w = struct.unpack(f"<{nbytes // 4}i", bytes(aes.memory.region("ram").peek.read(at, nbytes)))
        self.m.bbc.debugger.ensure_running()
        return list(w)

    def arm_bytes(self, at: int, nbytes: int) -> bytes:
        with self.m.aes() as aes:
            b = bytes(aes.memory.region("ram").peek.read(at, nbytes))
        self.m.bbc.debugger.ensure_running()
        return b

    def program(self) -> bytes:
        """The ARM program as it is now, start to _end."""
        from phgame.live import LOAD_ADDRESS
        return self.arm_bytes(LOAD_ADDRESS, self.symbols["_end"] - LOAD_ADDRESS)

    def game(self):
        from phgame import game_ref as GR
        return GR.game_from_words(self.arm_words(self.symbols["game_block"], GR.BLOCK_BYTES))

    def ship(self):
        from phgame import flight_ref as F
        return F.ship_from_words(self.arm_words(self.symbols["flight_block"], F.BLOCK_BYTES))

    def poke_game(self, **fields) -> None:
        """Words of the ARM's game block, by game_ref.BLOCK's names (e.g. LIVES=0, SCORE=1)."""
        from phgame import game_ref as GR
        at = self.symbols["game_block"]
        with self.m.aes() as aes:
            ram = aes.memory.region("ram")
            for name, value in fields.items():
                ram.bus.write(at + GR.BLOCK[name], struct.pack("<i", value))
        self.m.bbc.debugger.ensure_running()

    def palette(self, frame: int = 0) -> tuple[int, list]:
        """The ULA's palette as a frame (the first drawn from ``frame`` on) has been drawn, its
        settings in it: (that frame, the palette)."""
        while True:
            self.m.bbc.debugger.run_to(self.disc.hframe["sprites_drawn"], timeout=60)
            f, p = self.frames(), list(self.m.bbc.video_ula.state.palette)
            self.m.bbc.debugger.ensure_running()
            if f >= frame:
                return f, p

    def press(self, key: str, done, seconds: float = 5.0) -> bool:
        """Hold ``key`` (a character, "escape" or "shift") until ``done`` (or ``seconds``), then let it go."""
        from beebium.client.keyboard_map import ESCAPE_KEY, SHIFT_KEY
        kb = self.m.bbc.keyboard
        matrix = {"escape": ESCAPE_KEY, "shift": SHIFT_KEY}.get(key)
        if matrix:
            kb.matrix_down(*matrix)
        else:
            assert kb.key_down(key), repr(key)
        ok = self.until(done, seconds)
        if matrix:
            kb.matrix_up(*matrix)
        else:
            kb.key_up(key)
        return ok

    def to_screens(self) -> None:
        """Out of any game (Escape: Planetoid's quit), to the MODE 7 screens (past the enemies'
        screen, MODE 2 too, if it is up)."""
        if self.mode() != 7 and not self.press("escape", lambda: self.mode() == 7, 5):
            assert self.until(lambda: self.mode() == 7, 17), f"Escape: MODE {self.mode()}"
        prompt = lambda: b"SPACE BAR" in self.screen()[23 * 40:24 * 40]   # noqa: E731
        assert self.until(prompt, 5), "no prompt"       # (the host waiting for SPACE)

    def new_game(self, frames: int = 1) -> None:
        """A fresh game, its first ``frames`` frames drawn: Escape from any game, then SPACE."""
        self.to_screens()
        self.m.bbc.memory.address.bus[FRAMES:FRAMES + 2] = bytes(2)   # (HFRAME zeroes them only at the
        self.run(0.1)                                   # game's first frame: SPACE seen up, a press)
        assert self.press(" ", lambda: self.mode() == 2, 5), "SPACE did not start a game"
        self.games += 1
        assert self.until(lambda: self.frames() >= frames, 30), self.frames()


@pytest.fixture(scope="session")
def quick_play(quick_disc):
    """The quick disc's machine, Shift-Break'd and loaded, at its keys screen: once a session
    (a worker), for every test marked xdist_group("quick")."""
    from phgame.emu import Machine
    with Machine(quick_disc.filepath) as m:
        m.boot()
        m.shift_break()
        p = Play(m, quick_disc)
        assert p.until(lambda: p.mode() == 1, 30), p.mode()                    # the title,
        p.loaded_at = p.until(lambda: p.mode() == 7, 150) and p.now()          # then the keys screen
        assert p.loaded_at, p.mode()
        p.run(0.5)
        p.loaded_screen = p.screen()
        p.loaded_program = p.program()                                         # (the ARM waiting for GO)
        yield p


@pytest.fixture
def new_game(quick_play) -> Play:
    """A fresh game on the shared quick-disc machine (Escape, SPACE): level 1, as loaded."""
    quick_play.new_game()
    return quick_play
