"""The release's Beebium preset: the machine, the game's disc in its drive, booting by itself.

A .beebium-preset is a zip archive that Beebium imports. It holds preset.json, the disc, the ROM
that boots it (host/bootrom.asm) and thumbnail.png, the loading screen captured from the game. The
machine's own ROMs are named in it, not held: Beebium has them.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sysconfig
import tempfile
from pathlib import Path

from . import hostbuild
from ._version import __version__

GAME_DIRPATH = Path(__file__).resolve().parents[2]
MACHINE_FILEPATH = GAME_DIRPATH / "presets" / "planetoid-master-128-aes.json"   # the tests' machine too
DISC_FILENAME = "planetoid-horizons.adl"
BOOT_ROM_FILENAME = "planetoid-boot.rom"
BOOT_ROM_BANK = 8                       # (free on a Master; the game's sprites are in 4 to 7)
TITLE_SECONDS = 7                       # from power-on: the loading screen is up, its bar just begun
THUMBNAIL_BORDER = 20                   # (as Beebium's own thumbnails)


def document() -> dict:
    machine = json.loads(MACHINE_FILEPATH.read_text())
    return {
        "model": machine["model"],
        "name": "Planetoid Horizons",
        "release_date": "2026",
        "description": f"Version {__version__}: save the humans, drive off the motherships",
        "machine_description": machine["machine_description"],
        "storage": {"floppy_drives": [{"drive": 0, "image_uri": f"discs/{DISC_FILENAME}"}]},
        "sideways_bank": {"slots": [{"slot": BOOT_ROM_BANK, "type": "rom", "image_uri": f"roms/{BOOT_ROM_FILENAME}"}]},
        "extensions": machine["extensions"],
        "thumbnail_capture_delay_seconds": TITLE_SECONDS,
    }


def beebium(*args) -> None:
    """Run the beebium-server package's Master 128 command."""
    command = [str(Path(sysconfig.get_path("scripts")) / "beebium-master-128"), *map(str, args)]
    out = subprocess.run(command, capture_output=True, text=True)
    if out.returncode:
        raise RuntimeError(f"{' '.join(command)} failed:\n{out.stdout}\n{out.stderr}")


def capture_thumbnail(preset_dirpath: Path) -> None:
    """The loading screen, its 256 lines doubled to the display's shape."""
    from PIL import Image, ImageOps
    filepath = preset_dirpath / "thumbnail.png"
    beebium("capture-screenshot", "--preset", preset_dirpath, "--output", filepath, "--border", 0)
    image = Image.open(filepath).convert("RGB")
    image = image.resize((image.width, image.height * 2), Image.Resampling.NEAREST)
    ImageOps.expand(image, THUMBNAIL_BORDER).save(filepath)


def build(disc_filepath: Path, preset_filepath: Path) -> Path:
    with tempfile.TemporaryDirectory() as tmp_dirname:
        dirpath = Path(tmp_dirname) / "preset"
        (dirpath / "discs").mkdir(parents=True)
        shutil.copyfile(disc_filepath, dirpath / "discs" / DISC_FILENAME)
        hostbuild.build(GAME_DIRPATH / "host" / "bootrom.asm", dirpath / "roms", BOOT_ROM_FILENAME)
        (dirpath / "preset.json").write_text(json.dumps(document(), indent=2) + "\n")
        capture_thumbnail(dirpath)
        preset_filepath.unlink(missing_ok=True)
        beebium("export-preset", dirpath, "--output", preset_filepath)
    return preset_filepath
