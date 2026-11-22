"""The game (phgame.game_ref): the raiders take humans at the prototype's pace; and the ARM's
frame (arm/game.s) against the reference, bit for bit."""

import json
import os
import struct
from functools import lru_cache
from pathlib import Path

import pytest

from phgame import game_ref as GR
from phgame.radial_ref import Radial, blob_words
from phgame.render_ref import Geometry

GAME_DIRPATH = Path(__file__).resolve().parents[1]
GEOMETRY_FILEPATH = GAME_DIRPATH / "data" / "planetoid-1.geometry.json"


@lru_cache(maxsize=1)
def world():
    doc = json.loads(GEOMETRY_FILEPATH.read_text())
    g = Geometry.load(GEOMETRY_FILEPATH)
    rad = Radial.from_geometry(doc)
    return rad, GR.world_from(doc, g, rad)


def test_raiders_take_humans_at_the_prototypes_pace():
    """Undefended: about 6 humans lost in the first minute, then about 3 a minute; the
    planet lost in about 7 minutes (docs/gameplay.md)."""
    rad, w = world()
    g = GR.new_game(w)
    lost = {}
    for f in range(1, 12 * 750 + 1):
        GR.game_frame(g, w)
        if f % 750 == 0:
            lost[f // 750] = g.lost
    assert 4 <= lost[1] <= 8, lost
    assert 2 <= (lost[4] - lost[1]) / 3 <= 4, lost
    assert lost[12] == 24 and lost[6] < 24, lost


def test_block_round_trip():
    rad, w = world()
    g = GR.new_game(w)
    for _ in range(400):
        GR.game_frame(g, w)
    assert GR.block_words(GR.game_from_words(GR.block_words(g))) == GR.block_words(g)
    assert 4 * len(GR.block_words(g)) == GR.BLOCK_BYTES


@pytest.mark.emulator
@pytest.mark.skipif(not os.environ.get("BEEBIUM_AES_SERVER"), reason="BEEBIUM_AES_SERVER not set")
def test_arm_matches_the_reference(tmp_path, capsys):
    from phgame.armbuild import build
    from phgame.armtime import ArmBench
    from phgame.emu import Machine
    rad, w = world()
    arm = GAME_DIRPATH / "arm"
    GR.write_asm_tables(tmp_path, w)
    b = build([arm / "bench" / "game.s", arm / "game.s", arm / "radial.s", arm / "render.s", arm / "qsmul.s",
               arm / "udiv.s"], tmp_path, "game", 0x20000, include_dirpaths=[tmp_path])
    blob = blob_words(rad)
    blob_address, block_address, squares, stack = 0x100000, 0x30000, 0x200000, 0x2FF00
    g = GR.new_game(w)
    worst = 0
    with Machine() as m:
        m.boot()
        bench = ArmBench(m)
        bench.load(b)
        bench.run(b, "init_entry", "init_done", timeout=120, r11=squares, r13=stack)
        bench.poke(blob_address, struct.pack(f"<{len(blob)}i", *blob))
        words = GR.block_words(g)
        bench.poke(block_address, struct.pack(f"<{len(words)}i", *words))
        for f in range(1, 3001):
            t = bench.run(b, "game_entry", "game_done", timeout=30, r1=blob_address, r11=squares,
                          r12=block_address, r13=stack)
            GR.game_frame(g, w)
            worst = max(worst, t.ticks)
            if f <= 1000 or f % 50 == 0:
                want = GR.block_words(g)
                got = list(struct.unpack(f"<{len(want)}i", bench.peek(block_address, 4 * len(want))))
                assert got == want, (f, [(k, a, b) for k, (a, b) in enumerate(zip(got, want)) if a != b][:6])
        bench.close()
    with capsys.disabled():
        print(f"\nthe game's frame on the ARM: at most {worst * 50e-6:.2f} ms; {g.lost} humans lost in 4 minutes")
