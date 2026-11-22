"""Run and time ARM routines on the emulated AES, outside the Executive.

The machine boots to the A* prompt, the ARM is stopped, a routine is poked
into RAM, registers are set, and the debugger measures the ticks (50 ns,
of the 20 MHz crystal) from one label to another. Results are read back
from registers and RAM. Nothing goes through the Tube, so this is for pure
ARM code: line set-up, projection, culling and the like.
"""

from __future__ import annotations

from dataclasses import dataclass

from .armbuild import ArmBinary
from .emu import TICK_S, Machine

ARM_MHZ = 20 / 3
S_TICKS, N_TICKS = 3, 6  # 150 ns and 300 ns cycles


@dataclass
class Timed:
    ticks: int
    registers: dict

    @property
    def seconds(self) -> float:
        return self.ticks * TICK_S

    @property
    def s_cycles(self) -> float:
        """The time in units of a sequential (150 ns) cycle."""
        return self.ticks / S_TICKS


class ArmBench:
    """A booted machine with a stopped ARM, ready to run routines."""

    def __init__(self, machine: Machine):
        self.m = machine
        self._aes_cm = machine.aes()
        self.aes = self._aes_cm.__enter__()
        self.aes.debugger.stop()
        self.ram = self.aes.memory.region("ram")

    def close(self):
        self._aes_cm.__exit__(None, None, None)

    def load(self, binary: ArmBinary) -> None:
        self.ram.bus.write(binary.load_address, binary.data)

    def poke(self, address: int, data: bytes) -> None:
        self.ram.bus.write(address, data)

    def peek(self, address: int, length: int) -> bytes:
        return bytes(self.ram.peek.read(address, length))

    def words(self, address: int, count: int) -> list[int]:
        b = self.peek(address, 4 * count)
        return [int.from_bytes(b[i:i + 4], "little") for i in range(0, len(b), 4)]

    def run(self, binary: ArmBinary, start: str, end: str, timeout: float = 30.0, **regs) -> Timed:
        """Set R15 to ``start`` and the given registers, then measure to ``end``."""
        start_pc, end_pc = binary.symbols[start], binary.symbols[end]
        self.aes.cpu.update(r15=start_pc, **regs)
        self.m.bbc.debugger.ensure_running()  # the ARM advances only while the host runs
        # Not Debugger.measure: its first leg, a run to the PC we are stopped at, never
        # reports a stop from AESulator's debugger. Count from here to the end label.
        before = self.aes.debugger.get_state().cycle_count
        end = self.aes.debugger.run_to(end_pc, skip_current=True, timeout=timeout)
        return Timed(end.cycle_count - before, dict(self.aes.cpu.registers))
