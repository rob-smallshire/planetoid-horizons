"""The host's sprites (host/sprite.asm) in py65: every ship sprite, at both parities and across
character rows, over a background, pixel for pixel as phgame.sprites draws them."""

import random
from pathlib import Path

import pytest

from phgame import hostbuild
from phgame.m6502 import Host6502, mode2_pixels
from phgame.sprites import LOAD_ADDRESS, draw, game_sprites, host_file

GAME_DIRPATH = Path(__file__).resolve().parents[1]
SPRITE_TABLE = 0x8000


@pytest.fixture(scope="module")
def cpu(tmp_path_factory):
    b = hostbuild.build(GAME_DIRPATH / "host" / "sprite_bench.asm", tmp_path_factory.mktemp("sp"), "sprite.bin")
    c = Host6502(b)
    data = host_file(game_sprites(), SPRITE_TABLE)
    c.mem[SPRITE_TABLE:SPRITE_TABLE + len(data)] = list(data)
    return c, b


def test_sprites_draw_exactly(cpu, capsys):
    c, b = cpu
    rng = random.Random(9)
    sprites = game_sprites()
    cycles = []
    for n, sp in enumerate(sprites):
        for left, top in ((40, 100), (41, 100), (80, 101 + n % 7), (17, 32), (150 - sp.w, 255 - sp.h)):
            background = [rng.randrange(256) for _ in range(0x5000)]
            c.mem[0x3000:0x8000] = background
            want = mode2_pixels(c.mem)
            draw(want, sp, left, top)
            c.mem[0x60 + 1], c.mem[0x60 + 2] = left, top
            cycles.append(c.call(b.symbols["draw_sprite"], a=n))
            assert mode2_pixels(c.mem) == want, (n, left, top)
    with capsys.disabled():
        print(f"\nsprites on the host: ship {min(cycles[:75])}-{max(cycles[:75])} cycles, "
              f"humans {min(cycles[75:150])}-{max(cycles[75:150])}, raiders {min(cycles[150:])}-{max(cycles[150:])}")


def test_the_sprite_file_fits_a_bank():
    assert len(host_file(game_sprites(), SPRITE_TABLE)) <= 0x4000
    assert LOAD_ADDRESS == SPRITE_TABLE
