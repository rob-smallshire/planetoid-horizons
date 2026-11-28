"""The play discs' title screen and loader (host/loader.asm, phgame.hwdiscs.play_aes).

The disc: !BOOT runs LOADER; the ARM program is in parts that tile it exactly, each loaded
to its place, the last *RUN at the program's entry. In Beebium: booting shows the title
(screen memory is TITLE but for the bar's inside), the bar fills from the bottom, never
emptying, and is full before the keys screen (MODE 7); then SPACE, and the game runs.
"""

import os

import pytest
from oaknut.adfs import ADFS

from phgame.title import BAR, BAR_FILL_BYTES, BAR_FILL_ROWS, mode1_bytes, render

ADFS_DIRECTORY_ENTRIES = 47     # an old-map ADFS directory's room


MUSIC_SOON = 3.0                # seconds from the title shown to the music's first tick


def loader_symbols(dirpath, disc_filepath):
    """LOADER's labels, where the disc's LOADER is (the build places it as high as it goes below
    the screen; the other defines don't move them)."""
    from phgame import hostbuild
    from phgame.hwdiscs import CHUNK_BUFFER, GAME_DIRPATH, MUSIC_BANK
    at = catalogue(disc_filepath)[1]["LOADER"][0].load_address & 0xFFFF
    return hostbuild.build(GAME_DIRPATH / "host" / "loader.asm", dirpath, "loader.bin",
                           defines={"FILL_START": 0, "HFRAME_END": 0, "MUSIC_BANK": MUSIC_BANK,
                                    "BUFFER": CHUNK_BUFFER, "LOADER_ORG": at}).symbols


def catalogue(disc_filepath):
    with ADFS.from_file(str(disc_filepath), read_only=True) as adfs:
        return adfs.boot_option, {e.name: (e.stat(), e.read_bytes()) for e in adfs.root}


def test_the_parts_tile_the_program(play_disc):
    from phgame.hwdiscs import (CHUNK_BUFFER, FLIGHT_BANK, GAME_DIRPATH, MUSIC_BANK, PROGRAM_PARTS, flight_file,
                                music_file, play_sprite_files, sprite_files,
                                sprite_names)
    from phgame.live import build_live
    from phgame.packing import packed_program
    disc_filepath = play_disc.filepath                  # (conftest: built once a session)
    dirpath = disc_filepath.parent
    a = packed_program(build_live(dirpath / "again", loops=0, name="play", fly=True, demo=False, session=True),
                       dirpath / "again" / "packed")
    boot_option, files = catalogue(disc_filepath)
    assert boot_option == 3
    assert files["!BOOT"][1] == b"*RUN LOADER\r"
    assert len(files) <= ADFS_DIRECTORY_ENTRIES
    parts = sorted(n for n in files if len(n) == 3 and n[0] == "P" and n[1:].isdigit())
    assert 16 <= len(parts) <= 24 and parts == [f"P{k:02d}" for k in range(len(parts))]
    assert "PLAY" not in files
    at = a.load_address
    for n in parts:
        st, data = files[n]
        assert st.load_address == at and st.length == len(data)
        assert data == a.data[at - a.load_address:at - a.load_address + len(data)]
        at += len(data)
    assert at == a.load_address + len(a.data)
    assert files[parts[-1]][0].exec_address == a.entry
    title, loader = files["TITLE"], files["LOADER"]
    assert title[1] == mode1_bytes(render()) and title[0].load_address == 0xFFFF3000
    at = loader[0].load_address & 0xFFFF                 # (as high as it goes below the screen)
    assert loader[0].load_address == loader[0].exec_address and loader[0].load_address >> 16 == 0xFFFF
    assert at + len(loader[1]) <= 0x3000 and at + len(loader[1]) > 0x3000 - 16 - 1
    assert (files["HFRAME"][0].load_address & 0xFFFF) + len(files["HFRAME"][1]) + 2 <= at  # (+ oldwrch)
    table = loader[1][loader[1].index(b"LOAD TITLE FFFF3000\r") + 20:]   # (after the code)
    rows, steps = [], []
    while table[0] != 0xFF:
        rows.append(table[0])
        if table[1] == 0:                             # a command
            end = table.index(b"\r", 2)
            steps.append(table[2:end].decode("ascii"))
            table = table[end + 1:]
        elif table[1] == 1:                           # a copy: bank, page, pages
            steps.append(tuple(table[2:5]))
            table = table[5:]
        else:
            assert table[1] == 2                      # the music started
            steps.append("music")
            table = table[2:]
    assert table == b"\xff"
    assert rows[0] == 0 and rows == sorted(rows) and rows[-1] == BAR_FILL_ROWS > rows[-2]
    # the banks in chunks, each *LOADed to the buffer and copied into its place: the music's
    # first, then the title started, then the sprites'
    banks, music_at = {}, steps.index("music")
    for k, step in enumerate(steps[:steps.index("RUN HFRAME")]):
        if step == "music":
            continue
        if isinstance(step, tuple):
            bank, page, pages = step
            name = steps[k - 1][len("LOAD "):]
            st, data = files[name]
            assert st.load_address == 0xFFFF0000 | CHUNK_BUFFER and -(-len(data) // 256) == pages
            assert CHUNK_BUFFER + pages * 256 <= at and 0x80 <= page and page + pages <= 0xC0
            assert (bank == MUSIC_BANK) == (k < music_at)
            banks.setdefault(bank, bytearray()).extend(data)
            assert len(banks[bank]) == (page - 0x80) * 256 + len(data)   # (in order, tiling it)
        else:
            assert step.startswith("LOAD ") and isinstance(steps[k + 1], tuple)
    assert bytes(banks.pop(MUSIC_BANK)) == music_file(dirpath / "music-again").data
    assert bytes(banks.pop(FLIGHT_BANK)) == flight_file(dirpath / "flight-again").data
    assert {b: bytes(d) for b, d in banks.items()} == {   # (the enemies' screen after bank 5's)
        bank: f.data for f, (_, bank) in zip(play_sprite_files(dirpath / "enemies-again"), sprite_names())}
    assert not any(n.startswith("SRLOAD") for n in steps if isinstance(n, str))
    assert steps[steps.index("RUN HFRAME"):] == ["RUN HFRAME", *(f"LOAD {n}" for n in parts[:-1]), f"RUN {parts[-1]}"]


def bar_rows(screen: bytes) -> list[int]:
    """The bar's inside, row by row from the bottom: 1 filled (yellow, both bytes), 0 black."""
    out = []
    for y in range(BAR[3] - 2, BAR[1] + 1, -1):
        cells = [screen[(y // 8) * 640 + xb * 8 + y % 8] for xb in range(BAR_FILL_BYTES[0], BAR_FILL_BYTES[1] + 1)]
        assert cells in ([0xF0] * len(cells), [0] * len(cells)), (y, cells)
        out.append(int(cells[0] == 0xF0))
    return out


def outside_the_bar(screen: bytes) -> bytes:
    """The screen but the bar's inside (its fill rows' bytes)."""
    s = bytearray(screen)
    for y in range(BAR[1] + 2, BAR[3] - 1):
        for xb in range(BAR_FILL_BYTES[0], BAR_FILL_BYTES[1] + 1):
            s[(y // 8) * 640 + xb * 8 + y % 8] = 0
    return bytes(s)


@pytest.mark.emulator
@pytest.mark.skipif(not os.environ.get("BEEBIUM_AES_SERVER"), reason="BEEBIUM_AES_SERVER not set")
def test_the_title_while_the_game_loads(play_disc, capsys):
    """Shift-Break: the title, the bar filling, still there while the ARM unpacks; then the
    session's keys screen (MODE 7), and on SPACE the game's frames. Prints the load time, boot
    to the keys screen."""
    from phgame import hostbuild
    from phgame.emu import Machine
    from phgame.hwdiscs import GAME_DIRPATH, sprite_files, sprite_names
    disc_filepath = play_disc.filepath                  # (conftest: built once a session)
    dirpath = disc_filepath.parent
    l = loader_symbols(dirpath / "l2", disc_filepath)
    h = hostbuild.build(GAME_DIRPATH / "host" / "hframe.asm", dirpath / "h2", "hframe.bin")
    want = outside_the_bar(mode1_bytes(render()))
    with Machine(disc_filepath) as m:
        hz = m.bbc.system.clock_speed_hz or 2_000_000
        m.boot()
        c0 = m.bbc.debugger.cycle_count
        m.shift_break()
        m.bbc.debugger.run_to(l["v2"], timeout=600)          # the title loaded, not yet shown
        loading = list(m.bbc.video_ula.state.palette)
        m.bbc.debugger.run_to(l["next"], timeout=600)        # and shown
        t_title = (m.bbc.debugger.cycle_count - c0) / hz
        palette = list(m.bbc.video_ula.state.palette)
        m.bbc.debugger.ensure_running()
        filled, samples = 0, 0
        while m.host_peek(0x355, 1)[0] == 1:                           # MODE 1 until the keys' MODE 7
            screen = m.host_peek(0x3000, 0x5000)
            assert outside_the_bar(screen) == want
            rows = bar_rows(screen)
            n = sum(rows)
            assert rows == [1] * n + [0] * (BAR_FILL_ROWS - n)       # from the bottom, solid
            assert n >= filled                                       # never going back
            filled, samples = n, samples + 1
            m.run_until(lambda: False, 0.1)
            assert (m.bbc.debugger.cycle_count - c0) / hz < 150
        t_mode7 = (m.bbc.debugger.cycle_count - c0) / hz
        assert m.host_peek(0x355, 1)[0] == 7                         # the session's keys screen
        for f, (_, bank) in zip(sprite_files(), sprite_names()):      # the sprites in their banks
            assert bytes(m.bbc.memory.region(f"bank_{bank}").peek[0x8000:0x8000 + len(f.data)]) == f.data, bank
        assert filled == BAR_FILL_ROWS                               # full while the ARM unpacked
        m.run_until(lambda: False, 0.2)                              # (SPACE seen up first)
        m.bbc.keyboard.key_down(" ")                                 # SPACE: the game
        m.bbc.debugger.run_to(h.symbols["sprites_drawn"], timeout=600)   # the game's first frame
        m.bbc.debugger.ensure_running()
        m.bbc.keyboard.key_up(" ")
        f0 = m.host_peek(0x71, 2)
        m.run_until(lambda: False, 2.0)
        f1 = m.host_peek(0x71, 2)
    assert (f1[0] | f1[1] << 8) > (f0[0] | f0[1] << 8) + 10        # and it goes on
    # MODE 1: logical 0-3 all black while the picture loads, then black, red, yellow, green (MODE
    # 1's logical colour c has the ULA's palette entries with bits 3 and 1 = c)
    mode1 = lambda p: {((i >> 2) & 2) | ((i >> 1) & 1): p[i] for i in range(16)}    # noqa: E731
    assert mode1(loading) == {0: 0, 1: 0, 2: 0, 3: 0}, loading
    assert mode1(palette) == {0: 0, 1: 1, 2: 3, 3: 2}, palette
    with capsys.disabled():
        print(f"\nplay disc: the title at {t_title:.1f} s, the bar full and the keys screen at {t_mode7:.1f} s "
              f"({samples} samples)")


@pytest.mark.emulator
@pytest.mark.skipif(not os.environ.get("BEEBIUM_AES_SERVER"), reason="BEEBIUM_AES_SERVER not set")
def test_the_title_music_while_the_game_loads(play_disc):
    """The music bank loaded first (in chunks), the loader starts the title piece on the Music
    5000 (the preset fits one) within MUSIC_SOON seconds of the title shown, ticking it; HFRAME's
    install takes it over: while the ARM's program still loads (MODE 1, the bar not yet full),
    the board sounds (its field of the audio stream, both sides), and the vsync event has ticked
    the player every vsync (none lost to the loads: 50 a second of emulated time)."""
    import struct
    from phgame import hostbuild
    from phgame.emu import Machine
    from phgame.hwdiscs import GAME_DIRPATH
    dirpath = play_disc.filepath.parent
    h = hostbuild.build(GAME_DIRPATH / "host" / "hframe.asm", dirpath / "h3", "hframe.bin")
    ticks = lambda: int.from_bytes(bytes(m.host_peek(h.symbols["music_ticks"], 2)), "little")   # noqa: E731
    with Machine(play_disc.filepath) as m:
        hz = m.bbc.system.clock_speed_hz or 2_000_000
        m.boot()
        m.shift_break()
        l = loader_symbols(dirpath / "l3", play_disc.filepath)
        m.bbc.debugger.run_to(l["next"], timeout=600)                     # the title shown
        c_title = m.bbc.debugger.cycle_count
        m.bbc.debugger.ensure_running()
        m.bbc.debugger.run_to(l["tick"], timeout=600)                     # the loader's first tick
        assert (m.bbc.debugger.cycle_count - c_title) / hz < MUSIC_SOON
        m.bbc.debugger.ensure_running()
        m.bbc.debugger.run_to(h.symbols["music_event"], timeout=600)      # HFRAME's
        c0, t0 = m.bbc.debugger.cycle_count, ticks()
        m.bbc.system.set_speed_multiplier(1.0)                           # (audio streams in real time)
        m.bbc.debugger.ensure_running()
        fmt = m.bbc.audio.format
        assert fmt.source_count >= 3
        frames = []
        for chunk in m.bbc.audio.subscribe(chunk_size=1024):
            for i in range(chunk.sample_count):
                frames.append(struct.unpack_from(f"<{fmt.source_count * 2}h", chunk.samples, i * fmt.source_count * 4))
            if len(frames) >= 3 * 48000:
                break
        m.bbc.debugger.ensure_stopped()
        m.bbc.system.set_speed_multiplier(0.0)
        seconds = (m.bbc.debugger.cycle_count - c0) / hz
        assert m.host_peek(0x355, 1)[0] == 1                              # still loading: the title
        last = frames[-48000:]                                            # (the stream starts with what
        left = [f[4] for f in last]                                       # it had buffered: silence; and
        right = [f[5] for f in last]                                      # the title fades in)
        rms = lambda xs: (sum(x * x for x in xs) / len(xs)) ** 0.5        # noqa: E731
        assert rms(left) > 30 and rms(right) > 30, (rms(left), rms(right))
        assert abs((ticks() - t0) - 50 * seconds) <= 2, (ticks() - t0, seconds)
