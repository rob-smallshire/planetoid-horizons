"""Flight dynamics over the planetoid (brief section 5), kinematic and arcade-style.

State: the ship's radial direction u (unit), its heading h (unit, tangent
at u) and its altitude above the centre.

* Level flight follows a great circle: each step moves u along h by
  speed*dt radians and parallel-transports h.
* Banking turns h about u at ``bank * max_turn`` radians per second, so a
  steady bank traces a small circle (geodesic radius rho, with
  cot(rho) = turn rate / speed). Centring the stick leaves the ship on its
  new great circle.
* Bank input is eased with a first-order lag (``bank_lag``), so turns ramp.

The chase camera's heading follows the ship's heading with its own lag
(``camera_lag``): during a turn the ship swings across the screen and the
landscape sweeps round behind it. The camera never rolls.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .sampling import tangent_frame


@dataclass
class Pose:
    u: np.ndarray  # radial direction of the ship
    heading: np.ndarray  # ship's heading (tangent)
    cam_heading: np.ndarray  # chase camera's (lagged) heading (tangent)
    bank: float  # current bank, -1 (full right) .. +1 (full left)
    altitude: float  # ship's distance from the centre, in R


@dataclass
class FlightModel:
    speed: float = 0.35  # radians of arc per second (~18 s per circumnavigation)
    max_turn_deg: float = 40.0  # degrees per second at full bank
    bank_lag: float = 0.4  # seconds
    camera_lag: float = 0.6  # seconds
    fps: int = 25


def _rotate_about(v, axis, angle):
    return math.cos(angle) * v + math.sin(angle) * np.cross(axis, v)


def _tangent(v, u):
    t = v - (v @ u) * u
    return t / np.linalg.norm(t)


def fly(schedule: list[tuple[float, float]], u0: np.ndarray, h0: np.ndarray, model: FlightModel = FlightModel(),
        altitude: float = 1.12) -> list[Pose]:
    """Integrate a schedule of (duration in seconds, target bank) segments.
    Positive bank turns left (towards u x h)."""
    dt = 1.0 / model.fps
    u = u0 / np.linalg.norm(u0)
    h = _tangent(h0, u)
    hc = h.copy()
    bank = 0.0
    a_bank = 1 - math.exp(-dt / model.bank_lag)
    a_cam = 1 - math.exp(-dt / model.camera_lag)
    poses = []
    for duration, target in schedule:
        for _ in range(int(round(duration * model.fps))):
            poses.append(Pose(u.copy(), h.copy(), hc.copy(), bank, altitude))
            bank += a_bank * (target - bank)
            # turn: rotate the heading about the radial axis
            h = _rotate_about(h, u, bank * math.radians(model.max_turn_deg) * dt)
            # advance along the great circle, transporting both headings
            d = model.speed * dt
            u_new = math.cos(d) * u + math.sin(d) * h
            h = -math.sin(d) * u + math.cos(d) * h
            hc = _tangent(hc, u_new)
            u = u_new / np.linalg.norm(u_new)
            h = _tangent(h, u)
            # camera heading eases towards the ship's heading, about the radial axis
            ang = math.atan2(float(np.cross(hc, h) @ u), float(hc @ h))
            hc = _tangent(_rotate_about(hc, u, a_cam * ang), u)
    return poses


# A ~60 s route: straight, a gentle 180 degree left, straight, a tight 360
# degree right loop, an S-bend, a tight 360 degree left loop (a figure of eight
# with the first), straight. Full bank is 40 deg/s, so a 360 degree loop is 9 s.
FIGURE_EIGHT = [
    (4.0, 0.0),
    (9.0, 0.5),  # ~180 degrees left
    (4.0, 0.0),
    (9.4, -1.0),  # ~360 degrees right
    (3.0, 0.0),
    (2.5, 0.8), (5.0, -0.8), (2.5, 0.8),  # S-bend
    (3.0, 0.0),
    (9.4, 1.0),  # ~360 degrees left
    (8.0, 0.0),
]

ROUTES = {"figure8": FIGURE_EIGHT}


def route(name: str, seed: int = 7, model: FlightModel = FlightModel()) -> list[Pose]:
    from .rng import Rng

    rng = Rng(seed)
    u0 = np.array(rng.unit_vector())
    h0, _ = tangent_frame(u0, rng.uniform(0, 2 * math.pi))
    return fly(ROUTES[name], u0, h0, model)


def camera_poses(poses: list[Pose], cam, R: float = 1.0):
    """(eye, target, up) for hlr.evaluate, from flight poses and a chase camera."""
    out = []
    for p in poses:
        ship = p.altitude * R * p.u
        eye = ship - cam.back * R * p.cam_heading + cam.up * R * p.u
        target = ship + cam.ahead * R * p.cam_heading - cam.look_drop * R * p.u
        out.append((eye, target, p.u))
    return out
