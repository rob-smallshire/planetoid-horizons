"""The ARM renderer against the reference (phgame.render_ref), bit for bit, on the emulated AES."""

import os
import struct
from pathlib import Path

import pytest

from phgame.armgeom import SCREEN_WORDS, Layout, context, geometry_blob
from phgame.render_ref import FrameStats, Geometry, project_edges

pytestmark = [pytest.mark.emulator,
              pytest.mark.skipif(not os.environ.get("BEEBIUM_AES_SERVER"), reason="BEEBIUM_AES_SERVER not set")]
GAME_DIRPATH = Path(__file__).resolve().parents[1]
FRAMES = [0, 37, 100, 163, 249]


@pytest.fixture(scope="module")
def rig(tmp_path_factory):
    from phgame.armbuild import build
    from phgame.armtime import ArmBench
    from phgame.emu import Machine
    arm = GAME_DIRPATH / "arm"
    b = build([arm / "bench" / "render.s", arm / "render.s", arm / "qsmul.s", arm / "udiv.s"],
              tmp_path_factory.mktemp("render"), "render", 0x20000)
    g = Geometry.load(GAME_DIRPATH / "data" / "planetoid-1.geometry.json")
    lay = Layout()
    places = lay.place(g)
    with Machine() as m:
        m.boot()
        bench = ArmBench(m)
        bench.load(b)
        bench.run(b, "init_entry", "init_done", timeout=120, r11=lay.squares, r13=lay.stack_top)
        bench.poke(lay.geom, geometry_blob(g, places))
        bench.poke(places["cam"], bytes(places["end"] - places["cam"]))
        yield bench, b, g, lay, places
        bench.close()


def run_frame(rig, k):
    bench, b, g, lay, places = rig
    bench.poke(lay.ctx, context(g, g.poses[k], k + 1, places))
    t = bench.run(b, "project_entry", "project_done", timeout=120, r10=lay.ctx, r11=lay.squares, r13=lay.stack_top)
    return t


@pytest.mark.parametrize("k", FRAMES)
def test_project_stage(rig, k, capsys):
    bench, b, g, lay, places = rig
    t = run_frame(rig, k)
    st = FrameStats()
    front, screen = project_edges(g, g.poses[k], st)
    stamps = struct.unpack(f"<{len(g.faces)}i", bench.peek(places["front"], 4 * len(g.faces)))
    assert [s == k + 1 for s in stamps] == front
    raw = bench.peek(places["screen"], 4 * SCREEN_WORDS * len(g.edges))
    got = {}
    for e in range(len(g.edges)):
        rec = struct.unpack_from(f"<{SCREEN_WORDS}i", raw, 4 * SCREEN_WORDS * e)
        if rec[0] == k + 1:
            got[e] = (tuple(rec[1:4]), tuple(rec[4:7]))
    assert got == screen
    with capsys.disabled():
        print(f"\nframe {k}: {st.bins} bins, {st.front_faces} front faces, {st.candidate_edges} candidates, {len(screen)} on screen, "
              f"{st.projected_vertices} vertices projected: {t.seconds * 1000:.1f} ms on the ARM")
