"""Run host (6502) routines in py65, counting cycles.

The Master's CPU is a 65SC12; py65's 65C02 model has the same timings for
the instructions we use. Memory is flat: no shadow RAM, no I/O.
"""

from __future__ import annotations

from py65.devices.mpu65c02 import MPU

from .hostbuild import HostBinary

STUB = 0x1F00  # JSR target ; then the stop address


class Host6502:
    def __init__(self, *binaries: HostBinary):
        self.mpu = MPU()
        self.mem = self.mpu.memory
        for b in binaries:
            self.load(b.load_address, b.data)

    def load(self, address: int, data: bytes) -> None:
        self.mem[address:address + len(data)] = list(data)

    def call(self, address: int, a: int = 0, x: int = 0, y: int = 0, limit: int = 10_000_000) -> int:
        """JSR to ``address``; run until it returns. Returns the cycles, JSR and RTS included."""
        self.mem[STUB:STUB + 3] = [0x20, address & 0xFF, address >> 8]
        stop = STUB + 3
        m = self.mpu
        m.pc, m.a, m.x, m.y, m.sp = STUB, a, x, y, 0xFF
        start = m.processorCycles
        while m.pc != stop:
            m.step()
            if m.processorCycles - start > limit:
                raise RuntimeError(f"no return from &{address:04X} after {limit} cycles (PC &{m.pc:04X})")
        return m.processorCycles - start


def mode2_address(x: int, y: int, screen: int = 0x3000) -> int:
    return screen + (y >> 3) * 640 + (x >> 1) * 8 + (y & 7)


def mode2_pixel(mem, x: int, y: int, screen: int = 0x3000) -> int:
    b = mem[mode2_address(x, y, screen)]
    if x & 1 == 0:
        return ((b >> 4) & 8) | ((b >> 3) & 4) | ((b >> 2) & 2) | ((b >> 1) & 1)
    return ((b >> 3) & 8) | ((b >> 2) & 4) | ((b >> 1) & 2) | (b & 1)


def mode2_pixels(mem, screen: int = 0x3000) -> dict[tuple[int, int], int]:
    """Every non-black pixel of a 160 x 256 MODE 2 screen."""
    out = {}
    for y in range(256):
        for xb in range(80):
            b = mem[screen + (y >> 3) * 640 + xb * 8 + (y & 7)]
            if b:
                for x in (2 * xb, 2 * xb + 1):
                    c = mode2_pixel(mem, x, y, screen)
                    if c:
                        out[(x, y)] = c
    return out
