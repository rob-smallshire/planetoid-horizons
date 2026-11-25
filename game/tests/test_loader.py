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


def catalogue(disc_filepath):
    with ADFS.from_file(str(disc_filepath), read_only=True) as adfs:
        return adfs.boot_option, {e.name: (e.stat(), e.read_bytes()) for e in adfs.root}


def test_the_parts_tile_the_program(play_disc):
    from phgame.hwdiscs import GAME_DIRPATH, PROGRAM_PARTS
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
    parts = sorted(n for n in files if n.startswith("PLAY"))
    assert 16 <= len(parts) <= 24 and parts == [f"PLAY{k:02d}" for k in range(len(parts))]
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
    assert loader[0].load_address == loader[0].exec_address == 0xFFFF2D00
    assert 0x2D00 + len(loader[1]) <= 0x3000
    assert (files["HFRAME"][0].load_address & 0xFFFF) + len(files["HFRAME"][1]) + 2 <= 0x2D00  # (+ oldwrch)
    table = loader[1][loader[1].index(b"LOAD TITLE FFFF3000\r") + 20:]   # (after the code)
    rows, commands = [], []
    while table[0] != 0xFF:
        end = table.index(b"\r", 1)                   # (the rows' byte may be 13 itself)
        rows.append(table[0])
        commands.append(table[1:end].decode("ascii"))
        table = table[end + 1:]
    assert table == b"\xff"
    assert rows[0] == 0 and rows == sorted(rows) and rows[-1] == BAR_FILL_ROWS > rows[-2]
    assert commands == ["SRLOAD MUSIC 8000 6", "SRLOAD SPRITES 8000 4", "SRLOAD SPRITE5 8000 5", "RUN HFRAME",
                        *(f"LOAD {n}" for n in parts[:-1]), f"RUN {parts[-1]}"]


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
    from phgame.hwdiscs import GAME_DIRPATH
    disc_filepath = play_disc.filepath                  # (conftest: built once a session)
    dirpath = disc_filepath.parent
    l = hostbuild.build(GAME_DIRPATH / "host" / "loader.asm", dirpath / "l2", "loader.bin",
                        defines={"FILL_START": 0, "HFRAME_END": 0})
    h = hostbuild.build(GAME_DIRPATH / "host" / "hframe.asm", dirpath / "h2", "hframe.bin")
    want = outside_the_bar(mode1_bytes(render()))
    with Machine(disc_filepath) as m:
        hz = m.bbc.system.clock_speed_hz or 2_000_000
        m.boot()
        c0 = m.bbc.debugger.cycle_count
        m.shift_break()
        m.bbc.debugger.run_to(l.symbols["v2"], timeout=600)          # the title loaded, not yet shown
        loading = list(m.bbc.video_ula.state.palette)
        m.bbc.debugger.run_to(l.symbols["next"], timeout=600)        # and shown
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
    """The music bank *SRLOADed first, HFRAME's install starts the title piece on the Music 5000
    (the preset fits one): while the ARM's program still loads (MODE 1, the bar not yet full),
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
        m.bbc.debugger.run_to(h.symbols["music_event"], timeout=600)      # the first tick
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
