"""The packed program (phgame.packing): the shuffle and the compression undo exactly; the live
program packs to about a third (under 34%). (arm/unpack.s is tested by the live discs, which are packed.)"""

import random

from phgame import packing as P


def test_shuffle_undoes():
    data = bytes(random.Random(1).randrange(256) for _ in range(4 * 1000))
    assert P.unshuffle(P.shuffle(data)) == data
    assert P.shuffle(bytes([1, 2, 3, 4] * 4)) == bytes([1] * 4 + [2] * 4 + [3] * 4 + [4] * 4)


def test_compression_undoes():
    rng = random.Random(2)
    cases = [b"", b"a", b"abcd", bytes(1000), bytes(range(256)) * 9,
             bytes(rng.randrange(256) for _ in range(5000)),
             bytes(rng.choice(b"\x00\x00\x00\xff\x01") for _ in range(20000))]
    for data in cases:
        assert P.decompress(P.compress(data)) == data, data[:16]


def test_the_live_program_packs(tmp_path):
    from phgame.live import build_live
    a = build_live(tmp_path, loops=0, name="play", fly=True, demo=False, session=True)
    packed = P.pack_image(a.data)
    assert P.unshuffle(P.decompress(packed))[:len(a.data)] == a.data
    assert len(packed) < len(a.data) * 34 // 100, (len(packed), len(a.data))
