"""The ARM's flight model and chase camera (arm/flight.s) against phgame.flight_ref, bit for bit."""

import os
import random
import struct
from pathlib import Path

import pytest

from phgame import flight_ref as F

pytestmark = [pytest.mark.emulator,
              pytest.mark.skipif(not os.environ.get("BEEBIUM_AES_SERVER"), reason="BEEBIUM_AES_SERVER not set")]
GAME_DIRPATH = Path(__file__).resolve().parents[1]
BLOCK, CTX, STACK, SQUARES = 0x30000, 0x31000, 0x2FF00, 0x200000
T, Z, X, K, M, C = F.KEY_THRUST, F.KEY_LEFT, F.KEY_RIGHT, F.KEY_UP, F.KEY_DOWN, F.KEY_REVERSE


@pytest.fixture(scope="module")
def bench(tmp_path_factory):
    from phgame.armbuild import build
    from phgame.armtime import ArmBench
    from phgame.emu import Machine
    out = tmp_path_factory.mktemp("flight")
    F.write_asm_tables(out / "inc")
    arm = GAME_DIRPATH / "arm"
    b = build([arm / "bench" / "flight.s", arm / "flight.s", arm / "radial.s", arm / "qsmul.s", arm / "udiv.s"], out,
              "flight", 0x20000,
              include_dirpaths=[out / "inc"])
    with Machine() as m:
        m.boot()
        bench = ArmBench(m)
        bench.load(b)
        bench.run(b, "init_entry", "init_done", timeout=120, r11=SQUARES, r13=STACK)
        yield bench, b
        bench.close()


def words(bench, address, n):
    return list(struct.unpack(f"<{n}i", bench.peek(address, 4 * n)))


def script():
    rng = random.Random(3)
    keys = [T] * 60 + [T | Z] * 80 + [T | X | K] * 50 + [C | Z] * 40 + [T | M] * 30 + [0] * 40
    keys += [rng.choice([0, T, T | Z, T | X, T | K, T | M, C, C | X, Z | K, X | M, T | C]) for _ in range(200)]
    return keys


def test_flight_matches_the_reference(bench, capsys):
    bench, b = bench
    regs = dict(r10=CTX, r11=SQUARES, r12=BLOCK, r13=STACK)
    s = F.Ship.start(alt=1.3)
    rng = random.Random(4)
    worst = 0
    for k, keys in enumerate(script()):
        ground = F.S + rng.randrange(0, 1600)  # some terrain beneath
        bench.poke(BLOCK, struct.pack(f"<{F.BLOCK_BYTES // 4}i", *F.block_words(s, keys, ground)))
        t = bench.run(b, "tick_entry", "tick_done", timeout=30, **regs)
        F.tick(s, keys, ground)
        got = F.ship_from_words(words(bench, BLOCK, F.BLOCK_BYTES // 4))
        assert got == s, k
        worst = max(worst, t.ticks)
        if k % 5 == 0:
            bench.run(b, "pose_entry", "pose_done", timeout=30, **regs)
            pose = F.camera_pose(s)
            w = words(bench, CTX, 13)
            assert w[1:4] == pose["eye"] and [w[4:7], w[7:10], w[10:13]] == pose["basis"], k
    with capsys.disabled():
        print(f"\nflight tick on the ARM: at most {worst * 50e-6:.2f} ms")


def test_flight_looks_up_the_ground(bench):
    """With the terrain index, each tick looks up the ground beneath the ship (radial.s) for the
    camera's clearance, exactly as flight_ref with radial_ref.radius."""
    import json
    from phgame.radial_ref import Radial, blob_words, radius
    bench, b = bench
    rad = Radial.from_geometry(json.loads((GAME_DIRPATH / "data" / "planetoid-1.geometry.json").read_text()))
    blob = blob_words(rad)
    RADIAL = 0x100000
    bench.poke(RADIAL, struct.pack(f"<{len(blob)}i", *blob))
    regs = dict(r10=CTX, r11=SQUARES, r12=BLOCK, r13=STACK)
    s = F.Ship.start(alt=1.3)
    bench.poke(BLOCK, struct.pack(f"<{F.BLOCK_BYTES // 4}i", *F.block_words(s, 0, 0, RADIAL)))
    for k, keys in enumerate(script()[:150]):
        bench.poke(BLOCK + F.BLOCK["KEYS"], struct.pack("<i", keys))
        bench.run(b, "tick_entry", "tick_done", timeout=30, **regs)
        ground = F.tick(s, keys, lambda d: radius(rad, d))
        w = words(bench, BLOCK, F.BLOCK_BYTES // 4)
        assert F.ship_from_words(w) == s and w[F.BLOCK["GROUND"] // 4] == ground, k
