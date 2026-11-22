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
    cam_altitude: float = 0.0  # chase camera's (lagged) altitude reference, in R
    climb: float = 0.0  # vertical speed, R per second
    pitch: int = 0  # sprite pitch: -1 nose down, 0 level, +1 nose up
    terrain: float = 0.0  # terrain radius under the ship (if known), in R


@dataclass
class FlightModel:
    speed: float = 0.35  # radians of arc per second (~18 s per circumnavigation)
    max_turn_deg: float = 40.0  # degrees per second at full bank
    bank_lag: float = 0.4  # seconds
    camera_lag: float = 0.6  # seconds
    fps: int = 25
    # altitude
    cruise_altitude: float = 1.12  # R
    max_climb: float = 0.25  # R per second
    max_descent: float = 0.12  # R per second
    climb_lag: float = 0.3  # seconds
    camera_altitude_lag: float = 0.5  # seconds
    # terrain-following autopilot
    lookahead_s: float = 1.5
    lookahead_samples: int = 10
    clearance: float = 0.04  # R
    climb_gain: float = 3.0  # per second: vertical speed command per unit of altitude error
    pitch_threshold: float = 0.25  # fraction of the climb/descent limit that shows as pitch


def _rotate_about(v, axis, angle):
    return math.cos(angle) * v + math.sin(angle) * np.cross(axis, v)


def _tangent(v, u):
    t = v - (v @ u) * u
    return t / np.linalg.norm(t)


def fly(schedule: list[tuple[float, float]], u0: np.ndarray, h0: np.ndarray, model: FlightModel = FlightModel(),
        altitude: float | None = None, terrain=None) -> list[Pose]:
    """Integrate a schedule of (duration in seconds, target bank) segments.
    Positive bank turns left (towards u x h).

    With ``terrain`` (a function from unit direction to terrain radius, e.g.
    ``RadialIndex.radius``), a terrain-following autopilot holds the cruise
    altitude but climbs to clear the highest terrain ahead over the next
    ``lookahead_s`` seconds by ``clearance``, within the climb and descent
    limits. Without it, altitude stays constant."""
    dt = 1.0 / model.fps
    u = u0 / np.linalg.norm(u0)
    h = _tangent(h0, u)
    hc = h.copy()
    bank = 0.0
    alt = model.cruise_altitude if altitude is None else altitude
    cam_alt = alt
    climb = 0.0
    a_bank = 1 - math.exp(-dt / model.bank_lag)
    a_cam = 1 - math.exp(-dt / model.camera_lag)
    a_climb = 1 - math.exp(-dt / model.climb_lag)
    a_cam_alt = 1 - math.exp(-dt / model.camera_altitude_lag)
    reach = model.speed * model.lookahead_s
    poses = []
    for duration, target in schedule:
        for _ in range(int(round(duration * model.fps))):
            here = terrain(u) if terrain else 0.0
            pitch = 0
            if climb > model.pitch_threshold * model.max_climb:
                pitch = 1
            elif climb < -model.pitch_threshold * model.max_descent:
                pitch = -1
            poses.append(Pose(u.copy(), h.copy(), hc.copy(), bank, alt, cam_alt, climb, pitch, here))
            bank += a_bank * (target - bank)
            if terrain:
                # look ahead along the *predicted* path at the current turn rate
                # (straight ahead would look outside the curve in a tight turn)
                ahead = terrain(u)
                pu, ph = u, h
                n = model.lookahead_samples
                dd = reach / n
                turn_step = bank * math.radians(model.max_turn_deg) * model.lookahead_s / n
                for _ in range(n):
                    ph = _rotate_about(ph, pu, turn_step)
                    pu, ph = math.cos(dd) * pu + math.sin(dd) * ph, -math.sin(dd) * pu + math.cos(dd) * ph
                    ahead = max(ahead, terrain(pu))
                want = max(model.cruise_altitude, max(here, ahead) + model.clearance)
                cmd = float(np.clip(model.climb_gain * (want - alt), -model.max_descent, model.max_climb))
                climb += a_climb * (cmd - climb)
                alt += climb * dt
            cam_alt += a_cam_alt * (alt - cam_alt)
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


def route(name: str, seed: int = 7, model: FlightModel = FlightModel(), terrain=None) -> list[Pose]:
    from .rng import Rng

    rng = Rng(seed)
    u0 = np.array(rng.unit_vector())
    h0, _ = tangent_frame(u0, rng.uniform(0, 2 * math.pi))
    return fly(ROUTES[name], u0, h0, model, terrain=terrain)


def camera_poses(poses: list[Pose], cam, R: float = 1.0):
    """(eye, target, up) for hlr.evaluate, from flight poses and a chase camera."""
    out = []
    for p in poses:
        # the camera follows a lagged altitude, so climbs show as the ship rising on screen
        ref = (p.cam_altitude or p.altitude) * R * p.u
        eye = ref - cam.back * R * p.cam_heading + cam.up * R * p.u
        target = ref + cam.ahead * R * p.cam_heading - cam.look_drop * R * p.u
        out.append((eye, target, p.u))
    return out
