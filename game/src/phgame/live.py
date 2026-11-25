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
from .flight_ref import START_ALT
from .render_ref import Geometry

GAME_DIRPATH = Path(__file__).resolve().parents[2]
GEOMETRY_FILEPATH = GAME_DIRPATH / "data" / "planetoid-1.geometry.json"
LOAD_ADDRESS = 0x8000
LAYOUT = Layout(ctx=0xC0000, stack_top=0xBFF00, work=0xC1000, geom=0xA000, squares=0x200000)
SNAPSHOT = 0x2C0000             # (session) the program's copy as loaded, for each new game: where
SNAPSHOT_END = 0x380000         # the packed program was unpacked (packing.SCRATCH), free after


FLY_START_ALT = START_ALT  # R (1.36): the demo route clears every mountain by 0.045 R; the game's start


def demo_keys(tick: int) -> int:
    """live.s demo_keys: thrust; 4 s level, 4 s left, 4 s right, in turn (25 ticks a second)."""
    from . import flight_ref as F
    phase = (tick // 100) % 3
    return F.KEY_THRUST | (F.KEY_LEFT if phase == 1 else F.KEY_RIGHT if phase == 2 else 0)


def arm_dirpath() -> Path:
    return GAME_DIRPATH / "arm"


def build_live(out_dirpath: Path, loops: int = 1, name: str = "live", extra_defines: dict | None = None,
               fly: bool = False, demo: bool = True, start_alt: float = FLY_START_ALT, quick: bool = False,
               game=None, ship=None, session: bool = False) -> ArmBinary:
    """The ARM program, rendering the orbit's poses ``loops`` times (0: for ever); with
    ``fly``, as many frames following the ship, flown by demo_keys (``demo``) or by the
    keys the host sends; the game as game_ref.new_game starts it (or ``game``, for the
    tests), its levels quick (``quick``: a raider a mothership, and Z X H the planet lost, for
    trying them out); the ship as flight_ref.Ship.start puts it at start_alt (or ``ship``).
    ``session`` (the play discs: fly, not demo, loops 0): games without end, each started
    by the host's GO after its MODE 7 screens (host/session.asm), each ended by GAME OVER,
    the program made afresh from its copy at SNAPSHOT (arm/live.s)."""
    g = Geometry.load(GEOMETRY_FILEPATH)
    places = LAYOUT.place(g)
    data_dirpath = out_dirpath / f"{name}-data"
    data_dirpath.mkdir(parents=True, exist_ok=True)
    (data_dirpath / "live-geometry.bin").write_bytes(geometry_blob(g, places))
    (data_dirpath / "live-poses.bin").write_bytes(
        b"".join(words([*p["eye"], *[x for row in p["basis"] for x in row]]) for p in g.poses))
    (data_dirpath / "live-context.bin").write_bytes(context(g, g.poses[0], 0, places))
    sources = [arm_dirpath() / "live.s", arm_dirpath() / "render.s", arm_dirpath() / "dirty.s"]
    if fly:
        from . import flight_ref as F
        F.write_asm_tables(data_dirpath)
        from .radial_ref import Radial, blob_words
        import json
        (data_dirpath / "live-flight.bin").write_bytes(words(F.block_words(ship or F.Ship.start(alt=start_alt))))
        rad = Radial.from_geometry(json.loads(GEOMETRY_FILEPATH.read_text()))
        (data_dirpath / "live-radial.bin").write_bytes(words(blob_words(rad)))
        from . import sprites as SP
        from . import humans_ref as HR
        SP.write_asm_tables(data_dirpath)
        HR.write_asm_tables(data_dirpath, HR.starts(json.loads(GEOMETRY_FILEPATH.read_text()), rad, g), rad)
        from . import motherships_ref as MS
        from . import game_ref as GR
        doc = json.loads(GEOMETRY_FILEPATH.read_text())
        MS.write_asm_tables(data_dirpath, MS.build(doc))
        from . import hud_ref as HUD
        HUD.write_asm_tables(data_dirpath, HUD.ms_centres(MS.build(doc)))
        world = GR.world_from(doc, g, rad, quick)
        GR.write_asm_tables(data_dirpath, world)
        from . import debris_ref as DR
        DR.write_asm_tables(data_dirpath, DR.segments(g))
        (data_dirpath / "live-game.bin").write_bytes(words(GR.block_words(game or GR.new_game(world))))
        sources += [arm_dirpath() / "flight.s", arm_dirpath() / "radial.s", arm_dirpath() / "sprite.s",
                    arm_dirpath() / "humans.s", arm_dirpath() / "motherships.s", arm_dirpath() / "game.s",
                    arm_dirpath() / "hud.s", arm_dirpath() / "debris.s"]
        extra_defines = {**(extra_defines or {}), "FLY": 1, "FL_KEYS": F.BLOCK["KEYS"], "FL_RADIAL": F.BLOCK["RADIAL"],
                         "G_HUMANS": GR.BLOCK["HUMANS"], "G_DEAD": GR.BLOCK["DEAD"], "G_LIVES": GR.BLOCK["LIVES"],
                         "G_SHOWN": GR.BLOCK["SHOWN"], "G_HUD": GR.BLOCK["HUD"], "CTX_TOP": CTX["TOP"], "HUD_TOP": HUD.TOP_Y16,
                         "G_PHASE": GR.BLOCK["PHASE"], "PHASE_TALLY": GR.TALLY, "G_PRESENT": GR.BLOCK["PRESENT"],
                         "CTX_LPTR": CTX["LPTR"], "CTX_FAR": CTX["FAR"], "G_GONE": GR.BLOCK["GONE"],
                         "G_MSGEOM": GR.BLOCK["MSGEOM"], "G_WHITE": GR.BLOCK["WHITE"], "MS_FAR": MS.FAR,
                         "KEY_THRUST": F.KEY_THRUST, "KEY_LEFT": F.KEY_LEFT, "KEY_RIGHT": F.KEY_RIGHT,
                         "KEY_BOMB": GR.KEY_BOMB}
        if demo:
            extra_defines["DEMO"] = 1
        if session:
            assert loops == 0 and not demo
            extra_defines.update(SESSION=1, SNAPSHOT=SNAPSHOT, G_SCORE=GR.BLOCK["SCORE"])
    defines = dict(GEOM=LAYOUT.geom, CTX=LAYOUT.ctx, STACK_TOP=LAYOUT.stack_top, SQUARES=LAYOUT.squares,
                   WORK=LAYOUT.work, WORK_END=(places["end"] + 31) & ~31, NPOSES=len(g.poses), LOOPS=loops,
                   CTX_LINES=CTX["LINES"], CTX_BYTES=CTX_BYTES, **(extra_defines or {}))
    arm = arm_dirpath()
    b = build(sources + [arm / "qsmul.s", arm / "udiv.s"], out_dirpath / name, name,
              LOAD_ADDRESS, include_dirpaths=[data_dirpath], defines=defines)
    assert b.symbols["geom_blob"] == LAYOUT.geom
    assert LOAD_ADDRESS + len(b.data) <= LAYOUT.stack_top - 0x1000, hex(LOAD_ADDRESS + len(b.data))
    if session:
        assert b.symbols["_end"] == LOAD_ADDRESS + len(b.data)
        assert SNAPSHOT + len(b.data) + 32 <= SNAPSHOT_END, hex(len(b.data))
    return b
