"""Line budget: what a chase camera actually has to draw, frame by frame.

For a ship flying great circles at a fixed altitude, with an oblique
above-and-behind camera, each frame we:

1. take the structural edges the game view draws (everything except
   core-core edges; core facets are opaque black plains),
2. clip them to the near plane and the screen,
3. sample each clipped edge at sub-pixel spacing and cast a ray from the eye
   to every sample against the front-facing surface triangles: a sample is
   visible if nothing is hit before it,
4. record the visible edges, the visible *runs* (maximal visible pieces;
   each is one line-draw call) and their pixel lengths along the major axis
   (the quantity a Bresenham-style line routine iterates over), for a
   320x256 screen (BBC MODE 1/4) and a 160x256 screen (MODE 2/5).

Occlusion is computed per sample by exact ray casting in floating point,
which is what a hidden-line renderer must reproduce. Nothing here models
the ARM-side cost of *finding* the visible segments; it counts what the 6502
must *draw*.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .rng import Rng
from .sampling import tangent_frame
from .validate import Brep


@dataclass
class Camera:
    altitude: float = 1.12  # ship radius, in units of R
    back: float = 0.22  # camera distance behind the ship (R)
    up: float = 0.08  # camera height above the ship (R)
    ahead: float = 0.30  # look-at point ahead of the ship (R)
    look_drop: float = 0.04  # look-at point below ship altitude (R)
    hfov_deg: float = 60.0
    near: float = 0.01


@dataclass
class Screen:
    width: int
    height: int
    name: str


SCREENS = [Screen(320, 256, "320x256 (MODE 1/4)"), Screen(160, 256, "160x256 (MODE 2/5)")]


@dataclass
class FrameStats:
    visible_edges: int
    runs: int
    pixels: dict[str, float]  # screen name -> major-axis pixel length
    line_cycles: dict[str, float]  # line model name -> 6502 cycles to draw the frame's runs
    front_faces_in_view: int
    camera_inside_terrain: bool
    # with record=True: NDC endpoints of visible runs and of hidden pieces
    visible_runs: list | None = None
    hidden_runs: list | None = None


@dataclass
class BudgetResult:
    model: str
    camera: Camera
    frames: list[FrameStats] = field(default_factory=list)

    def summary(self) -> dict:
        def stats(xs):
            xs = np.asarray(xs, float)
            return {"mean": float(xs.mean()), "p95": float(np.percentile(xs, 95)), "max": float(xs.max())}

        return {
            "model": self.model,
            "frames": len(self.frames),
            "camera_inside_terrain_frames": sum(f.camera_inside_terrain for f in self.frames),
            "visible_edges": stats([f.visible_edges for f in self.frames]),
            "runs": stats([f.runs for f in self.frames]),
            **{f"pixels {s.name}": stats([f.pixels[s.name] for f in self.frames]) for s in SCREENS},
            "front_faces_in_view": stats([f.front_faces_in_view for f in self.frames]),
        }


def _look_at(eye, target, up):
    f = target - eye
    f /= np.linalg.norm(f)
    r = np.cross(f, up)
    r /= np.linalg.norm(r)
    u = np.cross(r, f)
    return r, u, f  # camera basis: x right, y up, z forward


def _ray_occluded(eye, pts, tri_a, tri_e1, tri_e2, chunk=512):
    """For each point, whether the segment eye->point is blocked by a
    triangle strictly before the point."""
    out = np.zeros(len(pts), bool)
    for s in range(0, len(pts), chunk):
        p = pts[s : s + chunk]
        d = p - eye  # (R, 3), parameter t in [0, 1] reaches the point
        pvec = np.cross(d[:, None, :], tri_e2[None])  # (R, T, 3)
        det = (tri_e1[None] * pvec).sum(-1)
        with np.errstate(divide="ignore", invalid="ignore"):
            inv = 1.0 / det
            tvec = (eye - tri_a)[None]
            u = (tvec * pvec).sum(-1) * inv
            qvec = np.cross(tvec, tri_e1[None])
            v = (d[:, None, :] * qvec).sum(-1) * inv
            t = (tri_e2[None] * qvec).sum(-1) * inv
        dist = np.linalg.norm(d, axis=1)
        tol = (2e-6 / dist)[:, None]  # samples lie on their own faces: ignore hits at the point
        hit = (np.abs(det) > 1e-15) & (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-9) & (t < 1 - tol)
        out[s : s + chunk] = hit.any(axis=1)
    return out


def _clip_segment(a, b, near):
    """Clip a camera-space segment to z >= near."""
    if a[2] < near and b[2] < near:
        return None
    if a[2] < near:
        a = a + (b - a) * (near - a[2]) / (b[2] - a[2])
    elif b[2] < near:
        b = b + (a - b) * (near - b[2]) / (a[2] - b[2])
    return a, b


def _clip_param_to_screen(p0, p1):
    """Liang-Barsky in NDC [-1, 1]^2; returns (t0, t1) or None."""
    t0, t1 = 0.0, 1.0
    d = p1 - p0
    for k in range(2):
        for sgn in (-1.0, 1.0):
            # constraint sgn * x <= 1
            pd = sgn * d[k]
            q = 1.0 - sgn * p0[k]
            if pd == 0:
                if q < 0:
                    return None
                continue
            r = q / pd
            if pd < 0:
                t0 = max(t0, r)
            else:
                t1 = min(t1, r)
            if t0 > t1:
                return None
    return t0, t1


def measure(
    brep: Brep, cam: Camera = Camera(), circles: int = 3, frames_per_circle: int = 60, seed: int = 7,
    oversample: float = 2.0, record: bool = False,
) -> BudgetResult:
    R = float(brep.raw["scene"]["reference_radius"])
    P = brep.vertices
    model = brep.radial_model()
    kind = ["core" if f["source"]["kind"] == "core" else "pyr" for f in brep.faces]
    edges = [e for e in brep.edges if not (kind[e["faces"][0]] == "core" and kind[e["faces"][1]] == "core")]
    E0 = np.array([P[e["v"][0]] for e in edges])
    E1 = np.array([P[e["v"][1]] for e in edges])
    T = brep.tri_indices
    TA, TB, TC = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
    TN = np.cross(TB - TA, TC - TA)
    face_normals = np.array([f_plane["normal"] for f_plane in (brep.planes[f["plane"]] for f in brep.faces)])
    face_any_vertex = np.array([P[f["loops"][0][0]] for f in brep.faces])

    tan_h = math.tan(math.radians(cam.hfov_deg) / 2)
    result = BudgetResult(brep.raw["name"], cam)
    rng = Rng(seed)
    for _ in range(circles):
        start = np.array(rng.unit_vector())
        heading, _ = tangent_frame(start, rng.uniform(0, 2 * math.pi))
        for k in range(frames_per_circle):
            s = 2 * math.pi * k / frames_per_circle
            up_dir = math.cos(s) * start + math.sin(s) * heading
            fwd = -math.sin(s) * start + math.cos(s) * heading
            ship = cam.altitude * R * up_dir
            eye = ship - cam.back * R * fwd + cam.up * R * up_dir
            target = ship + cam.ahead * R * fwd - cam.look_drop * R * up_dir
            right, cup, cfwd = _look_at(eye, target, up_dir)
            inside = float(np.linalg.norm(eye)) < float(model.radius(eye[None])[0])

            # Front-facing triangles that could occlude.
            front = ((TA - eye) * TN).sum(1) < 0
            ta, te1, te2 = TA[front], (TB - TA)[front], (TC - TA)[front]
            ff = ((face_any_vertex - eye) * face_normals).sum(1) < 0

            visible_edges = 0
            runs = 0
            pixels = {sc.name: 0.0 for sc in SCREENS}
            line_cycles = {lm.name: 0.0 for lm in LINE_MODELS}
            in_view_faces = set()
            samples, owners, sc_pts = [], [], []
            seg_info = []
            for i in range(len(edges)):
                a = np.array([(E0[i] - eye) @ right, (E0[i] - eye) @ cup, (E0[i] - eye) @ cfwd])
                b = np.array([(E1[i] - eye) @ right, (E1[i] - eye) @ cup, (E1[i] - eye) @ cfwd])
                c = _clip_segment(a, b, cam.near * R)
                if c is None:
                    continue
                a, b = c
                # NDC with the 320x256 aspect (5:4); the 160-wide mode shares it.
                aspect = SCREENS[0].width / SCREENS[0].height
                na = np.array([a[0] / (a[2] * tan_h), a[1] / (a[2] * tan_h / aspect)])
                nb = np.array([b[0] / (b[2] * tan_h), b[1] / (b[2] * tan_h / aspect)])
                tt = _clip_param_to_screen(na, nb)
                if tt is None:
                    continue
                # pixel length on the larger screen decides the sample count
                px = 0.5 * np.abs(nb - na) * np.array([SCREENS[0].width, SCREENS[0].height]) * (tt[1] - tt[0])
                n = max(2, int(math.ceil(oversample * px.max())) + 1)
                ts = np.linspace(tt[0], tt[1], n)
                # Points along the screen segment, lifted back to 3D
                # perspective-correctly (interpolate 1/z).
                iz = (1 - ts) / a[2] + ts / b[2]
                w = (ts / b[2]) / iz
                cam_pts = a[None] * (1 - w)[:, None] + b[None] * w[:, None]
                world = eye + cam_pts[:, 0:1] * right + cam_pts[:, 1:2] * cup + cam_pts[:, 2:3] * cfwd
                ndc = na[None] * (1 - ts)[:, None] + nb[None] * ts[:, None]
                seg_info.append((i, len(samples), n))
                samples.extend(world)
                sc_pts.extend(ndc)
            vis_rec, hid_rec = [], []
            if samples:
                occl = _ray_occluded(eye, np.array(samples), ta, te1, te2)
                sc_pts = np.array(sc_pts)
                for i, off, n in seg_info:
                    vis = ~occl[off : off + n]
                    if record:
                        hp = np.concatenate([[False], ~vis, [False]])
                        for s0, e0 in zip(np.nonzero(hp[1:] & ~hp[:-1])[0], np.nonzero(~hp[1:] & hp[:-1])[0]):
                            hid_rec.append((sc_pts[off + s0].tolist(), sc_pts[off + e0 - 1].tolist()))
                    if not vis.any():
                        continue
                    visible_edges += 1
                    in_view_faces.update(edges[i]["faces"])
                    # maximal visible runs
                    padded = np.concatenate([[False], vis, [False]])
                    starts = np.nonzero(padded[1:] & ~padded[:-1])[0]
                    ends = np.nonzero(~padded[1:] & padded[:-1])[0]
                    for s0, e0 in zip(starts, ends):
                        q0, q1 = sc_pts[off + s0], sc_pts[off + e0 - 1]
                        lengths = {}
                        for sc in SCREENS:
                            dx = abs(q1[0] - q0[0]) * sc.width / 2
                            dy = abs(q1[1] - q0[1]) * sc.height / 2
                            lengths[sc.name] = max(dx, dy)
                        if lengths[SCREENS[0].name] < 0.5:
                            continue  # sub-pixel fragment: not drawn
                        runs += 1
                        for lm in LINE_MODELS:
                            sc = lm.screen
                            dx = abs(q1[0] - q0[0]) * sc.width / 2
                            dy = abs(q1[1] - q0[1]) * sc.height / 2
                            line_cycles[lm.name] += lm.cycles(dx, dy)
                        if record:
                            vis_rec.append((q0.tolist(), q1.tolist()))
                        for sc in SCREENS:
                            pixels[sc.name] += lengths[sc.name]
            result.frames.append(FrameStats(visible_edges, runs, pixels, line_cycles, int(ff.sum()), inside,
                                            vis_rec if record else None, hid_rec if record else None))
    return result


# ---------------------------------------------------------------------------
# 6502 cost model, from Nick Jameson's unrolled line routines
# ---------------------------------------------------------------------------
#
# Cycle counts read off source/linedraw4.asm and source/linedraw5f.asm in
# https://github.com/simondotm/bbc-micro-3d (NJ, 1994; annotated port by
# Simon M). For a run of dx by dy pixels:
#
#   shallow (dx >= dy): a horizontal step within a byte is SBC #dy : BCS
#     (5 cycles) while the run's mask accumulates in X; each y step writes the
#     run to its byte (~37 cycles, ~39 with MODE 5 colour masking); each byte
#     crossing costs ~31 cycles (every 8 pixels in MODE 4, every 4 in MODE 5).
#   steep (dy > dx): ~26 cycles per pixel plus ~13 per x step and ~2 per pixel
#     for character-row crossings (~2 more in MODE 5).
#   setup: ~200 cycles patching 16 operands of the self-modifying code, plus
#     ~100 (our estimate) to receive the four coordinates over the Tube.
#
# The model ignores cycle-stretching and the cost of branch page crossings.


@dataclass
class LineModel:
    name: str
    screen: Screen
    shallow_dx: float
    shallow_dy: float
    steep_dy: float
    steep_dx: float
    setup: float = 300.0

    def cycles(self, dx: float, dy: float) -> float:
        if dx >= dy:
            return self.setup + self.shallow_dx * dx + self.shallow_dy * dy
        return self.setup + self.steep_dy * dy + self.steep_dx * dx


LINE_MODELS = [
    LineModel("NJ MODE 4 (320x256, 2 colours)", SCREENS[0], 9, 37, 28, 13),
    LineModel("NJ MODE 5 (160x256, 4 colours)", SCREENS[1], 13, 39, 30, 15),
]

CPU_HZ = 2_000_000
VSYNC_HZ = 50
DRAW_SHARE = 0.6  # fraction of 6502 time available for terrain (sprites, scanner, sound, input take the rest)

# Erasing the back buffer each frame, in 6502 cycles (unrolled STA abs,X, 5
# cycles per byte, as NJ's wipe routine). MODE 4/5 screens are 10 KB.
ERASE = {
    "clear full screen (10 KB)": 10240 * 5,
    # full width, 192 of 256 pixel rows (the rest for HUD and scanner); both
    # MODE 4 and MODE 5 use 40 bytes per pixel row
    "clear playfield (full width x 192 rows)": 40 * 192 * 5,
    "erase by redraw": None,  # redraw last frame's lines: doubles line cost
}


def frame_cycles(line_cycles: float, erase: str) -> float:
    e = ERASE[erase]
    return 2 * line_cycles if e is None else line_cycles + e


def achievable_fps(cycles: float) -> float:
    """Frames per second, quantised to whole vsyncs (50/n)."""
    budget_per_vsync = DRAW_SHARE * CPU_HZ / VSYNC_HZ
    n = max(1, math.ceil(cycles / budget_per_vsync))
    return VSYNC_HZ / n


def frame_svg(frame: FrameStats, screen: Screen = SCREENS[0], hidden: bool = True) -> str:
    """An SVG of one recorded frame: visible runs bright, hidden pieces faint."""
    w, h = screen.width, screen.height

    def xy(q):
        return (q[0] + 1) * w / 2, (1 - q[1]) * h / 2

    lines = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w * 3}" height="{h * 3}" viewBox="0 0 {w} {h}">',
             f'<rect width="{w}" height="{h}" fill="black"/>']
    if hidden:
        for a, b in frame.hidden_runs or []:
            (x0, y0), (x1, y1) = xy(a), xy(b)
            lines.append(f'<line x1="{x0:.2f}" y1="{y0:.2f}" x2="{x1:.2f}" y2="{y1:.2f}" stroke="#552222" stroke-width="0.4"/>')
    for a, b in frame.visible_runs or []:
        (x0, y0), (x1, y1) = xy(a), xy(b)
        lines.append(f'<line x1="{x0:.2f}" y1="{y0:.2f}" x2="{x1:.2f}" y2="{y1:.2f}" stroke="#ff9a1f" stroke-width="0.6"/>')
    lines.append("</svg>")
    return "\n".join(lines)


CAMERAS = {
    # close behind and just above, looking slightly down: horizon high on screen
    "low": Camera(altitude=1.12, back=0.22, up=0.08, ahead=0.30, look_drop=0.04),
    # the brief's oblique above-and-behind view: more terrain ahead in frame
    "oblique": Camera(altitude=1.12, back=0.35, up=0.20, ahead=0.30, look_drop=0.12),
    # a high, wide view of the terrain below
    "high": Camera(altitude=1.35, back=0.45, up=0.30, ahead=0.25, look_drop=0.30),
}


def report(results: list[tuple[str, BudgetResult]]) -> str:
    """Markdown tables: what is drawn per frame, and the 6502 frame rates it
    allows under NJ's line routines with each erase strategy (p95 frames)."""
    out = ["| model | camera | visible edges (mean / p95) | line runs (mean / p95 / max) | "
           "px major-axis 320-wide (mean / p95) | px 160-wide (mean / p95) |",
           "|---|---|---|---|---|---|"]
    for cam_name, r in results:
        s = r.summary()
        e, ru = s["visible_edges"], s["runs"]
        p1, p2 = s[f"pixels {SCREENS[0].name}"], s[f"pixels {SCREENS[1].name}"]
        out.append(f"| {s['model']} | {cam_name} | {e['mean']:.0f} / {e['p95']:.0f} | "
                   f"{ru['mean']:.0f} / {ru['p95']:.0f} / {ru['max']:.0f} | {p1['mean']:.0f} / {p1['p95']:.0f} | "
                   f"{p2['mean']:.0f} / {p2['p95']:.0f} |")
    out += ["", "| model | camera | line routine | line kcycles (mean / p95) | "
            + " | ".join(f"fps p95, {e}" for e in ERASE) + " |",
            "|---|---|---|---|" + "---|" * len(ERASE)]
    for cam_name, r in results:
        for lm in LINE_MODELS:
            c = np.array([f.line_cycles[lm.name] for f in r.frames])
            p95 = float(np.percentile(c, 95))
            fpss = [f"{achievable_fps(frame_cycles(p95, e)):.1f}" for e in ERASE]
            out.append(f"| {r.model} | {cam_name} | {lm.name} | {c.mean() / 1000:.1f} / {p95 / 1000:.1f} | "
                       + " | ".join(fpss) + " |")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# Orbit video: what the 6502 would draw, rasterised at screen resolution
# ---------------------------------------------------------------------------


def rasterise(frame: FrameStats, screen: Screen = SCREENS[0], colour=(255, 154, 31)) -> np.ndarray:
    """The frame's visible runs drawn as 1-pixel lines at native resolution
    (RGB, rows top to bottom)."""
    img = np.zeros((screen.height, screen.width, 3), np.uint8)
    for a, b in frame.visible_runs or []:
        x0, y0 = (a[0] + 1) * screen.width / 2, (1 - a[1]) * screen.height / 2
        x1, y1 = (b[0] + 1) * screen.width / 2, (1 - b[1]) * screen.height / 2
        n = int(math.ceil(max(abs(x1 - x0), abs(y1 - y0)))) + 1
        xs = np.clip(np.round(np.linspace(x0, x1, n)).astype(int), 0, screen.width - 1)
        ys = np.clip(np.round(np.linspace(y0, y1, n)).astype(int), 0, screen.height - 1)
        img[ys, xs] = colour
    return img


def write_ppm(img: np.ndarray, filepath) -> None:
    h, w, _ = img.shape
    with open(filepath, "wb") as f:
        f.write(f"P6 {w} {h} 255\n".encode())
        f.write(img.tobytes())


def render_orbit(brep: Brep, cam: Camera, frames: int, frames_dirpath, seed: int = 7) -> list[FrameStats]:
    """One full great circle (the first of ``measure``'s circles for this
    seed), ``frames`` frames with no repeated end frame, so it loops."""
    from pathlib import Path

    frames_dirpath = Path(frames_dirpath)
    frames_dirpath.mkdir(parents=True, exist_ok=True)
    r = measure(brep, cam, circles=1, frames_per_circle=frames, seed=seed, record=True)
    for k, f in enumerate(r.frames):
        write_ppm(rasterise(f), frames_dirpath / f"frame{k:05d}.ppm")
    return r.frames
