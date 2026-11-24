"""Discs for the real Master 128 + AES (sent as .adl images to a Gotek).

Each disc boots with Shift-Break and runs by itself, so the person at the
machine only has to select the image and press Shift-Break, then report
what the screen shows. The same image is run in Beebium by the tests.

    uv run python -m phgame.hwdiscs        # writes build/hw/*.adl
"""

from __future__ import annotations

from pathlib import Path

from . import hostbuild
from .armbuild import build
from .disc import BOOT_EXEC, DiscFile, boot_file, make_adl
from .packing import packed_program

GAME_DIRPATH = Path(__file__).resolve().parents[2]
HW_DIRPATH = GAME_DIRPATH / "build" / "hw"


def hello_aes(out_dirpath: Path = HW_DIRPATH) -> Path:
    """Hello AES: does the Gotek read our .adl, and does SWI &11 (Exit) return to A*?

    Expected screen: the Executive's banner, then "Hello from the ARM1",
    then "Finished after 0.00 sec.", then the A* prompt.
    """
    b = build([GAME_DIRPATH / "arm" / "hello.s"], out_dirpath / "arm", "hello", 0x8000)
    return make_adl(out_dirpath / "hello-aes.adl",
                    [boot_file("*RUN HELLO"), DiscFile("HELLO", b.data, 0x8000, b.entry)],
                    title="HELLO AES", boot_option=BOOT_EXEC)


def stream_aes(out_dirpath: Path = HW_DIRPATH) -> Path:
    """Raw-Tube stream: 64 pages from the ARM to the host through R1, both sides polling.

    Expected screen, after the two *RUNs:
        HOST EOR=xx CS=&nnnn    (the EOR the host received; the time in hex centiseconds)
        ARM  EOR=xx             (the EOR the ARM sent: the same xx)
        Finished after ...
    In Beebium, xx is the same on both lines and CS is &0012 (18 cs: 22 host cycles a byte at 2 MHz).
    """
    h = hostbuild.build(GAME_DIRPATH / "host" / "hstream.asm", out_dirpath / "host", "hstream.bin")
    a = build([GAME_DIRPATH / "arm" / "stream.s"], out_dirpath / "arm", "stream", 0x8000)
    return make_adl(out_dirpath / "stream-aes.adl",
                    [boot_file("*RUN HSTREAM", "*RUN STREAM"),
                     DiscFile("HSTREAM", h.data, h.io_load, h.io_load),
                     DiscFile("STREAM", a.data, 0x8000, a.entry)],
                    title="STREAM AES", boot_option=BOOT_EXEC)


DATA_DIRPATH = GAME_DIRPATH / "data"


def recorded_stream_dirpath(out_dirpath: Path) -> Path:
    """The recorded orbit as frame.s streams it (phgame.dirty.stream), in a directory to include."""
    from .dirty import stream
    from .render_ref import read_line_lists
    dirpath = out_dirpath / "stream"
    dirpath.mkdir(parents=True, exist_ok=True)
    (dirpath / "terrain-stream.bin").write_bytes(stream(read_line_lists(DATA_DIRPATH / "terrain-mode2.bin")))
    return dirpath


def frame_aes(out_dirpath: Path = HW_DIRPATH) -> Path:
    """Terrain frames: one recorded orbit (250 frames) streamed from the ARM, drawn by the host
    in MODE 2, double-buffered in shadow RAM.

    Expected: the red terrain flies past for about 20 s, then a line at the top:
        FRAMES=&00FA CS=&nnnn   (250 frames; the time in hex centiseconds)
    In Beebium CS is &07B8 (1976 cs, 12.65 fps). Please note the CS value.
    """
    h = hostbuild.build(GAME_DIRPATH / "host" / "hframe.asm", out_dirpath / "host", "hframe.bin")
    a = build([GAME_DIRPATH / "arm" / "frame.s"], out_dirpath / "arm", "frame", 0x8000,
              include_dirpaths=[recorded_stream_dirpath(out_dirpath)])
    return make_adl(out_dirpath / "frame-aes.adl",
                    [boot_file("*RUN HFRAME", "*RUN FRAME"),
                     DiscFile("HFRAME", h.data, h.io_load, h.io_load),
                     DiscFile("FRAME", a.data, 0x8000, a.entry)],
                    title="FRAME AES", boot_option=BOOT_EXEC)


def orbit_aes(out_dirpath: Path = HW_DIRPATH) -> Path:
    """The terrain orbit of frame_aes, looping for ever: a demo. Stop it with Break."""
    h = hostbuild.build(GAME_DIRPATH / "host" / "hframe.asm", out_dirpath / "host", "hframe.bin")
    a = build([GAME_DIRPATH / "arm" / "frame.s"], out_dirpath / "arm-orbit", "orbit", 0x8000,
              include_dirpaths=[recorded_stream_dirpath(out_dirpath)], defines={"LOOPS": 0})
    return make_adl(out_dirpath / "orbit-aes.adl",
                    [boot_file("*RUN HFRAME", "*RUN ORBIT"),
                     DiscFile("HFRAME", h.data, h.io_load, h.io_load),
                     DiscFile("ORBIT", a.data, 0x8000, a.entry)],
                    title="ORBIT AES", boot_option=BOOT_EXEC)


def live_aes(out_dirpath: Path = HW_DIRPATH) -> Path:
    """The orbit rendered live by the ARM: every frame's hidden-line terrain computed on the
    ARM1 (arm/render.s) and streamed to the host, once round (250 frames).

    Expected: a pause of about a second (the ARM builds its multiply table), then the red
    terrain flies past as in frame-aes, then a line at the top:
        FRAMES=&00FA CS=&nnnn
    Please note the CS value: it is the ARM's speed that sets it now.
    """
    from .live import build_live
    h = hostbuild.build(GAME_DIRPATH / "host" / "hframe.asm", out_dirpath / "host", "hframe.bin")
    a = build_live(out_dirpath / "arm-live", loops=1, name="live")
    return make_adl(out_dirpath / "live-aes.adl",
                    [boot_file("*RUN HFRAME", "*RUN LIVE"),
                     DiscFile("HFRAME", h.data, h.io_load, h.io_load),
                     DiscFile("LIVE", a.data, a.load_address, a.entry)],
                    title="LIVE AES", boot_option=BOOT_EXEC)


def live_orbit_aes(out_dirpath: Path = HW_DIRPATH) -> Path:
    """live_aes looping for ever: a demo. Stop it with Break."""
    from .live import build_live
    h = hostbuild.build(GAME_DIRPATH / "host" / "hframe.asm", out_dirpath / "host", "hframe.bin")
    a = build_live(out_dirpath / "arm-live-orbit", loops=0, name="lorbit")
    return make_adl(out_dirpath / "live-orbit-aes.adl",
                    [boot_file("*RUN HFRAME", "*RUN LORBIT"),
                     DiscFile("HFRAME", h.data, h.io_load, h.io_load),
                     DiscFile("LORBIT", a.data, a.load_address, a.entry)],
                    title="LIVE ORBIT", boot_option=BOOT_EXEC)


def fly_aes(out_dirpath: Path = HW_DIRPATH, loops: int = 1, filename: str = "fly-aes.adl",
            start_alt: float | None = None, game=None, ship=None) -> Path:
    """The ship flying over the planetoid, the ARM working out its flight and the chase
    camera (arm/flight.s, after the browser prototype) and rendering every frame; the keys
    are the prototype's demo (thrust; 4 s level, 4 s banking left, 4 s right) until the
    host sends real ones. 250 frames, then FRAMES=&00FA CS=&nnnn (loops=0: for ever)."""
    from .live import build_live
    h = hostbuild.build(GAME_DIRPATH / "host" / "hframe.asm", out_dirpath / "host", "hframe.bin")
    from .live import FLY_START_ALT
    a = build_live(out_dirpath / "arm-fly", loops=loops, name="fly", fly=True, start_alt=start_alt or FLY_START_ALT,
                   game=game, ship=ship)
    a = packed_program(a, out_dirpath / "arm-fly" / "packed")
    return make_adl(out_dirpath / filename,
                    [boot_file(*sprite_loads(), "*RUN HFRAME", "*RUN FLY"),
                     DiscFile("HFRAME", h.data, h.io_load, h.io_load), *sprite_files(),
                     DiscFile("FLY", a.data, a.load_address, a.entry)],
                    title="FLY AES", boot_option=BOOT_EXEC)


def fly_demo_aes(out_dirpath: Path = HW_DIRPATH) -> Path:
    """fly_aes for ever: a demo. Stop it with Break."""
    return fly_aes(out_dirpath, loops=0, filename="fly-demo-aes.adl")


def play_aes(out_dirpath: Path = HW_DIRPATH, loops: int = 0, quick: bool = False,
             filename: str = "play-aes.adl") -> Path:
    """Play: Z/X bank, K/M climb/descend, Space thrust, C reverse, L fire, H the HUD (the
    prototype's keys); the levels without end. Stop with Break. quick: a raider a mothership,
    launched over 30 s, to see the levels' ends, tallies, colours and later enemies soon; and
    Z X H (H pressed while Z and X are held), attacking, loses every human at once: the
    planet lost, its beams, the break-up and the battle in space."""
    from .live import build_live
    h = hostbuild.build(GAME_DIRPATH / "host" / "hframe.asm", out_dirpath / "host", "hframe.bin")
    a = build_live(out_dirpath / ("arm-play-quick" if quick else "arm-play"), loops=loops, name="play", fly=True,
                   demo=False, quick=quick)
    a = packed_program(a, out_dirpath / ("arm-play-quick" if quick else "arm-play") / "packed")
    return make_adl(out_dirpath / filename,
                    [boot_file(*sprite_loads(), "*RUN HFRAME", "*RUN PLAY"),
                     DiscFile("HFRAME", h.data, h.io_load, h.io_load), *sprite_files(),
                     DiscFile("PLAY", a.data, a.load_address, a.entry)],
                    title="PLAY AES", boot_option=BOOT_EXEC)


def sprite_names() -> list[tuple[str, int]]:
    """The sprite files' names and their sideways RAM banks: SPRITES (bank 4, with the
    table), then SPRITE5 and on as the sprites need."""
    from .sprites import BANKS, game_sprites, host_files
    n = len(host_files(game_sprites()))
    return [("SPRITES" if k == 0 else f"SPRITE{BANKS[k]}", BANKS[k]) for k in range(n)]


def sprite_files() -> list[DiscFile]:
    """The host's sprites (phgame.sprites), a file a sideways RAM bank, for *SRLOAD."""
    from .sprites import LOAD_ADDRESS, game_sprites, host_files
    return [DiscFile(name, data, 0xFFFF0000 | LOAD_ADDRESS, 0xFFFF0000 | LOAD_ADDRESS)
            for (name, _), data in zip(sprite_names(), host_files(game_sprites()))]


def sprite_loads() -> list[str]:
    return [f"*SRLOAD {name} 8000 {bank}" for name, bank in sprite_names()]


def play_quick_aes(out_dirpath: Path = HW_DIRPATH) -> Path:
    """play_aes with quick levels: a raider a mothership, launched over 30 s (for play-testing
    the levels: levels 3 and 4, bombers and pods, come within minutes); Z X H loses the planet."""
    return play_aes(out_dirpath, quick=True, filename="play-quick-aes.adl")


DISCS = {"hello-aes": hello_aes, "stream-aes": stream_aes, "frame-aes": frame_aes, "orbit-aes": orbit_aes,
         "live-aes": live_aes, "live-orbit-aes": live_orbit_aes, "fly-aes": fly_aes, "fly-demo-aes": fly_demo_aes,
         "play-aes": play_aes, "play-quick-aes": play_quick_aes}

if __name__ == "__main__":
    for name, make in DISCS.items():
        print(make())
