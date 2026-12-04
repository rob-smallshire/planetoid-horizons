"""The release's disc image and Beebium preset, named for the version, and the disc's text files.

    uv run python -m phgame.release        # writes build/planetoid-horizons-v<version>.adl
                                           # and .beebium-preset (phgame.preset)

The disc is the play disc (hwdiscs.play_aes), which has README and LICENSE on it: text for a 40-column
*TYPE in MODE 7, its lines ending with CR.
"""

from __future__ import annotations

import shutil
import textwrap
from pathlib import Path

from ._version import __version__
from .disc import DiscFile

GAME_DIRPATH = Path(__file__).resolve().parents[2]
LICENSE_FILEPATH = GAME_DIRPATH.parent / "LICENSE"
TEXT_WIDTH = 39                         # (a line of 40 would wrap, and leave a blank one)

README = f"""\
PLANETOID HORIZONS {__version__}

For a BBC Master 128 with an ARM
Evaluation System. A Music 5000 is
optional. SHIFT-BREAK starts the game.

Save the humans from the raiders, and
drive off the motherships.

Z X    bank left, right
K M    climb, dive
SPACE  thrust      C    reverse
L      fire        TAB  smart bomb
H      scanner     P    pause
1 2    sound, music on or off
ESCAPE abandon the game

Source code and new versions:
github.com/rob-smallshire/
  planetoid-horizons

MIT licence: see *TYPE LICENSE
"""


def license_text() -> str:
    """The repository's LICENSE, its paragraphs wrapped for 40 columns."""
    paragraphs = LICENSE_FILEPATH.read_text().strip().split("\n\n")
    return "\n\n".join(textwrap.fill(" ".join(p.split()), TEXT_WIDTH) for p in paragraphs) + "\n"


def text_file(name: str, text: str) -> DiscFile:
    assert all(len(line) <= TEXT_WIDTH for line in text.split("\n")), name
    return DiscFile(name, text.replace("\n", "\r").encode("ascii"))


def text_files() -> list[DiscFile]:
    return [text_file("README", README), text_file("LICENSE", license_text())]


def main() -> None:
    from . import preset
    from .hwdiscs import play_aes
    filepath = GAME_DIRPATH / "build" / f"planetoid-horizons-v{__version__}.adl"
    shutil.copyfile(play_aes(), filepath)
    print(filepath)
    print(preset.build(filepath, filepath.with_name(f"planetoid-horizons-v{__version__}.beebium-preset")))


if __name__ == "__main__":
    main()
