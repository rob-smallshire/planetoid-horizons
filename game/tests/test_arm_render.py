"""The ARM renderer against the reference (phgame.render_ref), bit for bit, on the emulated AES."""

import os
import struct
from pathlib import Path

import pytest

from phgame.armgeom import CTX, SCREEN_WORDS, Layout, context, geometry_blob
from phgame.render_ref import FrameStats, Geometry, project_edges, render_frame

pytestmark = [pytest.mark.emulator,
              pytest.mark.skipif(not os.environ.get("BEEBIUM_AES_SERVER"), reason="BEEBIUM_AES_SERVER not set")]
GAME_DIRPATH = Path(__file__).resolve().parents[1]
FRAMES = [0, 37, 100, 163, 249]
_stamps = iter(range(1, 1 << 30))  # each run a new frame stamp: the per-frame caches are stamped


@pytest.fixture(scope="module")
def rig(tmp_path_factory):
    from phgame.armbuild import build
    from phgame.armtime import ArmBench
    from phgame.emu import Machine
    arm = GAME_DIRPATH / "arm"
    b = build([arm / "bench" / "render.s", arm / "render.s", arm / "dirty.s", arm / "qsmul.s", arm / "udiv.s"],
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


def run_frame(rig, k, entry="project"):
    """Run a frame on the ARM -> (its stamp, the timing)."""
    bench, b, g, lay, places = rig
    stamp = next(_stamps)
    # the ARM's state between frames (the cached tests' clock, the last eye) carries over,
    # as it does when the live orbit keeps its context
    keep = bench.peek(lay.ctx + CTX["PEYE"], 16)
    ctx = bytearray(context(g, g.poses[k], stamp, places))
    ctx[CTX["PEYE"]:CTX["PEYE"] + 16] = keep
    bench.poke(lay.ctx, bytes(ctx))
    t = bench.run(b, f"{entry}_entry", f"{entry}_done", timeout=120, r10=lay.ctx, r11=lay.squares, r13=lay.stack_top)
    return stamp, t


@pytest.mark.parametrize("k", FRAMES)
def test_project_stage(rig, k, capsys):
    bench, b, g, lay, places = rig
    stamp, t = run_frame(rig, k)
    st = FrameStats()
    front, screen = project_edges(g, g.poses[k], st)
    stamps = struct.unpack(f"<{len(g.faces)}i", bench.peek(places["front"], 4 * len(g.faces)))
    assert [s == stamp for s in stamps] == front
    raw = bench.peek(places["screen"], 4 * SCREEN_WORDS * len(g.edges))
    got = {}
    for e in range(len(g.edges)):
        rec = struct.unpack_from(f"<{SCREEN_WORDS}i", raw, 4 * SCREEN_WORDS * e)
        if rec[0] == stamp:
            got[e] = (tuple(rec[1:4]), tuple(rec[4:7]))
    assert got == screen
    with capsys.disabled():
        print(f"\nframe {k}: {st.bins} bins, {st.front_faces} front faces, {st.candidate_edges} candidates, {len(screen)} on screen, "
              f"{st.projected_vertices} vertices projected: {t.seconds * 1000:.1f} ms on the ARM")


def arm_lines(bench, places) -> list[tuple]:
    (n,) = struct.unpack("<i", bench.peek(places["lines"], 4))
    raw = bench.peek(places["lines"] + 4, 4 * n)
    return [tuple(raw[4 * i:4 * i + 4]) for i in range(n)]


@pytest.mark.parametrize("k", FRAMES)
def test_render_frame(rig, k, capsys):
    """The whole frame: the ARM's lines are the reference's, in the same order."""
    bench, b, g, lay, places = rig
    _, t = run_frame(rig, k, "render")
    st = FrameStats()
    want = render_frame(g, g.poses[k], stats=st)
    assert arm_lines(bench, places) == want
    with capsys.disabled():
        print(f"\nframe {k}: {st.groups} groups, {st.samples} samples, {st.owner_tests} owner tests, "
              f"{st.lines} lines: {t.seconds * 1000:.1f} ms on the ARM")


def test_consecutive_frames(rig):
    """Frames in sequence, as the live orbit runs them: the cached tests and the ordering's seed
    carry over from frame to frame, and each frame is still the reference's."""
    bench, b, g, lay, places = rig
    for k in range(120, 131):
        run_frame(rig, k, "render")
        assert arm_lines(bench, places) == render_frame(g, g.poses[k]), k


@pytest.mark.parametrize("k", FRAMES)
def test_dirty_runs(rig, k, capsys):
    """The ARM's clear for the frame's lines is phgame.dirty's, byte for byte."""
    from phgame.dirty import cell_runs, frame_cells, runs_bytes
    bench, b, g, lay, places = rig
    run_frame(rig, k, "render")
    out = places["end"]  # scratch past the workspace
    t = bench.run(b, "dirty_entry", "dirty_done", timeout=60, r0=out, r1=0, r10=lay.ctx, r11=lay.squares,
                  r13=lay.stack_top)
    want = runs_bytes(cell_runs(frame_cells(render_frame(g, g.poses[k]))))
    assert bench.peek(out, len(want)) == want
    with capsys.disabled():
        print(f"\nframe {k}: {want[0]} runs, {t.seconds * 1000:.1f} ms on the ARM")
