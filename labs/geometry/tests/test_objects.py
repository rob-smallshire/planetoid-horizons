"""Game object shapes and the whole-scene budget."""

import subprocess

import numpy as np
import pytest

from phgeom.budget import CAMERAS
from phgeom.cli import PHBREP_FILEPATH
from phgeom.objects import MODES, human, measure_scene, mothership, octahedron, player_ship
from phgeom.scene import NAMED_SCENES
from phgeom.validate import Brep


@pytest.mark.parametrize("shape,v,e,f", [(octahedron(), 6, 12, 8), (mothership(), 16, 24, 10), (player_ship(), 7, 12, 7)])
def test_convex_shapes_are_closed_polyhedra(shape, v, e, f):
    assert (len(shape.vertices), len(shape.edges), len(shape.faces)) == (v, e, f)
    assert v - e + f == 2
    # every face is planar and wound outwards
    c = shape.vertices.mean(axis=0)
    for face in shape.faces:
        p = shape.vertices[face]
        n = np.cross(p[1] - p[0], p[2] - p[0])
        assert np.allclose((p - p[0]) @ n, 0, atol=1e-12)
        assert n @ (p[0] - c) > 0


def test_human_is_two_lines():
    assert len(human().edges) == 2 and not human().faces


def test_mode_costs():
    m5, m4, m1, m2 = MODES
    assert m4.line_cycles(80, 0) == 300 + 720  # NJ MODE 4
    assert m2.line_cycles(80, 0) > m5.line_cycles(80, 0)  # 2 px per byte costs more per step
    assert m1.playfield_clear_cycles == 2 * m5.playfield_clear_cycles


@pytest.mark.skipif(not PHBREP_FILEPATH.exists(), reason="phbrep not built")
def test_scene_budget_runs(tmp_path):
    s = NAMED_SCENES["pair"]()
    sp, bp = tmp_path / "s.scene.json", tmp_path / "s.brep.json"
    s.save(sp)
    subprocess.run([str(PHBREP_FILEPATH), str(sp), "-o", str(bp), "--quiet"], check=True)
    res = measure_scene(Brep.load(bp), CAMERAS["oblique"], "attack", frames=4)
    assert all(r.runs["ship"] > 0 for r in res)  # the ship is always in view
    assert all(r.sprites["ship"] == 1 for r in res)
