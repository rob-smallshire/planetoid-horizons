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
MUSIC_BANK = 6                  # the music bank's sideways RAM bank (host/music.asm, phgame.m5.bank)
MUSIC_PIECES = ("title", "flight", "battle")     # its pieces, numbered in order (flight's: none,
                                                 # the flight bank's in its place)
FLIGHT_BANK = 7                 # flight's music bank: its piece, on its own orchestra and waves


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
    planet lost, its beams, the break-up and the battle in space.

    It boots to the title screen (LOADER, TITLE): the bar down its right fills as the music
    (its bank, in chunks: the title started as soon as it is in), the sprites (in chunks too),
    HFRAME and the program's parts (P00 on) load; the last part's *RUN starts
    the ARM, which unpacks the program. Then Planetoid's MODE 7 screens (host/session.asm):
    the keys and the Hall of Fame in turn until SPACE, the game (MODE 2), and at its end the
    Hall of Fame (a name entered for a score in it), and SPACE plays again."""
    from .live import build_live
    from .release import text_files
    h = hostbuild.build(GAME_DIRPATH / "host" / "hframe.asm", out_dirpath / "host", "hframe.bin")
    a = build_live(out_dirpath / ("arm-play-quick" if quick else "arm-play"), loops=loops, name="play", fly=True,
                   demo=False, quick=quick, session=loops == 0)
    a = packed_program(a, out_dirpath / ("arm-play-quick" if quick else "arm-play") / "packed")
    parts = program_parts(a)
    sprites = sprite_files()
    hframe = DiscFile("HFRAME", h.data, h.io_load, h.io_load)
    flight = flight_file(out_dirpath / "flight")
    music = music_file(out_dirpath / "music")           # (each compiled, then built: the orchestra
    music_chunks, music_steps = bank_chunks(music, "MUSIC", MUSIC_BANK)   # its own as it builds)
    flight_chunks, flight_steps = bank_chunks(flight, "FLIGHT", FLIGHT_BANK)
    sprite_chunks, sprite_steps = [], []
    for f, (_, bank) in zip(play_sprite_files(out_dirpath / "enemies"), sprite_names()):
        assert bank not in (MUSIC_BANK, FLIGHT_BANK)
        chunks, steps = bank_chunks(f, f"SPRITE{bank}", bank)
        sprite_chunks += chunks
        sprite_steps += steps
    steps = (music_steps + [(STEP_MUSIC, 0)] + sprite_steps + flight_steps
             + [(step_command("RUN HFRAME"), len(hframe.data))]
             + [(step_command(f"LOAD {p.name}"), len(p.data)) for p in parts[:-1]]
             + [(step_command(f"RUN {parts[-1].name}"), len(parts[-1].data))])
    return make_adl(out_dirpath / filename,
                    [boot_file("*RUN LOADER"), title_loader(out_dirpath, h, steps), title_file(),
                     hframe, *music_chunks, *sprite_chunks, *flight_chunks, *parts, *text_files()],
                    title="PLAY AES", boot_option=BOOT_EXEC)


PROGRAM_PARTS = 20              # the ARM program's parts on the play discs, for the loader's bar
PART_NAME = "P{:02d}"                 # (short: its loader steps sit below the screen)


def program_parts(a, parts: int = PROGRAM_PARTS, name: str = PART_NAME) -> list[DiscFile]:
    """The ARM program (packed) cut into about ``parts`` parts, whole sectors each but the
    last, each loaded to its place (the program's load address + its offset: a 32-bit
    address in the parasite, so ADFS loads it over the Tube); the last part's exec address
    is the program's entry, so *RUN of it starts the program, the rest's their own."""
    data = a.data
    step = -(-(-(-len(data) // parts)) // 256) * 256
    out = []
    for k, offset in enumerate(range(0, len(data), step)):
        address = a.load_address + offset
        out.append(DiscFile(name.format(k), data[offset:offset + step], address, address))
    out[-1].exec_address = a.entry
    return out


def title_file() -> DiscFile:
    """The title picture (phgame.title): a MODE 1 screen, loaded to &3000."""
    from .title import mode1_bytes, render
    return DiscFile("TITLE", mode1_bytes(render()), 0xFFFF3000, 0xFFFF3000)


CHUNK_BUFFER = 0x0E00           # where the loader *LOADs a bank's chunks (host/loader.asm BUFFER)
CHUNK_BYTES = 0x1D00            # a chunk's most: from BUFFER, short of the loader
STEP_COMMAND, STEP_COPY, STEP_MUSIC = b"\x00", b"\x01", b"\x02"   # the loader's steps' kinds


def step_command(command: str) -> bytes:
    """A loader step: a star command (without its star)."""
    return STEP_COMMAND + command.encode("ascii") + b"\r"


def bank_chunks(f: DiscFile, stem: str, bank: int) -> tuple[list[DiscFile], list[tuple[bytes, int]]]:
    """A sideways RAM bank's file (for &8000) as chunks of CHUNK_BYTES at most, each loaded to
    CHUNK_BUFFER (the stem and its number: MUSIC0, MUSIC1), and the loader's steps: each chunk
    *LOADed then copied into its place in the bank, a whole number of pages (*SRLOAD, a byte at
    a time, is eight times slower)."""
    assert len(f.data) <= 0x4000 and CHUNK_BYTES % 256 == 0
    files, steps = [], []
    for k, offset in enumerate(range(0, len(f.data), CHUNK_BYTES)):
        data = f.data[offset:offset + CHUNK_BYTES]
        name = f"{stem}{k}"
        files.append(DiscFile(name, data, 0xFFFF0000 | CHUNK_BUFFER, 0xFFFF0000 | CHUNK_BUFFER))
        steps += [(step_command(f"LOAD {name}"), len(data)),
                  (STEP_COPY + bytes([bank, 0x80 + offset // 256, -(-len(data) // 256)]), 0)]
    return files, steps


def title_loader(out_dirpath: Path, hframe: hostbuild.HostBinary, steps: list[tuple[bytes, int]]) -> DiscFile:
    """LOADER (host/loader.asm), its table of steps appended: (a step, the bytes it loads): a
    star command (step_command), a chunk's copy into its bank (bank_chunks) or the music
    started (STEP_MUSIC). Before each step the bar is filled in proportion to the bytes the
    steps before it load; before the last (which never returns: it starts the ARM), filled."""
    from .title import BAR, BAR_FILL_BYTES, BAR_FILL_ROWS
    xb0, xb1 = BAR_FILL_BYTES
    assert xb1 == xb0 + 1                         # (loader.asm fills two bytes a row)
    y = BAR[3] - 2                                # the bottom row of the fill
    fill_start = 0x3000 + (y // 8) * 640 + xb0 * 8 + y % 8
    defines = {"FILL_START": fill_start, "HFRAME_END": hframe.symbols["bufs_end"],
               "MUSIC_BANK": MUSIC_BANK, "BUFFER": CHUNK_BUFFER,
               "LOADER_ORG": (hframe.symbols["bufs_end"] + 15) & ~15}        # (to measure it)
    l = hostbuild.build(GAME_DIRPATH / "host" / "loader.asm", out_dirpath / "host", "loader.bin", defines)
    room = len(l.data) + sum(1 + len(step) for step, _ in steps) + 1      # (it and its table as high as
    defines["LOADER_ORG"] = (0x3000 - room) & ~0xF                       # they go below the screen: HFRAME's room
    l = hostbuild.build(GAME_DIRPATH / "host" / "loader.asm", out_dirpath / "host", "loader.bin", defines)
    assert CHUNK_BUFFER + CHUNK_BYTES <= l.load_address & 0xFFFF     # (HFRAME, over it, loads after)
    total = sum(n for _, n in steps)
    table, done = bytearray(), 0
    for k, (step, n) in enumerate(steps):
        rows = BAR_FILL_ROWS if k == len(steps) - 1 else round(BAR_FILL_ROWS * done / total)
        table += bytes([rows]) + step
        done += n
    table.append(0xFF)
    data = l.data + bytes(table)
    assert l.load_address == l.symbols["table"] - len(l.data)
    assert l.load_address + len(data) <= 0x3000, hex(l.load_address + len(data))   # below the screen
    (out_dirpath / "host" / "loader-with-table.bin").write_bytes(data)
    return DiscFile("LOADER", data, l.io_load, l.io_load)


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


def play_sprite_files(out_dirpath: Path) -> list[DiscFile]:
    """The play discs' sprite banks: sprite_files, and in ENEMIES_BANK after its sprites the
    enemies' screen's unpacker and packed picture (phgame.enemies, issue #13)."""
    from . import enemies as E
    out = []
    for f, (_, bank) in zip(sprite_files(), sprite_names()):
        if bank == E.ENEMIES_BANK:
            at = E.ENEMIES_AT - 0x8000
            assert len(f.data) <= at, (len(f.data), at)
            f = DiscFile(f.name, f.data + bytes(at - len(f.data)) + E.bank_part(out_dirpath),
                         f.load_address, f.exec_address)
        out.append(f)
    return out


def music_file(out_dirpath: Path) -> DiscFile:
    """MUSIC: the music bank (phgame.m5.bank): the Music 5000 player and the score's pieces,
    compiled from game/data/score (phgame.m5.score; the composer's labs/score, pinned): 0 the
    title, 1 flight's (none: score.silence; flight's own bank plays it, flight_file), 2 the
    battle's. (The motherships' throb and the carrier whine, music_throb and music_whine, are
    retired: flight's piece has all sixteen channels.) Loaded first, into MUSIC_BANK (in chunks:
    bank_chunks), and the title started by the loader; HFRAME's install takes it over."""
    from .m5 import bank, score
    pieces = [score.silence(name) if name == "flight" else score.compile_piece(name) for name in MUSIC_PIECES]
    b = bank.build(out_dirpath, pieces)
    return DiscFile("MUSIC", b.data, 0xFFFF8000, 0xFFFF8000)


def flight_file(out_dirpath: Path) -> DiscFile:
    """FLIGHT: flight's music bank, for FLIGHT_BANK: the player (with its extensions,
    labs/score/flight-player.md) and the flight piece (game/data/score/flight.m5) on its own
    orchestra and waves (orchestra-flight.m5), its intro once and its body looped; all sixteen
    channels its own (the throb and the carrier whine retired). host/music.asm switches to it
    for flight, and back to MUSIC_BANK for the battle and the title."""
    from .m5 import bank, score
    flight = score.compile_piece("flight", score.SCORE_DIRPATH / "orchestra-flight.m5")
    b = bank.build(out_dirpath, [flight])
    return DiscFile("MUSIC", b.data, 0xFFFF8000, 0xFFFF8000)


def music_throb():
    """The motherships' throb on channels 16 (its own), 14 (+4 cents) and 15 (an octave down):
    in flight the board is the effects' (the user dropped the in-game music), so its own."""
    from .m5 import bank, music5000
    return bank.Throb(15, 13, 14, music5000.WAVE_NUMBERS["moan"], dedicated=True)


def music_whine():
    """The carrier whine on channels 12 and 13 (flight's: the board the effects')."""
    from .m5 import bank, music5000
    return bank.Whine(11, 12, music5000.WAVE_NUMBERS["sine"])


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
