"""The live orbit: the ARM renders every frame itself (arm/render.s) and streams
its lines to the host (host/hframe.asm), in place of a recorded orbit.

The geometry blob's pointers are absolute, so arm/live.s puts it at LAYOUT.geom
(just above its own short code); the workspace sits above, and the
quarter-squares table at 2 MB.
"""

from __future__ import annotations

from pathlib import Path

from .armbuild import ArmBinary, build
from .armgeom import CTX, CTX_BYTES, Layout, context, geometry_blob, words
from .render_ref import Geometry

GAME_DIRPATH = Path(__file__).resolve().parents[2]
GEOMETRY_FILEPATH = GAME_DIRPATH / "data" / "planetoid-1.geometry.json"
LOAD_ADDRESS = 0x8000
LAYOUT = Layout(ctx=0x60000, stack_top=0x5FF00, work=0x61000, geom=0xA000, squares=0x200000)


def build_live(out_dirpath: Path, loops: int = 1, name: str = "live", extra_defines: dict | None = None) -> ArmBinary:
    """The ARM program, rendering the orbit's poses ``loops`` times (0: for ever)."""
    g = Geometry.load(GEOMETRY_FILEPATH)
    places = LAYOUT.place(g)
    data_dirpath = out_dirpath / f"{name}-data"
    data_dirpath.mkdir(parents=True, exist_ok=True)
    (data_dirpath / "live-geometry.bin").write_bytes(geometry_blob(g, places))
    (data_dirpath / "live-poses.bin").write_bytes(
        b"".join(words([*p["eye"], *[x for row in p["basis"] for x in row]]) for p in g.poses))
    (data_dirpath / "live-context.bin").write_bytes(context(g, g.poses[0], 0, places))
    defines = dict(GEOM=LAYOUT.geom, CTX=LAYOUT.ctx, STACK_TOP=LAYOUT.stack_top, SQUARES=LAYOUT.squares,
                   WORK=LAYOUT.work, WORK_END=(places["end"] + 31) & ~31, NPOSES=len(g.poses), LOOPS=loops,
                   CTX_LINES=CTX["LINES"], CTX_BYTES=CTX_BYTES, **(extra_defines or {}))
    arm = GAME_DIRPATH / "arm"
    b = build([arm / "live.s", arm / "render.s", arm / "dirty.s", arm / "qsmul.s", arm / "udiv.s"], out_dirpath / name, name,
              LOAD_ADDRESS, include_dirpaths=[data_dirpath], defines=defines)
    assert b.symbols["geom_blob"] == LAYOUT.geom
    assert LOAD_ADDRESS + len(b.data) <= LAYOUT.stack_top - 0x1000, hex(LOAD_ADDRESS + len(b.data))
    return b
