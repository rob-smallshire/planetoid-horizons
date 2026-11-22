"""Build ARM1 binaries for the AES: GNU as (ARM2 target) + ld + objcopy, then the ARM1 linter.

The output is a flat binary to be loaded at ``load_address`` (the file's
load and exec addresses on the disc), its ELF (for the linter, symbols and
the debugger) and a symbol map.
"""

from __future__ import annotations

import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from .arm1lint import Finding, lint_elf

AS, LD, OBJCOPY, NM = "arm-none-eabi-as", "arm-none-eabi-ld", "arm-none-eabi-objcopy", "arm-none-eabi-nm"


class LintError(RuntimeError):
    pass


class BuildError(RuntimeError):
    pass


def _run(cmd: list[str]) -> None:
    out = subprocess.run(cmd, capture_output=True, text=True)
    if out.returncode:
        raise BuildError(f"{cmd[0]} failed:\n{out.stdout}{out.stderr}")


@dataclass
class ArmBinary:
    name: str
    load_address: int
    binary_filepath: Path
    elf_filepath: Path
    symbols: dict[str, int] = field(default_factory=dict)
    warnings: list[Finding] = field(default_factory=list)

    @property
    def data(self) -> bytes:
        return self.binary_filepath.read_bytes()

    @property
    def entry(self) -> int:
        return self.symbols.get("start", self.load_address)


def build(source_filepaths: list[Path], out_dirpath: Path, name: str, load_address: int,
          include_dirpaths: list[Path] = (), allow_warnings: bool = True,
          defines: dict[str, int] | None = None) -> ArmBinary:
    out_dirpath.mkdir(parents=True, exist_ok=True)
    objects = []
    for k, src in enumerate(source_filepaths):
        obj = out_dirpath / f"{k:02d}-{Path(src).stem}.o"  # numbered: two sources may share a name
        cmd = [AS, "-mcpu=arm2", "-mfpu=softfpa", "--fatal-warnings", "-o", str(obj), str(src)]
        for inc in include_dirpaths:
            cmd += ["-I", str(inc)]
        for k, v in (defines or {}).items():
            cmd += [f"--defsym={k}={v}"]
        _run(cmd)
        objects.append(obj)
    elf = out_dirpath / f"{name}.elf"
    # one flat image: .text (code and its data), then .data and .bss, from load_address
    _run([LD, "-nostdlib", "--no-warn-rwx-segments", "-N", f"-Ttext=0x{load_address:X}",
          "-e", "start", "-o", str(elf), *map(str, objects)])
    binary = out_dirpath / f"{name}.bin"
    subprocess.run([OBJCOPY, "-O", "binary", str(elf), str(binary)], check=True)
    symbols = {}
    for line in subprocess.run([NM, str(elf)], capture_output=True, text=True, check=True).stdout.splitlines():
        parts = line.split()
        if len(parts) == 3 and not parts[2].startswith("$"):
            symbols[parts[2]] = int(parts[0], 16)
    findings = lint_elf(elf)
    errors = [f for f in findings if f.severity == "error"]
    if errors:
        raise LintError(f"{name}: not ARM1 code:\n" + "\n".join(map(str, errors)))
    warnings = [f for f in findings if f.severity == "warning"]
    if warnings and not allow_warnings:
        raise LintError(f"{name}: ARM1 warnings:\n" + "\n".join(map(str, warnings)))
    return ArmBinary(name, load_address, binary, elf, symbols, warnings)
