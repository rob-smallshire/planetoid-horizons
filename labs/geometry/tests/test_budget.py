"""The line-budget measurement."""

import json
import subprocess

import pytest

from phgeom.budget import CAMERAS, LINE_MODELS, achievable_fps, frame_cycles, measure
from phgeom.cli import PHBREP_FILEPATH
from phgeom.scene import NAMED_SCENES
from phgeom.validate import Brep

pytestmark = pytest.mark.skipif(not PHBREP_FILEPATH.exists(), reason="phbrep not built")


def test_budget_counts_are_sane(tmp_path):
    s = NAMED_SCENES["pair"]()
    sp, bp = tmp_path / "s.scene.json", tmp_path / "s.brep.json"
    s.save(sp)
    subprocess.run([str(PHBREP_FILEPATH), str(sp), "-o", str(bp), "--quiet"], check=True)
    b = Brep.load(bp)
    r = measure(b, CAMERAS["high"], circles=1, frames_per_circle=6, record=True)
    drawn = sum(1 for e in b.edges)
    for f in r.frames:
        assert 0 <= f.visible_edges <= drawn
        assert f.runs == len(f.visible_runs)
        assert all(f.line_cycles[lm.name] >= f.runs * lm.setup for lm in LINE_MODELS)
    # a closed planet always hides part of itself
    assert any(f.hidden_runs for f in r.frames)


def test_line_model_matches_hand_counts():
    m4 = LINE_MODELS[0]
    assert m4.cycles(100, 0) == m4.setup + 900  # near-horizontal: ~9 cycles/px
    assert m4.cycles(0, 100) == m4.setup + 2800  # vertical: ~28 cycles/px
    assert achievable_fps(frame_cycles(10_000, "erase by redraw")) == 50.0
