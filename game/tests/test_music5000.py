"""The Music 5000 player (host/music5000.asm, in the music bank: phgame.m5.bank) in py65, against
its exact model (phgame.m5.sequencer.SequencePlayer), tick by tick: the board's registers as the
6502 leaves them after every tick, as the model's writes leave them; its waves; and the JIM
page register never read (on real hardware a read deselects the board)."""

from __future__ import annotations

import pytest

from phgame.m5 import bank as B
from phgame.m5 import music5000 as M
from phgame.m5 import sequencer as S
from phgame.m6502 import ROMSEL, Host6502

JIM_PAGE, JIM, JIM_COPY = 0xFCFF, 0xFD00, 0xEE


class Board:
    """The board as its writes leave it: 2K of RAM, paged through &FCFF (bit 0 ignored)."""

    def __init__(self):
        self.page = 0
        self.ram = bytearray(2048)
        self.writes = 0

    def write(self, address: int, value: int) -> None:
        if address == JIM_PAGE:
            self.page = value
        elif self.page & 0xF0 == 0x30:
            self.ram[(self.page & 0x0E) << 7 | (address & 0xFF)] = value
            self.writes += 1

    def registers(self) -> bytes:
        return bytes(self.ram[0x700:0x780])


def host(binary) -> tuple[Host6502, Board]:
    cpu = Host6502(banked=True)
    cpu.mem.load_bank(B.MUSIC_BANK, binary.data)
    cpu.mem[ROMSEL] = B.MUSIC_BANK
    board = Board()
    mem = cpu.mem
    setitem, getitem = type(mem).__setitem__, type(mem).__getitem__

    class Watched(type(mem)):
        def __setitem__(self, a, v):
            if isinstance(a, int) and (a == JIM_PAGE or JIM <= a < JIM + 256):
                board.write(a, v)
            setitem(self, a, v)

        def __getitem__(self, a):
            assert a != JIM_PAGE, "the JIM page register read"
            return getitem(self, a)

    mem.__class__ = Watched
    return cpu, board


def model_registers(registers: bytearray, writes) -> None:
    """The normal bank's registers as the model's writes leave them (the alternate bank's, a
    borrowed channel's voice's, unheard: not compared)."""
    for offset, value in writes:
        if offset < 0x80:
            registers[offset] = value


def busy_piece(ending: int = S.LOOP, shift: int = 0, ticks_per_step: float = 1.25) -> S.Piece:
    """Three voices: a bass on a repeated figure, an arpeggio with detune and quieter, a lead
    with vibrato; a conductor fading in and swelling; 3 bars, looped (or played once: ending),
    up shift semitones, ticks_per_step a step."""
    notes = []
    for bar in range(3):
        base = 36 + [0, 5, 7][bar] + shift
        for k in range(8):
            notes.append(S.Note(bar * 96 + 12 * k, bar * 96 + 12 * k + 9, base + (12 if k % 2 else 0),
                                "bass", "plucked_bass", 0, 13))
            notes.append(S.Note(bar * 96 + 12 * k, bar * 96 + 12 * k + 6, base + 24 + [0, 4, 7, 12][k % 4],
                                "arp", "harp", 8, 11, detune=2))
        notes.append(S.Note(bar * 96, bar * 96 + 90, base + 31, "lead", "violin", 0, 15))
    voices, _ = S.allocate(notes, ticks_per_step, 12, 12)
    end = 3 * 96
    return S.encode([S.voice_events(v, end) for v in voices],
                    S.conductor_events([(0, 40), (48, 0), (200, 10), (end, 0)], end), ticks_per_step, ending=ending)


def synthetic():
    """Stratagem's orchestra, and pieces built of busy_piece: a looped one with an attack layer
    (its last voice), one of three sections, two stingers (played once)."""
    from phgame.m5.score import Compiled
    S.use_orchestra(M.STRATAGEM_WAVES, M.STRATAGEM_INSTRUMENTS)
    looped = busy_piece(ticks_per_step=2)              # (x1.5 still a tick a step at least)
    layers = [0] * (len(looped.voices) - 1) + [1]
    return {"looped": Compiled("looped", [looped], True, ["attack"], layers),
            "sections": Compiled("sections", [busy_piece(S.END, k, 2) for k in (0, 3, 7)], False, ["attack"],
                                 layers, ["a", "b", "c"]),
            "catch": Compiled("catch", [busy_piece(S.END, 12)], False),
            "rescue": Compiled("rescue", [busy_piece(S.END, 14)], False)}


@pytest.fixture(scope="module")
def music_bank(tmp_path_factory):
    S.use_orchestra(M.STRATAGEM_WAVES, M.STRATAGEM_INSTRUMENTS)
    pieces = {"scale": S.scale_piece(), "test": busy_piece()}
    return B.build(tmp_path_factory.mktemp("m5"), pieces), pieces


@pytest.mark.parametrize("number,name", [(0, "scale"), (1, "test")])
def test_the_player_plays_as_its_model(music_bank, number, name):
    """m5_start (the board cleared, the waves written, the piece started), then every tick of the
    piece twice round (into its loop): the 6502's registers after each tick are the model's."""
    binary, pieces = music_bank
    S.use_orchestra(M.STRATAGEM_WAVES, M.STRATAGEM_INSTRUMENTS)
    cpu, board = host(binary)
    cpu.call(B.ENTRIES["m5_start"], x=number)
    waves = b"".join(M.WAVES.values())
    assert bytes(board.ram[:len(waves)]) == waves and not any(board.ram[len(waves):0x700])
    player = S.SequencePlayer(pieces[name])
    want = bytearray(board.registers())                 # (as m5_start left them: running, silent)
    for tick in range(2 * player.ticks() + 5):
        cpu.call(B.ENTRIES["m5_tick"])
        model_registers(want, player.tick())
        assert board.registers() == bytes(want), f"{name}: tick {tick}"
    assert cpu.mem[JIM_COPY] == 0x3E                    # (the OS's copy kept with the register)


def test_the_tick_costs(music_bank):
    """A tick's cycles over the test piece (three voices): small on average, bounded at its worst."""
    binary, pieces = music_bank
    cpu, _ = host(binary)
    cpu.call(B.ENTRIES["m5_start"], x=1)
    cycles = [cpu.call(B.ENTRIES["m5_tick"]) for _ in range(2 * S.SequencePlayer(pieces["test"]).ticks())]
    assert sum(cycles) / len(cycles) < 1500 and max(cycles) < 4000, (sum(cycles) / len(cycles), max(cycles))


def test_the_title_plays_as_its_model(tmp_path):
    """The composer's title (labs/score/title.m5, compiled by phgame.m5.score): its intro once,
    then its body looped, the 6502 as the model chained alike, through the intro, the body and
    into its loop again."""
    from phgame.m5 import score
    title = score.compile_piece("title")
    assert len(title.parts) == 2 and title.loops
    binary = B.build(tmp_path, [title])
    cpu, board = host(binary)
    cpu.call(B.ENTRIES["m5_start"], x=0)
    want = bytearray(board.registers())
    intro, body = (S.SequencePlayer(p) for p in title.parts)
    player = intro
    ticks = intro.ticks() + 2 * body.ticks() + 5
    for tick in range(ticks):
        cpu.call(B.ENTRIES["m5_tick"])
        model_registers(want, player.tick())
        if player is intro and not player.voices:
            player = body
        assert board.registers() == bytes(want), f"tick {tick}"


def test_the_fade_as_its_model(tmp_path):
    """The title faded out (m5_fade, issue #2: as SPACE starts a game), the 6502 as BankModel,
    register for register: FADE_STEP steps quieter a tick more, every channel silent within 43
    ticks (0.86 s), the piece ticking on; started again, it is heard again."""
    from phgame.m5 import score
    title = score.compile_piece("title")
    binary = B.build(tmp_path, [title])
    cpu, board = host(binary)
    cpu.call(B.ENTRIES["m5_start"], x=0)
    model = B.BankModel.of([title])
    model.play(0)
    want = bytearray(board.registers())
    loud = []
    for tick in range(700):
        if tick == 300:
            cpu.call(B.ENTRIES["m5_fade"])
            model.fade()
        if tick == 600:                                 # (afresh: the model has no board to clear)
            cpu.call(B.ENTRIES["m5_start"], x=0)
            model = B.BankModel.of([title])
            model.play(0)
            want = bytearray(board.registers())
        cpu.call(B.ENTRIES["m5_tick"])
        model_registers(want, model.tick())
        assert board.registers() == bytes(want), f"tick {tick}"
        loud.append(max(board.registers()[0x60:0x70]))
    assert max(loud[200:300]) > 0 and max(loud[300 + 43:600]) == 0 and max(loud[600:]) > 0, loud[290:350]
    assert -(-129 // B.FADE_STEP) == 43


def test_the_layer_and_tempo_as_the_model(tmp_path):
    """A piece with a layer (its last voice), the layer and the fast tempo (x1.5) switched on
    and off at odd ticks: the 6502's registers after every tick as the model's (BankModel): the
    layer fading in in 4 ticks and out over 273, the clock faster while fast. (No piece of the
    game's has a layer now; the player keeps them.)"""
    looped = synthetic()["looped"]
    binary = B.build(tmp_path, [looped])
    cpu, board = host(binary)
    cpu.call(B.ENTRIES["m5_start"], x=0)
    want = bytearray(board.registers())
    model = B.BankModel.of([looped])
    model.play(0)
    layer = len(looped.voice_layers) - 1
    schedule = [(0, 0), (101, 1), (403, 0), (811, 1), (900, 0)]
    heard = []
    for tick in range(1300):
        on = next(o for t, o in reversed(schedule) if tick >= t)
        cpu.call(B.ENTRIES["m5_tick"], a=on, y=on)
        model_registers(want, model.tick(on, on))
        assert board.registers() == bytes(want), f"tick {tick}"
        heard.append(board.registers()[0x60 + layer])
    assert max(heard[:100]) == 0 and max(heard[110:400]) > 0 and max(heard[700:811]) == 0


def test_the_bank_as_its_model(tmp_path):
    """Sections and stingers (none in the game now; the bank keeps them), the 6502 as
    BankModel, register for register, every tick: the sections followed by others at random
    (never the same twice running), a layer switched on and off; a catch cutting in (fading
    out, then it at its own tempo, fast or not), a rescue cutting the catch, and at the
    stinger's end a section; the board's frequencies kept across every join."""
    p = synthetic()
    pieces = [p["sections"], p["catch"], p["rescue"]]
    binary = B.build(tmp_path, pieces, stingers=("catch", "rescue"), resume="sections")
    model = B.BankModel.of(pieces, stingers=("catch", "rescue"), resume="sections")
    cpu, board = host(binary)
    cpu.call(B.ENTRIES["m5_start"], x=0)
    model.play(0)
    want = bytearray(board.registers())
    played, stings = [], {700: 1, 1500: 1, 1560: 2}
    for tick in range(4000):
        on = 1 if 300 <= tick < 1300 or 2500 <= tick < 2600 else 0
        if tick in stings:
            cpu.call(B.ENTRIES["m5_sting"], x=stings[tick])
            model.sting(stings[tick])
        cpu.call(B.ENTRIES["m5_tick"], a=on, y=on)
        model_registers(want, model.tick(on, on))
        assert board.registers() == bytes(want), f"tick {tick}"
        assert cpu.mem[binary.symbols["m5_part"]] == model.part
        if not played or played[-1] != model.part:
            played.append(model.part)
    labels = [model.parts[k].label for k in played]
    assert labels.count("catch") == 2 and labels.count("rescue") == 1, labels
    k = labels.index("rescue")
    assert labels[k - 1] == "catch" and labels[k + 1].startswith("sections"), labels   # (the catch cut)
    sections = [k for k in played if model.parts[k].group_count > 1]
    assert len(set(sections)) == 3 and all(a != b for a, b in zip(sections, sections[1:])), labels


def closeness(tick: int) -> int:
    """An approach to a mothership and the retreat: far, rising to overhead, falling away."""
    if tick < 100:
        return 0
    if tick < 1100:
        return min(63, (tick - 100) // 8)
    return max(0, 63 - (tick - 1100) // 6)


def test_the_throb_as_its_model(tmp_path):
    """The game's bank (the title, flight's silence, the battle's) and its throb on channels 16,
    14 and 15, its own, as the closeness rises to overhead and falls away: the 6502 as
    BankModel, register for register, every tick; the two extra channels silent below 60% close
    and in from there; all three silent again, far."""
    from phgame.hwdiscs import MUSIC_PIECES, music_throb
    from phgame.m5 import score
    pieces = [score.silence(n) if n == "flight" else score.compile_piece(n) for n in MUSIC_PIECES]
    throb = music_throb()
    binary = B.build(tmp_path, pieces, throb=throb)
    model = B.BankModel.of(pieces, throb=throb)
    cpu, board = host(binary)
    cpu.call(B.ENTRIES["m5_start"], x=1)
    model.play(1)
    want = bytearray(board.registers())
    loudest, extra = 0, {}
    for tick in range(2200):
        near = closeness(tick)
        cpu.call(B.ENTRIES["m5_tick"], x=near)
        model_registers(want, model.tick(0, 0, near))
        assert board.registers() == bytes(want), f"tick {tick} (near {near})"
        regs = board.registers()
        loudest = max(loudest, regs[0x60 + 15])
        extra[near] = max(extra.get(near, 0), regs[0x60 + throb.sharp], regs[0x60 + throb.low])
    assert loudest > 0x70
    assert max(v for k, v in extra.items() if k <= 37) == 0 and extra[63] > 0x60   # (from 60% close)
    assert max(board.registers()[0x60 + c] for c in (15, throb.sharp, throb.low)) == 0   # (far: silent)


def test_the_borrowed_throb_as_its_model(tmp_path):
    """The throb borrowing two channels from music playing (not the game's now: the player
    keeps it): their voices' writes to the alternate bank while borrowed, unheard; given back,
    their wave, pan and pitch written again; the music ducked meanwhile."""
    looped = synthetic()["looped"]
    throb = B.Throb(15, 0, 1, M.WAVE_NUMBERS["sine"])
    binary = B.build(tmp_path, [looped], throb=throb)
    model = B.BankModel.of([looped], throb=throb)
    cpu, board = host(binary)
    cpu.call(B.ENTRIES["m5_start"], x=0)
    model.play(0)
    want = bytearray(board.registers())
    borrowed = []
    for tick in range(2200):
        near = closeness(tick)
        cpu.call(B.ENTRIES["m5_tick"], x=near)
        model_registers(want, model.tick(0, 0, near))
        assert board.registers() == bytes(want), f"tick {tick} (near {near})"
        borrowed.append(model.borrowed)
    assert any(borrowed) and not borrowed[-1]
    assert cpu.mem[binary.symbols["voice_port"]] == 0                          # (given back)


def test_the_whine_as_its_model(tmp_path):
    """The game's bank (the title, flight's silence, the battle's), its throb and its whine on
    channels 12 and 13: a carrier nearing, rising as it climbs and passing from left to right,
    then gone (shot, or its human dropped); the 6502 as BankModel, register for register, every
    tick; the two a tritone apart; silent again when it's gone."""
    from phgame.hwdiscs import MUSIC_PIECES, music_throb, music_whine
    from phgame.m5 import score
    pieces = [score.silence(n) if n == "flight" else score.compile_piece(n) for n in MUSIC_PIECES]
    throb, whine = music_throb(), music_whine()
    binary = B.build(tmp_path, pieces, throb=throb, whine=whine)
    model = B.BankModel.of(pieces, throb=throb, whine=whine)
    cpu, board = host(binary)
    cpu.call(B.ENTRIES["m5_start"], x=1)
    model.play(1)
    want = bytearray(board.registers())
    loudest, pans = 0, set()
    for tick in range(900):
        k = 0 if tick < 50 or tick >= 800 else min(63, (tick - 50) // 5)
        carrier = (k, min(63, tick // 12), min(6, tick // 110))
        for i, v in enumerate(carrier):
            cpu.mem[B.WHINE_AT + i] = v
        cpu.call(B.ENTRIES["m5_tick"], x=closeness(tick) // 2)
        model_registers(want, model.tick(0, 0, closeness(tick) // 2, carrier))
        assert board.registers() == bytes(want), f"tick {tick} (carrier {carrier})"
        regs = board.registers()
        loudest = max(loudest, regs[0x60 + whine.first])
        pans.add(regs[0x70 + whine.first])
    assert loudest > 0x70 and {8, 13, 0} <= pans
    assert board.registers()[0x60 + whine.first] == board.registers()[0x60 + whine.second] == 0


SAMPLE_CYCLES = 2_000_000 / M.SAMPLE_RATE        # a board sample, in the host's cycles (42.7)


def test_the_flight_plays_as_its_model(tmp_path):
    """The flight piece (game/data/score/flight.m5, on its own orchestra: bank 7's), with the
    player's extensions (labs/score/flight-player.md): through its intro, its body and into its
    loop, the 6502's registers after every tick are the model's; each one-shot's channel is
    written in the model's order (held at &FFFFFF, then its level, its frequency's low byte,
    high, then middle, then amplitude 0); and its writes are a board sample apart at least: the
    hold to the level, the last frequency byte to amplitude 0."""
    from phgame.m5 import score
    flight = score.compile_piece("flight", score.SCORE_DIRPATH / "orchestra-flight.m5")
    assert len(flight.parts) == 2 and flight.loops
    shots = {k for k, i in enumerate(M.INSTRUMENTS.values()) if i.oneshot}
    assert shots
    binary = B.build(tmp_path, [flight])
    cpu, board = host(binary)
    log = []
    write = board.write

    def logged(address, value):
        if address != JIM_PAGE and board.page == 0x3E:
            log.append((cpu.mpu.processorCycles, address & 0xFF, value))
        write(address, value)

    board.write = logged
    cpu.call(B.ENTRIES["m5_start"], x=0)
    want = bytearray(board.registers())
    intro, body = (S.SequencePlayer(p) for p in flight.parts)
    player = intro
    hits = 0
    for tick in range(intro.ticks() + body.ticks() + 50):
        log.clear()
        cycles = cpu.call(B.ENTRIES["m5_tick"])
        writes = player.tick()
        model_registers(want, writes)
        assert board.registers() == bytes(want), f"tick {tick}"
        for channel in {r & 15 for r, _ in writes}:
            state = player.voices[channel]
            if not (state.instrument and state.instrument.oneshot):
                continue
            mine = [(a, v) for _, a, v in log if a & 15 == channel]
            theirs = [(r, v) for r, v in writes if r & 15 == channel]
            assert mine == theirs, f"tick {tick}, channel {channel}"
            times = {(a, v): c for c, a, v in log if a & 15 == channel}
            if (M.AMPLITUDE + channel, 0) in times and len(theirs) >= 8:
                hits += 1
                hold = [c for c, a, v in log if a == M.FREQ_HIGH + channel and v == 0xFF][0]
                level = [c for c, a, v in log if a == M.AMPLITUDE + channel][0]
                order = [a & 0xF0 for c, a, v in log if a & 15 == channel and c > level and a & 0xF0 < 0x30]
                assert order == [M.FREQ_LOW & 0xF0, M.FREQ_HIGH & 0xF0, M.FREQ_MIDDLE & 0xF0], order
                last = [c for c, a, v in log if a == M.FREQ_MIDDLE + channel][-1]
                silence = [c for c, a, v in log if a == M.AMPLITUDE + channel][-1]
                assert level - hold > SAMPLE_CYCLES and silence - last > SAMPLE_CYCLES, (tick, channel)
        if player is intro and not player.voices:
            player = body
    assert hits > 100
