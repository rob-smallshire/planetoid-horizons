"""Build 6502 code for the Master (the host) with beebasm.

The source SAVEs its own binary; it is assembled in ``out_dirpath`` so the
SAVE lands there. Global labels come back from ``-d``.
"""

from __future__ import annotations

import ast
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

BEEBASM = "beebasm"


@dataclass
class HostBinary:
    name: str
    load_address: int
    binary_filepath: Path
    symbols: dict[str, int] = field(default_factory=dict)

    @property
    def data(self) -> bytes:
        return self.binary_filepath.read_bytes()

    @property
    def io_load(self) -> int:
        """The load address as a disc file's: &FFFFxxxx puts it in the host's memory."""
        return 0xFFFF0000 | self.load_address


def build(source_filepath: Path, out_dirpath: Path, binary_filename: str, defines: dict[str, int] | None = None) -> HostBinary:
    out_dirpath.mkdir(parents=True, exist_ok=True)
    cmd = [BEEBASM, "-i", str(Path(source_filepath).resolve()), "-d"]
    for k, v in (defines or {}).items():
        cmd += ["-D", f"{k}={v}"]
    out = subprocess.run(cmd, cwd=out_dirpath, capture_output=True, text=True)
    if out.returncode:
        raise RuntimeError(f"beebasm failed on {source_filepath}:\n{out.stdout}\n{out.stderr}")
    m = re.search(r"\[\{.*\}\]", out.stdout, re.S)
    symbols = {k: int(v) for k, v in ast.literal_eval(re.sub(r"(\d+)L", r"\1", m.group(0)))[0].items()} if m else {}
    binary_filepath = out_dirpath / binary_filename
    load = symbols.get("install", min(symbols.values()) if symbols else 0)
    return HostBinary(Path(binary_filename).stem, load, binary_filepath, symbols)
