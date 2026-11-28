"""The enemies' attract screen (issue #13, phgame.enemies): its table, its packing, and its unpacker
on the 6502 (py65), as show_enemies runs it from its sideways RAM bank."""

from __future__ import annotations

from phgame import enemies as E
from phgame import game_ref as GR
from phgame.m6502 import ROMSEL, Host6502


def test_the_table():
    """The enemies' names and Planetoid's scores, the game's own, each drawn; the screen in the
    default palette's eight colours."""
    rows = E.entries()
    assert [(n, s) for n, s, _ in rows] == [("RAIDER", 150), ("BOMBER", 250), ("POD", 1000), ("SWARMER", 250),
                                            ("BAITER", 150), ("MOTHERSHIP", 2000)]
    img = E.render()
    assert img.shape == (E.H, E.W) and img.max() <= 7
    for k in range(len(rows)):                          # (something drawn at each row's art)
        cy = E.ROW_TOP + k * E.ROW_STEP
        assert img[cy - 8:cy + 8, E.SPRITE_X - 10:E.SPRITE_X + 10].any(), k
    assert GR.SCORE_RAIDER == 150


def test_the_packing():
    data = E.mode2_bytes(E.render())
    assert len(data) == 20480
    packed = E.pack(data)
    assert E.unpack(packed) == data and len(packed) < 3000
    assert E.unpack(E.pack(bytes([1, 1, 2, 0, 1, 3, 3, 3, 0, 0]))) == bytes([1, 1, 2, 0, 1, 3, 3, 3, 0, 0])


def test_the_unpacker_on_the_6502(tmp_path):
    """The bank's part (the unpacker, then the packed screen, at ENEMIES_AT) run in its bank: the
    MODE 2 screen at &3000 as mode2_bytes has it, in under 0.4 s at 2 MHz; within the bank."""
    part = E.bank_part(tmp_path)
    assert E.ENEMIES_AT + len(part) <= 0xC000
    cpu = Host6502(banked=True)
    cpu.mem.load_bank(E.ENEMIES_BANK, bytes(E.ENEMIES_AT - 0x8000) + part)
    cpu.mem[ROMSEL] = E.ENEMIES_BANK
    for a in range(0x3000, 0x8000):
        cpu.mem[a] = 0x55
    cycles = cpu.call(E.ENEMIES_AT)
    assert bytes(cpu.mem[0x3000:0x8000]) == E.mode2_bytes(E.render())
    assert cycles < 0.4 * 2_000_000, cycles
