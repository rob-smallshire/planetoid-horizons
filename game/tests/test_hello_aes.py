"""Hello AES: build an ARM1 program, put it on an ADFS disc, *RUN it on the emulated Master 128 + AES."""

import os
from pathlib import Path

import pytest

from phgame.armbuild import build
from phgame.disc import DiscFile, make_adl

pytestmark = pytest.mark.emulator
GAME_DIRPATH = Path(__file__).resolve().parents[1]

needs_server = pytest.mark.skipif(not os.environ.get("BEEBIUM_AES_SERVER"),
                                  reason="BEEBIUM_AES_SERVER not set (a beebium-server with the AES plugin)")


@pytest.fixture(scope="module")
def hello_disc(tmp_path_factory):
    out_dirpath = tmp_path_factory.mktemp("hello")
    b = build([GAME_DIRPATH / "arm" / "hello.s"], out_dirpath, "hello", 0x8000)
    return b, make_adl(out_dirpath / "hello.adl", [DiscFile("HELLO", b.data, 0x8000, b.entry)])


@needs_server
def test_boots_to_the_executive():
    from phgame.emu import Machine
    with Machine() as m:
        m.boot()
        assert "Acorn ARM Second Processor 4096K" in m.screen()


@needs_server
def test_hello_runs_and_exits(hello_disc):
    from phgame.emu import Machine
    _, disc_filepath = hello_disc
    with Machine(disc_filepath) as m:
        m.boot()
        m.command("*MOUNT 0")
        lines = [l.strip() for l in m.command("*RUN HELLO", seconds=10).splitlines() if l.strip()]
        i = lines.index("*RUN HELLO")
        assert lines[i + 1] == "Hello from the ARM1"
        assert lines[i + 2].startswith("Finished after")
        assert lines[-1].endswith("A*")


@needs_server
def test_debugger_breaks_at_entry(hello_disc):
    from phgame.emu import Machine
    b, disc_filepath = hello_disc
    with Machine(disc_filepath) as m:
        m.boot()
        m.command("*MOUNT 0")
        with m.aes() as aes:
            aes.debugger.add_breakpoint(b.entry)
            m.type("*RUN HELLO\r")
            assert m.run_until(lambda: aes.cpu.registers["R15"] == b.entry, 5, chunk=0.005)
            assert aes.memory.region("ram").peek.read(0x8000, len(b.data)) == b.data


@needs_server
def test_hardware_disc_boots_with_shift_break(tmp_path):
    """The disc sent to the real machine: Shift-Break alone runs it to completion."""
    from phgame.emu import Machine
    from phgame.hwdiscs import hello_aes
    disc_filepath = hello_aes(tmp_path)
    with Machine(disc_filepath) as m:
        m.boot()
        m.shift_break()
        finished = lambda: "Finished after" in m.screen() and m.at_prompt()
        assert m.run_until(finished, 20), m.screen()
        lines = [l.strip() for l in m.screen().splitlines() if l.strip()]
        i = lines.index("Hello from the ARM1")
        assert lines[i + 1].startswith("Finished after")
