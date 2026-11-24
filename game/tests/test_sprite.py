"""The host's sprites (host/sprite.asm) in py65: every sprite, from its sideways RAM bank, at
both parities and across character rows, over a background, pixel for pixel as phgame.sprites
draws them; and the bank that was paged in is put back."""

import random
from pathlib import Path

import pytest

from phgame import hostbuild
from phgame.m6502 import Host6502, mode2_pixels
from phgame.sprites import BANK_BYTES, BANKS, LOAD_ADDRESS, SHIP_COUNT, draw, game_sprites, host_files

GAME_DIRPATH = Path(__file__).resolve().parents[1]
SPRITE_TABLE = 0x8000


@pytest.fixture(scope="module")
def cpu(tmp_path_factory):
    b = hostbuild.build(GAME_DIRPATH / "host" / "sprite_bench.asm", tmp_path_factory.mktemp("sp"), "sprite.bin")
    c = Host6502(b, banked=True)
    for bank, data in zip(BANKS, host_files(game_sprites(), SPRITE_TABLE)):
        c.mem.load_bank(bank, data)
    return c, b


def test_sprites_draw_exactly(cpu, capsys):
    c, b = cpu
    rng = random.Random(9)
    sprites = game_sprites()
    cycles = []
    for n, sp in enumerate(sprites):
        for left, top in ((40, 100), (41, 100), (80, 101 + n % 7), (17, 32), (150 - sp.w, 255 - sp.h)):
            left = min(left, 160 - sp.w - (left & 1))      # (wholly on the screen: the battle's words are wide)
            background = [rng.randrange(256) for _ in range(0x5000)]
            c.mem[0x3000:0x8000] = background
            want = mode2_pixels(c.mem)
            draw(want, sp, left, top)
            want = {k: v for k, v in want.items() if v}     # (opaque black, 8: drawn black, which is no pixel)
            c.mem[0x60 + 1], c.mem[0x60 + 2] = left, top
            c.mem[0xF4] = c.mem[0xFE30] = 7     # another bank in: put back after
            cycles.append(c.call(b.symbols["draw_sprite"], a=n))
            assert mode2_pixels(c.mem) == want, (n, left, top)
            assert c.mem.paged == 7 and c.mem[0xF4] == 7, n
    with capsys.disabled():
        ship, humans = 5 * SHIP_COUNT, 5 * (SHIP_COUNT + 15)
        print(f"\nsprites on the host: ship {min(cycles[:ship])}-{max(cycles[:ship])} cycles, "
              f"humans {min(cycles[ship:humans])}-{max(cycles[ship:humans])}, "
              f"raiders and the rest {min(cycles[humans:])}-{max(cycles[humans:])}")


def test_the_sprite_files_fit_sideways_ram():
    files = host_files(game_sprites(), SPRITE_TABLE)
    assert len(files) <= len(BANKS) and all(len(f) <= BANK_BYTES for f in files)
    assert len(files) > 1                   # (the banks really are used)
    assert LOAD_ADDRESS == SPRITE_TABLE


def test_the_ships_sprites_are_whole():
    """Each of the ship's sprites is one 4-connected set of pixels without holes (the user:
    edge-on parts must not break off or open up; labs shipmodel._solid sees to it)."""
    def flood(starts, ok, h, w):
        seen, stack = set(starts), list(starts)
        while stack:
            j, i = stack.pop()
            for y, x in ((j - 1, i), (j + 1, i), (j, i - 1), (j, i + 1)):
                if 0 <= y < h and 0 <= x < w and (y, x) not in seen and ok(y, x):
                    seen.add((y, x))
                    stack.append((y, x))
        return seen
    for n, sp in enumerate(game_sprites()[:SHIP_COUNT]):
        h, w = sp.h, sp.w
        on = {(j, i) for j in range(h) for i in range(w) if sp.px[j][i]}
        assert flood([min(on)], lambda y, x: (y, x) in on, h, w) == on, n
        border = [(j, i) for j in range(h) for i in range(w)
                  if (j in (0, h - 1) or i in (0, w - 1)) and (j, i) not in on]
        outside = flood(border, lambda y, x: (y, x) not in on, h, w)
        assert len(on) + len(outside) == h * w, n
