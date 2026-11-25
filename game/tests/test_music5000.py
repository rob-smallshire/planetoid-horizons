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


def busy_piece() -> S.Piece:
    """Three voices: a bass on a repeated figure, an arpeggio with detune and quieter, a lead
    with vibrato; a conductor fading in and swelling; 3 bars, looped."""
    notes = []
    for bar in range(3):
        base = 36 + [0, 5, 7][bar]
        for k in range(8):
            notes.append(S.Note(bar * 96 + 12 * k, bar * 96 + 12 * k + 9, base + (12 if k % 2 else 0),
                                "bass", "plucked_bass", 0, 13))
            notes.append(S.Note(bar * 96 + 12 * k, bar * 96 + 12 * k + 6, base + 24 + [0, 4, 7, 12][k % 4],
                                "arp", "harp", 8, 11, detune=2))
        notes.append(S.Note(bar * 96, bar * 96 + 90, base + 31, "lead", "violin", 0, 15))
    voices, _ = S.allocate(notes, 1.25, 12, 12)
    end = 3 * 96
    return S.encode([S.voice_events(v, end) for v in voices],
                    S.conductor_events([(0, 40), (48, 0), (200, 10), (end, 0)], end), 1.25)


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


def test_the_attack_layer_and_tempo_as_the_model(tmp_path):
    """The in-game piece (its attack layer's five voices), the layer and the fast tempo (x1.5)
    switched as the game would: off, on (fast), off again, on, at odd ticks; the 6502's
    registers after every tick as the model's (BankModel): the layer fading in in 4 ticks
    and out over 273, the clock faster while fast."""
    from phgame.m5 import score
    ingame = score.compile_piece("ingame")
    assert ingame.layers == ["attack"] and ingame.voice_layers.count(1) == 5
    attack = [c for c, layer in enumerate(ingame.voice_layers) if layer == 1]
    binary = B.build(tmp_path, [ingame])
    cpu, board = host(binary)
    cpu.call(B.ENTRIES["m5_start"], x=0)
    want = bytearray(board.registers())
    model = B.BankModel.of([ingame])
    model.play(0)
    schedule = [(0, 0), (101, 1), (403, 0), (811, 1), (900, 0)]
    heard = []
    for tick in range(1300):
        on = next(o for t, o in reversed(schedule) if tick >= t)
        cpu.call(B.ENTRIES["m5_tick"], a=on, y=on)
        model_registers(want, model.tick(on, on))
        assert board.registers() == bytes(want), f"tick {tick}"
        heard.append(max(board.registers()[0x60 + c] for c in attack))
    assert max(heard[:100]) == 0 and max(heard[110:400]) > 0 and max(heard[700:811]) == 0


def test_the_bank_as_its_model(tmp_path):
    """The game's five pieces in one bank (title, in-game, battle; the catch and rescue
    stingers), the 6502 as BankModel, register for register, every tick: the in-game piece's
    sections followed by others at random (never the same twice running), its attack switched
    on and off; a catch cutting in (fading out, then it at its own tempo, fast or not), a rescue
    cutting the catch, and at the stinger's end a fresh section; the board's frequencies kept
    across every join."""
    from phgame.m5 import score
    names = ("title", "ingame", "battle", "catch", "rescue")
    pieces = [score.compile_piece(n) for n in names]
    binary = B.build(tmp_path, pieces, stingers=("catch", "rescue"), resume="ingame")
    model = B.BankModel.of(pieces, stingers=("catch", "rescue"), resume="ingame")
    cpu, board = host(binary)
    cpu.call(B.ENTRIES["m5_start"], x=1)
    model.play(1)
    want = bytearray(board.registers())
    sections, stings = [], {700: 3, 1500: 3, 1560: 4}
    for tick in range(4000):
        on = 1 if 300 <= tick < 1300 or 2500 <= tick < 2600 else 0
        if tick in stings:
            cpu.call(B.ENTRIES["m5_sting"], x=stings[tick])
            model.sting(stings[tick])
        cpu.call(B.ENTRIES["m5_tick"], a=on, y=on)
        model_registers(want, model.tick(on, on))
        assert board.registers() == bytes(want), f"tick {tick}"
        assert cpu.mem[binary.symbols["m5_part"]] == model.part
        if not sections or sections[-1] != model.part:
            sections.append(model.part)
    labels = [model.parts[k].label for k in sections]
    assert labels.count("catch") == 2 and labels.count("rescue") == 1, labels
    k = labels.index("rescue")
    assert labels[k - 1] == "catch" and labels[k + 1].startswith("ingame"), labels   # (the catch cut)
    played = [k for k in sections if model.parts[k].group_count > 1]
    assert len(set(played)) >= 3 and all(a != b for a, b in zip(played, played[1:])), labels


def throb_of(ingame) -> "B.Throb":
    """The game's throb: channel 16, borrowing driveH's channel (sharp) and alarm's (low)."""
    from phgame.m5 import music5000 as M5
    names = ingame.voice_names
    return B.Throb(15, names.index("driveH"), names.index("alarm"), M5.WAVE_NUMBERS["moan"])


def test_the_throb_as_its_model(tmp_path):
    """The motherships' throb (channel 16) as the closeness rises to overhead and falls away, a
    catch meanwhile: the 6502 as BankModel, register for register, every tick; the music ducked;
    from 60% close, driveH's and alarm's channels borrowed (their voices' writes to the
    alternate bank, unheard) and, as it falls back, given back their own wave, pan and pitch."""
    from phgame.m5 import score
    names = ("title", "ingame", "battle", "catch", "rescue")
    pieces = [score.compile_piece(n) for n in names]
    throb = throb_of(pieces[1])
    binary = B.build(tmp_path, pieces, stingers=("catch", "rescue"), resume="ingame", throb=throb)
    model = B.BankModel.of(pieces, stingers=("catch", "rescue"), resume="ingame", throb=throb)
    cpu, board = host(binary)
    cpu.call(B.ENTRIES["m5_start"], x=1)
    model.play(1)
    want = bytearray(board.registers())
    loudest, borrowed = 0, set()
    for tick in range(2200):
        near = 0 if tick < 100 else min(63, (tick - 100) // 8) if tick < 1100 else max(0, 63 - (tick - 1100) // 6)
        if tick == 900:
            cpu.call(B.ENTRIES["m5_sting"], x=3)
            model.sting(3)
        cpu.call(B.ENTRIES["m5_tick"], a=0, y=0, x=near)
        model_registers(want, model.tick(0, 0, near))
        assert board.registers() == bytes(want), f"tick {tick} (near {near})"
        loudest = max(loudest, board.registers()[0x60 + 15])
        if model.borrowed:
            borrowed.add(tick)
    assert loudest > 0x70 and borrowed and max(borrowed) < 2100
    assert board.registers()[0x60 + 15] == 0                                    # (silent again, far)
    assert cpu.mem[binary.symbols["voice_port"] + throb.sharp] == throb.sharp   # (given back)
