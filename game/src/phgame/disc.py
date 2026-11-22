"""Disc images for the Master 128: ADFS L (640 KB, ``.adl``), built with oaknut.

A file whose load address is in the parasite's space (below &FFFF0000) is
loaded by the host's filing system across the Tube into the AES's memory;
``*RUN`` then starts the ARM at the exec address.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from oaknut.adfs import ADFS, ADFS_L


@dataclass
class DiscFile:
    name: str  # ADFS name, without "$." (up to 10 characters)
    data: bytes
    load_address: int = 0
    exec_address: int = 0


def make_adl(disc_filepath: Path, files: list[DiscFile], title: str = "PLANETOID") -> Path:
    disc_filepath = Path(disc_filepath)
    disc_filepath.parent.mkdir(parents=True, exist_ok=True)
    if disc_filepath.exists():
        disc_filepath.unlink()  # our own build product: always rebuilt from source
    with ADFS.create_file(str(disc_filepath), ADFS_L, title=title) as adfs:
        for f in files:
            if len(f.name) > 10:
                raise ValueError(f"ADFS names are at most 10 characters: {f.name!r}")
            (adfs.root / f"$.{f.name}").write_bytes(f.data, load_address=f.load_address, exec_address=f.exec_address)
    return disc_filepath
