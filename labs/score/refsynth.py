"""Clean reference sounds, made as a modern synth would, for fit.py to aim
at: the trance and synth-pop palette of the flight piece's reference track
(labs/refs: low-poly, 132 bpm, A minor), its measured features (the kick's
sweep: 290 Hz falling to 52 in about 70 ms; the rolling bass on A1) made
clean where the mix can't give them alone.

Each returns mono audio at the board's rate, before the board's filter.
"""

from __future__ import annotations

import numpy as np
from scipy import signal

from m5x import SAMPLE_RATE, note_hz

RATE = SAMPLE_RATE
RNG = np.random.default_rng(7)


def times(seconds: float) -> np.ndarray:
    return np.arange(int(seconds * RATE)) / RATE


def saw(phase: np.ndarray) -> np.ndarray:
    return 2 * (phase % 1.0) - 1


def phase_of(hz: np.ndarray | float, n: int) -> np.ndarray:
    hz = np.broadcast_to(hz, (n,))
    return np.cumsum(hz) / RATE + RNG.uniform()


def ladder(x: np.ndarray, cutoff: np.ndarray, resonance: float = 0.3) -> np.ndarray:
    """A 4-pole low-pass with a moving cutoff (Hz per sample), a simple
    state-variable cascade."""
    cutoff = np.broadcast_to(cutoff, x.shape)
    y = np.zeros_like(x)
    s = np.zeros(4)
    fb = 0.0
    for i in range(len(x)):
        g = np.tan(np.pi * min(cutoff[i], RATE * 0.45) / RATE)
        a = g / (1 + g)
        v = x[i] - resonance * 4 * fb
        for k in range(4):
            s[k] += a * (v - s[k])
            v = s[k]
        fb = v
        y[i] = v
    return y


def envelope(t: np.ndarray, attack: float, decay: float, sustain: float, gate: float, release: float) -> np.ndarray:
    e = np.where(t < attack, t / max(attack, 1e-4), sustain + (1 - sustain) * np.exp(-(t - attack) / max(decay, 1e-4)))
    held = np.interp(gate, t, e) if gate < t[-1] else e[-1]
    return np.where(t < gate, e, held * np.exp(-(t - gate) / max(release, 1e-4)))


def kick(seconds=0.45) -> np.ndarray:
    t = times(seconds)
    hz = 52 + 238 * np.exp(-t / 0.019)
    body = np.sin(2 * np.pi * np.cumsum(hz) / RATE)
    amp = np.exp(-t / 0.28) * np.minimum(1, t / 0.001)
    click = RNG.normal(0, 1, len(t)) * np.exp(-t / 0.004) * 0.25
    return body * amp + signal.lfilter(*signal.butter(2, 3000, fs=RATE), click)


def clap(seconds=0.35) -> np.ndarray:
    t = times(seconds)
    noise = signal.lfilter(*signal.butter(2, [800, 2400], btype="band", fs=RATE), RNG.normal(0, 1, len(t)))
    bursts = sum(np.exp(-np.maximum(0, t - d) / 0.006) * (t >= d) for d in (0, 0.011, 0.022))
    tail = np.exp(-np.maximum(0, t - 0.03) / 0.09) * (t >= 0.03)
    return noise * (0.7 * bursts + tail)


def snare(seconds=0.3) -> np.ndarray:
    """A synthesised snare: a tonal body falling 240 to 180 Hz, and a
    brighter noise that outlasts it."""
    t = times(seconds)
    body = np.sin(2 * np.pi * np.cumsum(180 + 60 * np.exp(-t / 0.01)) / RATE) * np.exp(-t / 0.05)
    noise = signal.lfilter(*signal.butter(2, 1200, btype="high", fs=RATE), RNG.normal(0, 1, len(t)))
    return 0.8 * body + 0.6 * noise * np.exp(-t / 0.08)


def tom(note=45, seconds=0.4) -> np.ndarray:
    """An electronic tom: a sine falling half an octave as it dies."""
    t = times(seconds)
    hz = note_hz(note) * (1 + 0.5 * np.exp(-t / 0.06))
    return np.sin(2 * np.pi * np.cumsum(hz) / RATE) * np.exp(-t / 0.15)


def hat(seconds=0.12, decay=0.035) -> np.ndarray:
    t = times(seconds)
    noise = signal.lfilter(*signal.butter(2, 7000, btype="high", fs=RATE), RNG.normal(0, 1, len(t)))
    return noise * np.exp(-t / decay)


def open_hat(seconds=0.4) -> np.ndarray:
    return hat(seconds, decay=0.16)


def crash(seconds=2.0) -> np.ndarray:
    t = times(seconds)
    noise = signal.lfilter(*signal.butter(2, 4000, btype="high", fs=RATE), RNG.normal(0, 1, len(t)))
    return noise * np.exp(-t / 0.7)


def bass(note=33, seconds=0.32, gate=0.09) -> np.ndarray:
    """The rolling bass: a saw and its sub, a plucked low-pass."""
    t = times(seconds)
    hz = note_hz(note)
    x = saw(phase_of(hz, len(t))) + 0.5 * np.sin(2 * np.pi * phase_of(hz, len(t)))
    cutoff = 220 + 1400 * np.exp(-t / 0.045)
    return ladder(x, cutoff, 0.25) * envelope(t, 0.002, 0.15, 0.6, gate, 0.03)


def pluck(note=69, seconds=0.5) -> np.ndarray:
    """The arpeggio's pluck: saw and square, a low-pass snapping shut."""
    t = times(seconds)
    ph = phase_of(note_hz(note), len(t))
    x = saw(ph) + 0.6 * np.sign(np.sin(2 * np.pi * ph))
    cutoff = 400 + 5000 * np.exp(-t / 0.06)
    return ladder(x, cutoff, 0.35) * envelope(t, 0.001, 0.18, 0.0, 0.4, 0.05)


def supersaw(note=76, seconds=1.2, gate=0.9, attack=0.01, voices=7, spread=0.25) -> np.ndarray:
    """The lead (and, slower, the pad): seven saws spread a quarter of a
    semitone, through an open low-pass."""
    t = times(seconds)
    x = sum(saw(phase_of(note_hz(note + spread * (2 * k / (voices - 1) - 1)), len(t))) for k in range(voices))
    x = x / voices
    return signal.lfilter(*signal.butter(2, 5000, fs=RATE), x) * envelope(t, attack, 0.3, 0.8, gate, 0.15)


def lead(note=76) -> np.ndarray:
    return supersaw(note)


def pad(note=69) -> np.ndarray:
    return supersaw(note, seconds=2.0, gate=1.5, attack=0.25)


def riser(seconds=3.6) -> np.ndarray:
    """White noise opening and swelling over two bars."""
    t = times(seconds)
    noise = RNG.normal(0, 1, len(t))
    cutoff = 200 * (40 ** (t / seconds))
    return ladder(noise, cutoff, 0.2) * (t / seconds) ** 1.5


SOUNDS = {"kick": kick, "clap": clap, "snare": snare, "tom": tom, "hat": hat, "ohat": open_hat, "crash": crash, "bass": bass,
          "pluck": pluck, "lead": lead, "pad": pad, "riser": riser}
