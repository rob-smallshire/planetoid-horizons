"""Command line for the geometry lab.

    phgeom scene NAME [-o SCENE.json]                 hand-built test scenes
    phgeom scene planetoid --seed 1 [--primaries 80] [--secondaries 0] [--params JSON]
    phgeom build SCENE.json [-o OUT.brep.json] [--exact]
    phgeom validate OUT.brep.json [--rays 4000]
    phgeom gallery                                     build + validate everything into labs/out

The exact tool is found at labs/geometry/cgal/build/phbrep, or $PHBREP.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from .scene import NAMED_SCENES, Scene, generate_planetoid
from .validate import Brep, validate

LABS_DIRPATH = Path(__file__).resolve().parents[3]
OUT_DIRPATH = LABS_DIRPATH / "out"
PHBREP_FILEPATH = Path(os.environ.get("PHBREP", LABS_DIRPATH / "geometry" / "cgal" / "build" / "phbrep"))

GALLERY_PLANETOIDS = [
    ("planetoid-1", 1, {}),
    ("planetoid-2", 2, {}),
    # planetoid-1's layout and widths with lower slopes and the occasional steep peak
    ("planetoid-1-low", 1, {"primary": {"aspect": {"kind": "uniform", "min": 0.18, "max": 0.38},
                                         "tall_probability": 0.1, "tall_aspect_factor": 2.6}}),
    ("planetoid-1-s80", 1, {"secondary": {"count": 80}}),
    ("planetoid-3-s160", 3, {"primary": {"count": 110}, "secondary": {"count": 160}}),
]


def make_scene(name: str, seed: int, primaries: int | None, secondaries: int | None, params_json: str | None) -> Scene:
    if name in NAMED_SCENES:
        return NAMED_SCENES[name](seed)
    if name == "planetoid":
        params = json.loads(params_json) if params_json else {}
        if primaries is not None:
            params.setdefault("primary", {})["count"] = primaries
        if secondaries is not None:
            params.setdefault("secondary", {})["count"] = secondaries
        return generate_planetoid(seed, params)
    raise SystemExit(f"unknown scene {name!r}; choose from {', '.join([*NAMED_SCENES, 'planetoid'])}")


def build(scene_filepath: Path, brep_filepath: Path, exact: bool = False, quiet: bool = True) -> int:
    if not PHBREP_FILEPATH.exists():
        raise SystemExit(f"{PHBREP_FILEPATH} not found: build it with\n"
                         f"  cmake -S labs/geometry/cgal -B labs/geometry/cgal/build && cmake --build labs/geometry/cgal/build")
    cmd = [str(PHBREP_FILEPATH), str(scene_filepath), "-o", str(brep_filepath)]
    if exact:
        cmd.append("--exact")
    if quiet:
        cmd.append("--quiet")
    return subprocess.run(cmd).returncode


def run_validate(brep_filepath: Path, rays: int) -> bool:
    t = time.time()
    res = validate(Brep.load(brep_filepath), rays=rays)
    print(f"independent validation of {brep_filepath.name} ({time.time() - t:.1f} s):")
    print(res.format())
    print(f"  metrics: {json.dumps(res.metrics)}")
    return res.ok


def gallery(rays: int) -> int:
    OUT_DIRPATH.mkdir(exist_ok=True)
    entries = []
    scenes = [(n, f(1)) for n, f in NAMED_SCENES.items()]
    scenes += [(n, generate_planetoid(seed, params, name=n)) for n, seed, params in GALLERY_PLANETOIDS]
    all_ok = True
    for name, scene in scenes:
        scene_filepath = OUT_DIRPATH / f"{name}.scene.json"
        brep_filepath = OUT_DIRPATH / f"{name}.brep.json"
        scene.save(scene_filepath)
        print(f"== {name}")
        code = build(scene_filepath, brep_filepath)
        ok = code == 0 and run_validate(brep_filepath, rays)
        all_ok &= ok
        m = json.loads(brep_filepath.read_text())["metrics"] if brep_filepath.exists() else {}
        entries.append({
            "name": name,
            "file": f"{name}.brep.json",
            "description": scene.description,
            "valid": ok,
            "faces": m.get("faces"),
            "pyramids": len(scene.pyramids),
        })
    (OUT_DIRPATH / "index.json").write_text(json.dumps({"models": entries}, indent=1) + "\n")
    print(f"wrote {OUT_DIRPATH / 'index.json'}: {sum(e['valid'] for e in entries)}/{len(entries)} valid")
    return 0 if all_ok else 2


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="phgeom", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("scene", help="write a scene file")
    s.add_argument("name")
    s.add_argument("--seed", type=int, default=1)
    s.add_argument("--primaries", type=int)
    s.add_argument("--secondaries", type=int)
    s.add_argument("--params", help="JSON overrides of the planetoid parameters")
    s.add_argument("-o", "--output", type=Path)

    b = sub.add_parser("build", help="run the exact construction on a scene")
    b.add_argument("scene", type=Path)
    b.add_argument("-o", "--output", type=Path)
    b.add_argument("--exact", action="store_true", help="also write exact rational coordinates")
    b.add_argument("--no-validate", action="store_true")
    b.add_argument("--rays", type=int, default=4000)

    v = sub.add_parser("validate", help="independently validate a B-rep file")
    v.add_argument("brep", type=Path)
    v.add_argument("--rays", type=int, default=4000)

    g = sub.add_parser("gallery", help="build and validate all test scenes and sample planetoids into labs/out")
    g.add_argument("--rays", type=int, default=2000)

    a = ap.parse_args(argv)
    if a.cmd == "scene":
        scene = make_scene(a.name, a.seed, a.primaries, a.secondaries, a.params)
        out = a.output or OUT_DIRPATH / f"{scene.name}.scene.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        scene.save(out)
        print(out)
        return 0
    if a.cmd == "build":
        out = a.output or a.scene.with_name(a.scene.name.replace(".scene.json", "") + ".brep.json")
        code = build(a.scene, out, exact=a.exact, quiet=False)
        if code == 0 and not a.no_validate:
            return 0 if run_validate(out, a.rays) else 2
        return code
    if a.cmd == "validate":
        return 0 if run_validate(a.brep, a.rays) else 2
    if a.cmd == "gallery":
        return gallery(a.rays)
    return 1


if __name__ == "__main__":
    sys.exit(main())
