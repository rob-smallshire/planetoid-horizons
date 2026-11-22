"""The AES's speed in the emulator matches the cycle model the budgets use.

S = 3 ticks (150 ns), N = 6, I = 3; a taken branch 2S+1N; refresh 9 ticks
in every 192; a Tube access waits 6 ticks more than a RAM one.
"""

import os
from pathlib import Path

import pytest

pytestmark = [pytest.mark.emulator,
              pytest.mark.skipif(not os.environ.get("BEEBIUM_AES_SERVER"), reason="BEEBIUM_AES_SERVER not set")]
GAME_DIRPATH = Path(__file__).resolve().parents[1]
REFRESH = 1 + 9 / 192


@pytest.fixture(scope="module")
def bench(tmp_path_factory):
    from phgame.armbuild import build
    from phgame.armtime import ArmBench
    from phgame.emu import Machine
    b = build([GAME_DIRPATH / "arm" / "bench" / "calibrate.s"], tmp_path_factory.mktemp("cal"), "calibrate", 0x20000)
    with Machine() as m:
        m.boot()
        bench = ArmBench(m)
        bench.load(b)
        yield bench, b
        bench.close()


def test_alu_loop(bench):
    bench, b = bench
    t = bench.run(b, "alu_loop", "alu_done", r0=1000)
    assert t.ticks / 1000 == pytest.approx(15 * REFRESH, rel=0.01)
    assert t.registers["R0"] == 0


def test_load_loop(bench):
    bench, b = bench
    t = bench.run(b, "ldr_loop", "ldr_done", r0=1000, r3=0x30000)
    assert t.ticks / 1000 == pytest.approx(27 * REFRESH, rel=0.01)


def test_tube_load_waits_6_ticks(bench):
    bench, b = bench
    ram = bench.run(b, "ldr_loop", "ldr_done", r0=1000, r3=0x30000).ticks
    tube = bench.run(b, "ldr_loop", "ldr_done", r0=1000, r3=0x1000000).ticks
    assert (tube - ram) / 1000 == pytest.approx(6 * REFRESH, rel=0.03)
