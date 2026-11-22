"""ARM1 maths on the emulated AES: quarter-squares multiply, exact and timed."""

import os
import random
from pathlib import Path

import pytest

pytestmark = [pytest.mark.emulator,
              pytest.mark.skipif(not os.environ.get("BEEBIUM_AES_SERVER"), reason="BEEBIUM_AES_SERVER not set")]
GAME_DIRPATH = Path(__file__).resolve().parents[1]
TABLE_CENTRE = 0x200000


def s32(v):
    return v - (1 << 32) if v & 0x80000000 else v


@pytest.fixture(scope="module")
def bench(tmp_path_factory):
    from phgame.armbuild import build
    from phgame.armtime import ArmBench
    from phgame.emu import Machine
    b = build([GAME_DIRPATH / "arm" / "bench" / "math.s", GAME_DIRPATH / "arm" / "qsmul.s",
               GAME_DIRPATH / "arm" / "udiv.s"],
              tmp_path_factory.mktemp("math"), "math", 0x20000)
    with Machine() as m:
        m.boot()
        bench = ArmBench(m)
        bench.load(b)
        t = bench.run(b, "init_entry", "init_done", timeout=120, r11=TABLE_CENTRE)
        print(f"\ntable built in {t.seconds * 1000:.1f} ms")
        yield bench, b
        bench.close()


def test_table(bench):
    bench, _ = bench
    for n in (0, 1, 2, 3, 1000, 65533, 65534):
        assert bench.words(TABLE_CENTRE + 4 * n, 1)[0] == n * n // 4
        assert bench.words(TABLE_CENTRE - 4 * n, 1)[0] == n * n // 4


def test_mul16_exact(bench):
    bench, b = bench
    rng = random.Random(3)
    cases = [(0, 0), (1, -1), (32767, 32767), (-32767, 32767), (-32767, -32767), (12345, -2)]
    cases += [(rng.randint(-32767, 32767), rng.randint(-32767, 32767)) for _ in range(60)]
    for a, c in cases:
        t = bench.run(b, "mul_entry", "mul_done", r0=a & 0xFFFFFFFF, r1=c & 0xFFFFFFFF, r11=TABLE_CENTRE)
        assert s32(t.registers["R0"]) == a * c, (a, c)


def test_mul16_cost(bench, capsys):
    bench, b = bench
    call = bench.run(b, "mul_entry", "mul_done", r0=1234, r1=5678, r11=TABLE_CENTRE).ticks
    inline = bench.run(b, "mul_inline", "mul_inline_done", r0=1234, r1=5678, r11=TABLE_CENTRE).ticks
    loop = bench.run(b, "shiftadd_entry", "shiftadd_done", r0=1234, r1=5678).ticks
    assert s32(bench.run(b, "shiftadd_entry", "shiftadd_done", r0=1234, r1=5678).registers["R0"]) == 1234 * 5678
    with capsys.disabled():
        print(f"\nmul16: {call} ticks called, {inline} inline ({inline * 0.05:.2f} us); "
              f"16-step shift-add {loop} ticks")
    assert inline <= 60


@pytest.mark.parametrize("bits", [16, 12, 5])
def test_udiv_exact(bench, bits, capsys):
    bench, b = bench
    rng = random.Random(bits)
    cases = [(0, 1), (1, 1), ((1 << bits) - 1, 1), (32767 * ((1 << bits) - 1), 32767), (12345, 32767)]
    for _ in range(60):
        d = rng.randint(1, 32767)
        cases.append((rng.randint(0, d * (1 << bits) - 1), d))
    ticks = []
    for n, d in cases:
        t = bench.run(b, f"udiv{bits}_entry", f"udiv{bits}_done", r0=n, r1=d)
        assert (t.registers["R0"], t.registers["R3"]) == divmod(n, d), (n, d)
        ticks.append(t.ticks)
    with capsys.disabled():
        print(f"\nudiv{bits}: {max(ticks)} ticks ({max(ticks) * 0.05:.1f} us), BL and return included")
