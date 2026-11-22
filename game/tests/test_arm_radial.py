"""The ARM's terrain radius (arm/radial.s) against phgame.radial_ref, bit for bit, and the
reference against the exact radii labs exported."""

import json
import os
import random
import struct
from pathlib import Path

import pytest

from phgame.radial_ref import Radial, S, blob_words, radius

GAME_DIRPATH = Path(__file__).resolve().parents[1]
DOC = json.loads((GAME_DIRPATH / "data" / "planetoid-1.geometry.json").read_text())
RAD = Radial.from_geometry(DOC)
BLOB, DIR, STACK, SQUARES = 0x100000, 0x30000, 0x2FF00, 0x200000


def test_reference_matches_the_exact_radii():
    worst = max(abs(radius(RAD, [round(c * 16384) for c in d]) - r * S) for d, r in DOC["radial"]["samples"])
    assert worst < 2.0, worst  # world units (8192 a radius)


def directions(n, seed):
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        v = [rng.gauss(0, 1) for _ in range(3)]
        m = sum(c * c for c in v) ** 0.5
        out.append([round(c / m * 16384) for c in v])
    return out + [[16384, 0, 0], [0, -16384, 0], [0, 0, 16384], [9459, 9459, 9459], [-11585, 11585, 0]]


@pytest.mark.emulator
@pytest.mark.skipif(not os.environ.get("BEEBIUM_AES_SERVER"), reason="BEEBIUM_AES_SERVER not set")
def test_arm_matches_the_reference(tmp_path, capsys):
    from phgame.armbuild import build
    from phgame.armtime import ArmBench
    from phgame.emu import Machine
    arm = GAME_DIRPATH / "arm"
    b = build([arm / "bench" / "radial.s", arm / "radial.s", arm / "qsmul.s", arm / "udiv.s"], tmp_path, "radial", 0x20000)
    blob = blob_words(RAD)
    with Machine() as m:
        m.boot()
        bench = ArmBench(m)
        bench.load(b)
        bench.run(b, "init_entry", "init_done", timeout=120, r11=SQUARES, r13=STACK)
        bench.poke(BLOB, struct.pack(f"<{len(blob)}i", *blob))
        worst = 0
        for d in directions(300, 1):
            bench.poke(DIR, struct.pack("<3i", *d))
            t = bench.run(b, "radius_entry", "radius_done", timeout=30, r0=DIR, r1=BLOB, r11=SQUARES, r13=STACK)
            assert t.registers["R0"] == radius(RAD, d), d
            worst = max(worst, t.ticks)
        bench.close()
    with capsys.disabled():
        print(f"\nterrain radius on the ARM: at most {worst * 50e-6:.3f} ms; index {4 * len(blob) // 1024} KB")
