"""The ARM program packed for the disc, and unpacked by arm/unpack.s as it loads.

The live program is 600-odd KB, nearly all of it tables laid out for the ARM1's speed:
32-bit words for small values (it has no halfword loads), records padded to powers of two
(it has no multiply), tables expanded from one another (docs/decisions.md). On the disc it
is packed in two steps:

1. **Shuffled** (as Blosc does): its bytes regrouped by their place in the word, all the
   words' first bytes, then all their second, third and fourth. The high bytes, mostly 0
   or &FF, then fall into long runs.
2. **Compressed** by an LZ77 in the manner of Einar Saukas's ZX0, whose decoder needs only
   shifts, adds and byte loads. One stream of bytes, in which the control bits are packed
   eight to a byte, each such byte taken from the stream when the bits run out (so
   literals and offsets' low bytes are read whole). From the start, literals; then:

   * literals: a gamma code of their count, then the bytes; next, a match (bit 0: at the
     last offset; bit 1: at a new one);
   * a match at the last offset: a gamma code of its length (1 up); next, literals (bit
     0) or a match at a new offset (bit 1);
   * a match at a new offset: a gamma code of its high part (offset - 1 >> 8, plus 1), a
     byte of its low part, a gamma code of its length less 1 (2 up); next, as above.

   A gamma code of n >= 1 (interlaced, as ZX0's): for each of n's bits below the top
   one, highest first, a 0 then that bit; then a 1. The unpacked length comes first, a
   word, and the stream ends there.
"""

from __future__ import annotations

WINDOW = 32768                  # the farthest a match reaches back
DEPTH = 64                      # candidates tried at each place (the encoder's)
LANES = 4                       # the shuffle: bytes a word


def shuffle(data: bytes) -> bytes:
    """data (a multiple of LANES long) regrouped: each word's byte 0, then each's byte 1..."""
    assert len(data) % LANES == 0
    return b"".join(data[k::LANES] for k in range(LANES))


def unshuffle(data: bytes) -> bytes:
    n = len(data) // LANES
    out = bytearray(len(data))
    for k in range(LANES):
        out[k::LANES] = data[k * n:(k + 1) * n]
    return bytes(out)


class _Writer:
    def __init__(self):
        self.out = bytearray()
        self.bit_at = -1        # the byte now taking bits
        self.mask = 0

    def bit(self, b: int) -> None:
        if self.mask == 0:
            self.bit_at = len(self.out)
            self.out.append(0)
            self.mask = 0x80
        if b:
            self.out[self.bit_at] |= self.mask
        self.mask >>= 1

    def gamma(self, n: int) -> None:
        assert n >= 1
        for k in range(n.bit_length() - 2, -1, -1):
            self.bit(0)
            self.bit((n >> k) & 1)
        self.bit(1)

    def byte(self, v: int) -> None:
        self.out.append(v)


def compress(data: bytes) -> bytes:
    """data packed (the format above; greedy, preferring a match at the last offset)."""
    n = len(data)
    w = _Writer()
    for k in range(4):
        w.byte((n >> 8 * k) & 255)
    heads: dict = {}
    prev = [-1] * n

    def insert(p: int) -> None:
        if p + 2 <= n:
            key = data[p:p + 2]
            prev[p] = heads.get(key, -1)
            heads[key] = p

    def match_len(i: int, c: int) -> int:
        length = 0
        while i + length < n and data[c + length] == data[i + length]:
            length += 1
        return length

    i, last, lits = 0, 1, []
    after = "start"             # what the last command was: start, literals, match

    def flush_literals() -> None:
        nonlocal after, lits
        if after == "match":
            w.bit(0)
        w.gamma(len(lits))
        for b in lits:
            w.byte(b)
        lits = []
        after = "literals"

    while i < n:
        rep = match_len(i, i - last) if i - last >= 0 and (lits or after == "start") else 0
        best, boff = 0, 0
        c, d = (heads.get(data[i:i + 2], -1) if i + 2 <= n else -1), 0
        while c >= 0 and i - c <= WINDOW and d < DEPTH:
            length = match_len(i, c)
            if length > best:
                best, boff = length, i - c
            c, d = prev[c], d + 1
        if rep >= 1 and lits and rep >= best - 1:
            flush_literals()
            w.bit(0)
            w.gamma(rep)
            take = rep
        elif best >= 2 and (lits or after != "start"):
            if lits:
                flush_literals()
            w.bit(1)
            w.gamma(((boff - 1) >> 8) + 1)
            w.byte((boff - 1) & 255)
            w.gamma(best - 1)
            last, take = boff, best
        else:
            insert(i)
            lits.append(data[i])
            i += 1
            continue
        after = "match"
        for p in range(i, i + take):
            insert(p)
        i += take
    if lits:
        flush_literals()
    return bytes(w.out)


def decompress(packed: bytes) -> bytes:
    """The reference decoder (arm/unpack.s does exactly this)."""
    n = int.from_bytes(packed[0:4], "little")
    pos, bits, mask = 4, 0, 0
    out = bytearray()

    def bit() -> int:
        nonlocal pos, bits, mask
        if mask == 0:
            bits, mask = packed[pos], 0x80
            pos += 1
        b = 1 if bits & mask else 0
        mask >>= 1
        return b

    def gamma() -> int:
        v = 1
        while not bit():
            v = (v << 1) | bit()
        return v

    def take_byte() -> int:
        nonlocal pos
        pos += 1
        return packed[pos - 1]

    last, state = 1, "literals"
    while len(out) < n:
        if state == "literals":
            for _ in range(gamma()):
                out.append(take_byte())
            if len(out) >= n:
                break
            state = "new" if bit() else "rep"
        if state == "rep":
            for _ in range(gamma()):
                out.append(out[-last])
        else:
            hi = gamma() - 1
            last = (hi << 8 | take_byte()) + 1
            for _ in range(gamma() + 1):
                out.append(out[-last])
        if len(out) >= n:
            break
        state = "new" if bit() else "literals"
    return bytes(out)


def pack_image(image: bytes) -> bytes:
    """An ARM program's image (padded to whole words), shuffled and compressed."""
    image = image + bytes(-len(image) % LANES)
    return compress(shuffle(image))


STUB_AT = 0x280000              # the loader and the packed program, loaded here (above the
SCRATCH = 0x2C0000              # quarter-squares table); unpacked here, then moved into place
SCRATCH_END = 0x380000          # (clear of the top of RAM, where the OS may work: 512 KB kept; was
                                # &360000 until the planet lost's tables, docs/decisions.md)


def packed_program(program, out_dirpath, name: str | None = None):
    """The program (an armbuild.ArmBinary) as the disc holds it: arm/unpack.s, at STUB_AT,
    and the program packed after it; run, it unpacks the program into place and enters
    it, as if loaded as it is."""
    from pathlib import Path
    from .armbuild import build
    image = program.data
    assert program.load_address + len(image) <= STUB_AT
    assert SCRATCH + len(image) + LANES <= SCRATCH_END, len(image)
    out_dirpath = Path(out_dirpath)
    out_dirpath.mkdir(parents=True, exist_ok=True)
    (out_dirpath / "packed.bin").write_bytes(pack_image(image))
    stub = build([Path(__file__).resolve().parents[2] / "arm" / "unpack.s"], out_dirpath,
                 name or f"{program.name}-packed", STUB_AT, include_dirpaths=[out_dirpath],
                 defines=dict(TARGET=program.load_address, ENTRY=program.entry, SCRATCH=SCRATCH))
    assert STUB_AT + len(stub.data) <= SCRATCH, len(stub.data)
    return stub
