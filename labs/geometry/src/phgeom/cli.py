"""Command line for the geometry lab.

    phgeom scene NAME [-o SCENE.json]                 hand-built test scenes
    phgeom scene planetoid --seed 1 [--primaries 80] [--secondaries 0] [--params JSON]
    phgeom scene planetoid --seed 1 --min-feature 2e-3   ... and refine away small features
    phgeom build SCENE.json [-o OUT.brep.json] [--exact]
    phgeom validate OUT.brep.json [--rays 4000]
    phgeom gallery [--no-refine]                       build + validate everything into labs/out
    phgeom budget OUT.brep.json ... [--cameras low,oblique,high]   line budget for a chase camera
    phgeom video OUT.brep.json [--camera oblique] [-o orbit.mp4]  looping one-orbit video (needs ffmpeg)
    phgeom hlr OUT.brep.json [--video DIR]   score selection-only hidden-line algorithms against exact
    phgeom game-budget OUT.brep.json [--video DIR]   whole-scene budget: terrain, ship, raiders, motherships, humans
    phgeom sim OUT.brep.json [--modes mode2,mode1-rgbk,mode1-cmyk]   game-screen videos with sprites and scanner
    phgeom proto-data OUT.brep.json          data for the browser prototype (labs/prototype)
    phgeom line-lists OUT.brep.json          per-frame MODE 2 terrain line lists for the target
    phgeom game-geometry OUT.brep.json       fixed-point geometry and orbit poses for the game's renderer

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

from .refine import DEFAULT_MIN_FEATURE, DEFAULT_MIN_TURN_DEG, load_or_refine, refine
from .scene import NAMED_SCENES, Scene, generate_planetoid
from .validate import Brep, validate

LABS_DIRPATH = Path(__file__).resolve().parents[3]
OUT_DIRPATH = LABS_DIRPATH / "out"
PHBREP_FILEPATH = Path(os.environ.get("PHBREP", LABS_DIRPATH / "geometry" / "cgal" / "build" / "phbrep"))

GALLERY_PLANETOIDS = [
    ("planetoid-1", 1, {}),
    ("planetoid-2", 2, {}),
    # planetoid-1's layout with the original, steeper slopes, for comparison
    ("planetoid-1-steep", 1, {"primary": {"aspect": {"kind": "uniform", "min": 0.35, "max": 0.75},
                                           "tall_probability": 0.08, "tall_aspect_factor": 1.9}}),
]
# Secondary pyramids were dropped from the game design (docs/decisions.md);
# the generator still supports them, and the hand-built scenes pierce, graze
# and ridge still exercise them. Models built unrefined, if any:
GALLERY_UNREFINED: set[str] = set()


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
    _require_phbrep()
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


def _require_phbrep() -> None:
    if not PHBREP_FILEPATH.exists():
        raise SystemExit(f"{PHBREP_FILEPATH} not found: build it with\n"
                         f"  cmake -S labs/geometry/cgal -B labs/geometry/cgal/build && cmake --build labs/geometry/cgal/build")


def gallery(rays: int, do_refine: bool = True) -> int:
    """Hand-built scenes as they are; planetoids refined to the default
    minimum feature size (reusing stored perturbation tables)."""
    _require_phbrep()
    OUT_DIRPATH.mkdir(exist_ok=True)
    entries = []
    all_ok = True
    jobs = [(n, None, None) for n in NAMED_SCENES] + [(n, seed, params) for n, seed, params in GALLERY_PLANETOIDS]
    for name, seed, params in jobs:
        print(f"== {name}")
        scene_filepath = OUT_DIRPATH / f"{name}.scene.json"
        brep_filepath = OUT_DIRPATH / f"{name}.brep.json"
        if seed is None:
            scene = NAMED_SCENES[name](1)
            scene.save(scene_filepath)
            code = build(scene_filepath, brep_filepath)
        elif do_refine and name not in GALLERY_UNREFINED:
            result = load_or_refine(seed, params, name, OUT_DIRPATH, PHBREP_FILEPATH)
            scene, code = result.scene, 0
            print(f"  {len(result.features)} small features remain")
        else:
            scene = generate_planetoid(seed, params, name=name)
            scene.save(scene_filepath)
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


def _game_starts(brep) -> dict:
    """The prototype's starting positions (proto.starting_positions), unit directions, and the
    game's fourth mothership (from level 9), opposite the prototype's three."""
    import math
    from .proto import starting_positions
    from .radial_index import RadialIndex
    humans, motherships = starting_positions(RadialIndex(brep, 32), float(brep.raw["scene"]["reference_radius"]))
    v = [-sum(m[k] for m in motherships) for k in range(3)]
    n = math.sqrt(sum(c * c for c in v))
    return {"humans": humans, "motherships": motherships + [[c / n for c in v]]}


def _game_radial(brep, U: int, cells_per_face: int = 32, margin: float = 2e-3, samples: int = 500) -> dict:
    """The exact terrain-radius index (radial_index) for the game, in fixed point (1.14): core
    gauges, and per pyramid its 4 walls (unit) and 4 gauges; the cells' candidate lists, with
    a margin for the target's rounded directions; and sample directions with their exact
    radii (R), to test the game's queries against."""
    import numpy as np

    from .radial_index import RadialIndex
    from .rng import Rng
    ix = RadialIndex(brep, cells_per_face, margin=margin)
    q = lambda v: [int(round(float(x) * U)) for x in v]
    pyramids = [{"walls": [q(w / np.linalg.norm(w)) for w in walls], "m": [q(m) for m in ms]}
                for walls, ms in zip(ix.pyr_walls, ix.pyr_m)]
    rng = Rng(11)
    sample_list = []
    for _ in range(samples):
        d = np.array(rng.unit_vector())
        sample_list.append([[float(x) for x in d], float(ix.radius(d))])
    return {"N": ix.N, "margin": margin, "core_m": [q(m) for m in ix.core_m], "pyramids": pyramids,
            "cells_core": [ix.cells_core[f][i][j] for f in range(6) for i in range(ix.N) for j in range(ix.N)],
            "cells_pyr": [ix.cells_pyr[f][i][j] for f in range(6) for i in range(ix.N) for j in range(ix.N)],
            "samples": sample_list}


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
    s.add_argument("--min-feature", type=float, default=0.0,
                   help=f"refine away features smaller than this (units of R; e.g. {DEFAULT_MIN_FEATURE}); needs phbrep")
    s.add_argument("--min-turn", type=float, default=DEFAULT_MIN_TURN_DEG,
                   help="with --min-feature: also remove edges whose faces turn by less than this (degrees)")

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
    g.add_argument("--no-refine", action="store_true", help="skip minimum-feature-size refinement of planetoids")

    bu = sub.add_parser("budget", help="measure the per-frame line budget along chase-camera flights")
    bu.add_argument("breps", type=Path, nargs="+")
    bu.add_argument("--cameras", default="low,oblique,high")
    bu.add_argument("--circles", type=int, default=3)
    bu.add_argument("--frames", type=int, default=60, help="frames per great circle")
    bu.add_argument("--svg", type=Path, help="write the first frame of each run as SVG into this directory")

    vi = sub.add_parser("video", help="render a seamlessly looping one-orbit chase-camera video (needs ffmpeg)")
    vi.add_argument("brep", type=Path)
    vi.add_argument("--camera", default="oblique")
    vi.add_argument("--frames", type=int, default=375, help="frames per orbit")
    vi.add_argument("--fps", type=int, default=25)
    vi.add_argument("--scale", type=int, default=3, help="nearest-neighbour upscaling of the 320x256 frames")
    vi.add_argument("--seed", type=int, default=7, help="selects the great circle (as in budget)")
    vi.add_argument("-o", "--output", type=Path)

    hl = sub.add_parser("hlr", help="score selection-only hidden-line algorithms (for the ARM) against exact")
    hl.add_argument("brep", type=Path)
    hl.add_argument("--camera", default="oblique")
    hl.add_argument("--circles", type=int, default=3)
    hl.add_argument("--frames", type=int, default=60, help="frames per great circle")
    hl.add_argument("--video", type=Path, help="also render one-orbit videos of the best algorithm into DIR")
    hl.add_argument("--video-frames", type=int, default=375)
    hl.add_argument("--algorithm", default="horizon-best", help="algorithm for the videos")

    gb = sub.add_parser("game-budget", help="whole-scene line budget with ship, raiders, motherships and humans")
    gb.add_argument("brep", type=Path)
    gb.add_argument("--camera", default="oblique")
    gb.add_argument("--frames", type=int, default=120)
    gb.add_argument("--video", type=Path, help="render one-orbit attack-scenario videos in MODE 5 and MODE 2 colours")
    gb.add_argument("--video-frames", type=int, default=375)

    si = sub.add_parser("sim", help="looping game-screen videos: terrain, sprites and scanner, per screen mode")
    si.add_argument("brep", type=Path)
    si.add_argument("--camera", default="oblique")
    si.add_argument("--frames", type=int, default=375)
    si.add_argument("--modes", default="mode2,mode1-rgbk,mode1-cmyk")
    si.add_argument("--seed", type=int, default=7)
    si.add_argument("--flight", help="fly a scripted route instead of one great circle (e.g. figure8)")
    si.add_argument("-o", "--output", type=Path, default=OUT_DIRPATH)

    ll = sub.add_parser("line-lists", help="per-frame terrain line lists in MODE 2 pixels, for the game's experiments")
    ll.add_argument("brep", type=Path)
    ll.add_argument("--camera", default="oblique")
    ll.add_argument("--frames", type=int, default=250, help="frames in one orbit (it loops)")
    ll.add_argument("--algorithm", default="horizon-owner")
    ll.add_argument("-o", "--output", type=Path, default=OUT_DIRPATH / "lines" / "terrain-mode2.bin")

    gg = sub.add_parser("game-geometry", help="fixed-point geometry and orbit camera poses for the game's ARM renderer")
    gg.add_argument("brep", type=Path)
    gg.add_argument("--camera", default="oblique")
    gg.add_argument("--frames", type=int, default=250)
    gg.add_argument("--scale", type=int, default=8192, help="world units per R")
    gg.add_argument("-o", "--output", type=Path, default=OUT_DIRPATH / "game" / "planetoid-1.geometry.json")

    ss = sub.add_parser("ship-sheet", help="the ship's 3D model rendered to MODE 2 sprites: a contact sheet (needs Pillow)")
    ss.add_argument("-o", "--output", type=Path, default=OUT_DIRPATH / "ship" / "ship-sheet.png")
    gs = sub.add_parser("game-sprites", help="the prototype's sprites for the game (MODE 2, every size step and rotation)")
    gs.add_argument("-o", "--output", type=Path, default=OUT_DIRPATH / "game" / "sprites.json")

    pd = sub.add_parser("proto-data", help="export data for the browser gameplay prototype (labs/prototype)")
    pd.add_argument("brep", type=Path)
    pd.add_argument("-o", "--output", type=Path, default=OUT_DIRPATH / "proto" / "planetoid.json")

    a = ap.parse_args(argv)
    if a.cmd == "scene":
        scene = make_scene(a.name, a.seed, a.primaries, a.secondaries, a.params)
        if a.min_feature > 0:
            if a.name != "planetoid":
                raise SystemExit("--min-feature applies to procedural planetoids only")
            _require_phbrep()
            out_dirpath = (a.output.parent if a.output else OUT_DIRPATH)
            out_dirpath.mkdir(parents=True, exist_ok=True)
            result = refine(a.seed, scene.params, scene.name, out_dirpath, PHBREP_FILEPATH, a.min_feature, a.min_turn)
            print(f"{result.brep_filepath}: {'converged' if result.converged else f'{len(result.features)} small features remain'}")
            return 0 if result.converged else 2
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
        return gallery(a.rays, not a.no_refine)
    if a.cmd == "video":
        import shutil
        import tempfile

        from .budget import CAMERAS, render_orbit

        if not shutil.which("ffmpeg"):
            raise SystemExit("ffmpeg not found")
        brep = Brep.load(a.brep)
        out = a.output or OUT_DIRPATH / f"{brep.raw['name']}-{a.camera}-orbit.mp4"
        with tempfile.TemporaryDirectory() as frames_dirname:
            frames = render_orbit(brep, CAMERAS[a.camera], a.frames, frames_dirname, a.seed)
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(a.fps),
                            "-i", str(Path(frames_dirname) / "frame%05d.ppm"),
                            "-vf", f"scale=iw*{a.scale}:ih*{a.scale}:flags=neighbor",
                            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "12", str(out)], check=True)
        runs = [f.runs for f in frames]
        print(f"{out}: {len(frames)} frames, {len(frames) / a.fps:.1f} s per orbit, "
              f"{min(runs)}-{max(runs)} lines per frame (mean {sum(runs) / len(runs):.0f})")
        return 0
    if a.cmd == "hlr":
        from .budget import CAMERAS
        from .hlr import evaluate, summary

        brep = Brep.load(a.brep)
        print(summary(evaluate(brep, CAMERAS[a.camera], a.circles, a.frames)))
        if a.video:
            import tempfile

            from .budget import write_ppm
            from .hlr import diagnostic_image, drawn_image, player_image

            a.video.mkdir(parents=True, exist_ok=True)
            res = evaluate(brep, CAMERAS[a.camera], 1, a.video_frames, record=True, algorithms=[a.algorithm])
            for kind, fn in (("player", player_image), ("diagnostic", diagnostic_image), ("drawn", drawn_image)):
                out = a.video / f"{brep.raw['name']}-{a.camera}-{a.algorithm}-{kind}.mp4"
                with tempfile.TemporaryDirectory() as d:
                    for k, fr in enumerate(res):
                        write_ppm(fn(fr, a.algorithm), Path(d) / f"frame{k:05d}.ppm")
                    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "25",
                                    "-i", str(Path(d) / "frame%05d.ppm"), "-vf", "scale=iw*3:ih*3:flags=neighbor",
                                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "12", str(out)], check=True)
                print(out)
        return 0
    if a.cmd == "game-geometry":
        import json

        from .budget import CAMERAS, _look_at
        from .hlr import orbit_poses

        brep = Brep.load(a.brep)
        S, U = a.scale, 1 << 14
        R = float(brep.raw["scene"]["reference_radius"])
        cam = CAMERAS[a.camera]
        faces = []
        for f in brep.faces:
            pl = brep.planes[f["plane"]]
            src = f["source"]
            faces.append({
                "normal": [int(round(c * U)) for c in pl["normal"]],
                "offset": int(round(pl["offset"] * S)),
                "core": src["kind"] == "core",
                "pyramid": src["pyramid"] if src["kind"] != "core" else -1,
                "vertices": sorted({v for loop in f["loops"] for v in loop}),
                "edges": sorted({(le if le >= 0 else ~le) for loop in f["loop_edges"] for le in loop}),
            })
        edges = [{"v": e["v"], "faces": e["faces"],
                  "drawable": not (faces[e["faces"][0]]["core"] and faces[e["faces"][1]]["core"])} for e in brep.edges]
        poses = []
        for eye, target, up in orbit_poses(cam, R, 1, a.frames, 7):
            r, u, f = _look_at(eye, target, up)
            poses.append({"eye": [int(round(c * S)) for c in eye],
                          "basis": [[int(round(c * U)) for c in v] for v in (r, u, f)],
                          "eye_float": [float(c) for c in eye], "target_float": [float(c) for c in target],
                          "up_float": [float(c) for c in up]})
        doc = {
            "name": brep.raw["name"], "scale": S, "unit": U,
            "camera": {"hfov_deg": cam.hfov_deg, "near": cam.near, "name": a.camera},
            "vertices": [[int(round(c * S)) for c in v] for v in brep.vertices],
            "faces": faces, "edges": edges,
            "pyramids": [{"apex": [int(round(c * S)) for c in p["apex"]]} for p in brep.raw["pyramids"]],
            "poses": poses,
            "radial": _game_radial(brep, U),
            **_game_starts(brep),
        }
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(json.dumps(doc, separators=(",", ":")))
        print(f"{a.output}: {len(doc['vertices'])} vertices, {len(faces)} faces, {len(edges)} edges, {len(poses)} poses")
        return 0
    if a.cmd == "line-lists":
        from .budget import CAMERAS
        from .hlr import evaluate

        brep = Brep.load(a.brep)
        res = evaluate(brep, CAMERAS[a.camera], 1, a.frames, record=True, algorithms=[a.algorithm])
        out = bytearray()
        counts = []
        for fr in res:
            lines = []
            for p0, p1 in fr.runs[a.algorithm]["ok"] + fr.runs[a.algorithm]["false_drawn"]:
                q = []
                for x, y in (p0, p1):
                    q += [min(159, max(0, int(round((x + 1) * 80 - 0.5)))),
                          min(255, max(0, int(round((1 - y) * 128 - 0.5))))]
                lines.append(q)
            if len(lines) > 254:
                print(f"warning: {len(lines)} lines in a frame, kept 254")
                lines = lines[:254]
            counts.append(len(lines))
            out.append(len(lines))
            for q in lines:
                out += bytes(q)
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_bytes(bytes(out))
        print(f"{a.output}: {len(res)} frames, {len(out)} bytes; lines a frame: mean {sum(counts) / len(counts):.1f}, max {max(counts)}")
        return 0
    if a.cmd == "game-budget":
        from .budget import CAMERAS, write_ppm
        from .objects import measure_scene, render_scene_frame, scene_report

        brep = Brep.load(a.brep)
        res = {s: measure_scene(brep, CAMERAS[a.camera], s, frames=a.frames) for s in ("patrol", "attack")}
        print(scene_report(res))
        if a.video:
            import tempfile

            a.video.mkdir(parents=True, exist_ok=True)
            _, rec = measure_scene(brep, CAMERAS[a.camera], "attack", frames=a.video_frames, record=True)
            for mode, sx in (("MODE 5", 6), ("MODE 2", 6)):
                out = a.video / f"{brep.raw['name']}-{a.camera}-attack-{mode.replace(' ', '').lower()}.mp4"
                with tempfile.TemporaryDirectory() as d:
                    for k, fr in enumerate(rec):
                        write_ppm(render_scene_frame(fr, mode), Path(d) / f"frame{k:05d}.ppm")
                    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "25",
                                    "-i", str(Path(d) / "frame%05d.ppm"), "-vf", f"scale=iw*{sx}:ih*3:flags=neighbor",
                                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "12", str(out)], check=True)
                print(out)
        return 0
    if a.cmd == "sim":
        import tempfile

        from .budget import CAMERAS
        from .sim import MODES, simulate

        brep = Brep.load(a.brep)
        keys = a.modes.split(",")
        a.output.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as d:
            flight = None
            if a.flight:
                from .flight import route
                from .radial_index import RadialIndex

                # fly the route with the terrain-following autopilot
                flight = route(a.flight, a.seed, terrain=RadialIndex(brep, 32).radius)
            stats = simulate(brep, CAMERAS[a.camera], a.frames, Path(d), a.seed, mode_keys=keys, flight=flight)
            for mk in keys:
                sx = 1920 // MODES[mk].width // 2  # 960 pixels wide
                tag = f"-{a.flight}" if a.flight else ""
                out = a.output / f"{brep.raw['name']}-{a.camera}-sim{tag}-{mk}.mp4"
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-framerate", "25",
                                "-i", str(Path(d) / mk / "frame%05d.ppm"), "-vf", f"scale=iw*{sx}:ih*3:flags=neighbor",
                                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "12", str(out)], check=True)
                print(out)
        print(stats)
        return 0
    if a.cmd == "ship-sheet":
        import json

        from .shipmodel import contact_sheet
        doc = json.loads((Path(__file__).resolve().parents[4] / "game" / "data" / "sprites.json").read_text())
        current = [[[int(c) for c in row] for row in e["px"]]
                   for kind in ("ship", "ship-up", "ship-down") for e in doc["sprites"][kind][0]]
        a.output.parent.mkdir(parents=True, exist_ok=True)
        contact_sheet(a.output, current)
        print(a.output)
        return 0
    if a.cmd == "game-sprites":
        import json

        from .proto import sprite_set
        from .sim import ROTATIONS_DEG, SIZE_STEPS, foe_set, game_art, title_raiders
        doc = {"format": "planetoid-horizons/sprites", "palette": "0 none, 1 red, 2 green, 3 yellow, 4 blue, "
               "5 magenta, 6 cyan, 7 white, 8 opaque black", "rotations_deg": list(ROTATIONS_DEG),
               "steps": SIZE_STEPS, "sprites": sprite_set(), "foes": foe_set(),
               "title_raiders": title_raiders(), "art": {k: list(game_art(k)) for k in ("raider", "bomber")}}
        a.output.parent.mkdir(parents=True, exist_ok=True)
        a.output.write_text(json.dumps(doc, separators=(",", ":")))
        print(f"{a.output}: {', '.join(doc['sprites'])}")
        return 0
    if a.cmd == "proto-data":
        from .proto import export

        info = export(Brep.load(a.brep), a.output)
        print(f"{a.output}: {info}")
        return 0
    if a.cmd == "budget":
        from .budget import CAMERAS, frame_svg, measure, report

        results = []
        for bp in a.breps:
            brep = Brep.load(bp)
            for cam_name in a.cameras.split(","):
                r = measure(brep, CAMERAS[cam_name], a.circles, a.frames, record=bool(a.svg))
                results.append((cam_name, r))
                if a.svg:
                    a.svg.mkdir(parents=True, exist_ok=True)
                    (a.svg / f"{brep.raw['name']}-{cam_name}.svg").write_text(frame_svg(r.frames[0]))
                print(f"  {brep.raw['name']} / {cam_name}: done", file=sys.stderr)
        print(report(results))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
