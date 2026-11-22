"""An ARM1 linter: rejects instructions the ARM1 does not have.

The only assembler at hand targets the ARM2 at the earliest (GNU as,
``-mcpu=arm2``). It accepts MUL and MLA, which the ARM1 lacks, and it would
accept anything else we mistakenly ask for. This linter decodes every
*instruction* word of the assembled code (data is skipped, using the ELF
mapping symbols that objdump honours) and classifies it by its bit pattern,
not by the assembler's mnemonic.

Errors (the ARM1 would trap, or do something else):

* MUL, MLA (ARM2), long multiplies (ARMv3M);
* SWP (ARM3);
* coprocessor instructions CDP, MCR, MRC, LDC, STC (ARM2's coprocessor
  interface; the ARM1 traps them as undefined);
* MRS, MSR (ARMv3), BX (ARMv4T), halfword and signed loads and stores
  (ARMv4): anything decoded as TST, TEQ, CMP or CMN without the S bit;
* LDM with the S bit and no PC in the list (loads the user registers from a
  privileged mode: ARM2 only);
* the NV condition (reserved; later architectures give it meaning).

Warnings (legal, but worth a second look):

* the undefined-instruction class, which traps;
* the ARM1's known bugs (AESulator's docs/arm1-and-aes.md, after the ARM2
  datasheet section 13.2): a flag-setting logical operation whose shifter
  carry comes from RRX (carry out is bit 0 OR bit 31) or from ROR by a
  register (a multiple of 32 gives bit 31 on the real AES);
* LDM with the S bit and writeback (the banked-base bug).
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass

LOGICAL = {0x0, 0x1, 0x8, 0x9, 0xC, 0xD, 0xE, 0xF}  # AND EOR TST TEQ ORR MOV BIC MVN: carry from the shifter


@dataclass
class Finding:
    address: int
    word: int
    severity: str  # "error" | "warning"
    message: str
    text: str = ""

    def __str__(self) -> str:
        return f"{self.severity}: {self.address:08X}: {self.word:08X}  {self.text}  -- {self.message}"


def classify(word: int) -> list[tuple[str, str]]:
    """Problems with one instruction word, as (severity, message) pairs."""
    out: list[tuple[str, str]] = []
    cond = word >> 28
    if cond == 0xF:
        out.append(("error", "NV condition (reserved; unconditional space on later ARMs)"))
    if (word & 0x0FC000F0) == 0x00000090:
        out.append(("error", "MUL/MLA: the ARM1 has no multiply instruction"))
    elif (word & 0x0F8000F0) == 0x00800090:
        out.append(("error", "long multiply (ARMv3M)"))
    elif (word & 0x0FB00FF0) == 0x01000090:
        out.append(("error", "SWP (ARM3)"))
    elif (word & 0x0E000090) == 0x00000090 and (word & 0x60):
        out.append(("error", "halfword or signed load/store (ARMv4)"))
    elif (word & 0x0C000000) == 0x00000000:
        # data processing
        opcode = (word >> 21) & 0xF
        s_bit = (word >> 20) & 1
        if opcode in (0x8, 0x9, 0xA, 0xB) and not s_bit:
            out.append(("error", "MRS/MSR/BX or other ARMv3+ form (TST/TEQ/CMP/CMN without S)"))
        elif s_bit and opcode in LOGICAL:
            immediate = (word >> 25) & 1
            if not immediate:
                shift_type = (word >> 5) & 3
                by_register = (word >> 4) & 1
                amount = (word >> 7) & 31
                if not by_register and shift_type == 3 and amount == 0:
                    out.append(("warning", "ARM1 bug: RRX carry out is bit 0 OR bit 31"))
                if by_register and shift_type == 3:
                    out.append(("warning", "ARM1: ROR by a register multiple of 32 gives carry = bit 31"))
    elif (word & 0x0E000010) == 0x06000010:
        out.append(("warning", "undefined instruction class (traps; or a register-shifted LDR/STR offset)"))
    elif (word & 0x0E000000) == 0x08000000:
        # block data transfer
        s_bit = (word >> 22) & 1
        load = (word >> 20) & 1
        writeback = (word >> 21) & 1
        pc_in_list = (word >> 15) & 1
        if s_bit and load and not pc_in_list:
            out.append(("error", "LDM of the user registers from a privileged mode (ARM2 only)"))
        if s_bit and load and writeback:
            out.append(("warning", "ARM1 bug: LDM^ with writeback can write back to the wrong bank"))
    elif (word & 0x0E000000) == 0x0C000000 or (word & 0x0F000000) == 0x0E000000:
        out.append(("error", "coprocessor instruction: the ARM1 has no coprocessor interface"))
    return out


_LINE = re.compile(r"^\s*([0-9a-f]+):\s+([0-9a-f]{8})\s+(.*)$")


def lint_elf(elf_filepath, objdump: str = "arm-none-eabi-objdump") -> list[Finding]:
    """Lint every instruction in the executable sections of an ELF file."""
    dump = subprocess.run([objdump, "-d", "-M", "reg-names-std", str(elf_filepath)],
                          capture_output=True, text=True, check=True).stdout
    findings: list[Finding] = []
    for line in dump.splitlines():
        m = _LINE.match(line)
        if not m:
            continue
        text = m.group(3).strip()
        if text.startswith(".word") or text.startswith(".byte") or text.startswith(".short"):
            continue  # data (mapping symbol $d)
        address, word = int(m.group(1), 16), int(m.group(2), 16)
        for severity, message in classify(word):
            findings.append(Finding(address, word, severity, message, text))
    return findings
