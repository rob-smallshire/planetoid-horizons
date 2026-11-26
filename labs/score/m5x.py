"""The extended Music 5000 voice: the reference model for the flight piece's
instruments, tick by tick, with what Stratagem's player lacks.

A patch is the player's instrument (a wave; attack, decay, sustain, release in
amplitude steps a tick; vibrato) and, all optional:

- waves: a wave sequence, (wave, ticks) pairs from the note's start, the
  last held: a filter sweep as a run of ever duller waves;
- pitch: a pitch envelope, offsets from the note in 1/16 semitones: one a
  tick from its start, the last held (a kick's sweep, a fall, a zap); or
  breakpoints, (tick, offset), straight lines between (a riser's climb);
- glide: portamento, ticks to slide from the voice's last pitch (0 none);
- pump: a level envelope synced to the beat, steps below the envelope a
  tick from each beat: sidechain ducking;
- oneshot: a drum drawn whole into its wave, played once from its start:
  the wave at 1/oneshot Hz (so one pass lasts oneshot seconds; a note above
  or below c4 plays it faster or slower), retriggered (the phase from 0, the
  amplitude latched at once) and its amplitude 0 just after, so the pass's
  end latches silence. On the board: with the frequency at &FFFFFF, write
  the amplitude, then the frequency low byte, then high, then middle; a
  sample later, amplitude 0. The wave's last byte must be silent (the hold plays it).

Everything is per 50 Hz tick, as the player runs; each tick's registers go
to a model of the board (the log DAC, amplitude changes at a wave's wrap,
the output's low-pass), so what this renders is what the board would play.

    from m5x import Patch, Note, render
"""

from __future__ import annotations

import math
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from scipy import signal

STRATAGEM_DIRPATH = Path(os.environ.get("STRATAGEM_DIRPATH", Path.home() / "Code" / "stratagem"))
sys.path.insert(0, str(STRATAGEM_DIRPATH / "tools"))
from stratagem import music5000  # noqa: E402
from stratagem.music5000 import DAC_LEVELS, FULL, SAMPLE_RATE, WAVE_BYTES  # noqa: E402

TICKS_PER_SECOND = 50
PHASE_BITS = 24
INDEX_SHIFT = PHASE_BITS - 7
LEVELS = np.array(DAC_LEVELS, dtype=np.float64)
OUTPUT_FILTER = signal.butter(2, 2000, fs=SAMPLE_RATE, output="sos")
PANS = {"L": 8, "L1": 11, "L2": 12, "C": 13, "R2": 14, "R1": 15, "R": 0}


# Waves: 128 sign-and-magnitude bytes, as the board holds them.

def harmonic_wave(amplitudes: dict[int, float]) -> bytes:
    return music5000.harmonic_wave(amplitudes)


def noise_wave(seed: int) -> bytes:
    rng = np.random.default_rng(seed)
    return bytes(music5000.encode_sample(v) for v in rng.uniform(-1, 1, WAVE_BYTES))


def wave_values(wave: bytes) -> np.ndarray:
    """A wave as the board plays it at full amplitude, linear, -1 to 1."""
    return np.array([music5000.decode_sample(b) for b in wave])


@dataclass
class Patch:
    wave: str
    attack: int = 128
    decay: int = 0
    sustain: int = 128              # an amplitude (128 full; 16 steps 6 dB)
    release: int = 8
    pan: int = 13
    vibrato: int = 0                # ticks before it starts (0 none)
    shift: int = 8                  # vibrato and detune unit: the frequency >> shift
    waves: list[tuple[str, int]] = field(default_factory=list)
    pitch: list[int] = field(default_factory=list)
    glide: int = 0
    pump: list[int] = field(default_factory=list)
    oneshot: float = 0.0


@dataclass
class Note:
    start: int                      # tick
    length: int                     # ticks to its release
    pitch: float                    # MIDI note (fractions allowed for detune)
    quieter: int = 0                # amplitude steps
    detune: int = 0                 # units of frequency >> shift
    pan: int | None = None
    patch: Patch | None = None      # in place of the track's


def note_hz(pitch: float) -> float:
    return 440.0 * 2 ** ((pitch - 69) / 12)


def pitch_offset(envelope: list, age: int) -> float:
    if not isinstance(envelope[0], tuple):
        return envelope[min(age, len(envelope) - 1)]
    for (t0, v0), (t1, v1) in zip(envelope, envelope[1:]):
        if age < t1:
            return v0 + (v1 - v0) * max(0, age - t0) / (t1 - t0)
    return envelope[-1][1]


class Board:
    """The board's channels, given their registers each tick."""

    def __init__(self, waves: dict[str, bytes], channels: int):
        self.names = list(waves)
        table = np.array([list(w) for w in waves.values()], dtype=np.int64)
        self.sign = np.where(table & 0x80, 1, -1)
        self.magnitude = table & 0x7F
        self.frequency = [0] * channels
        self.wave = [0] * channels
        self.amplitude = [0] * channels
        self.pending = [0] * channels
        self.left = [0.5] * channels
        self.phase = [0] * channels

    def set(self, channel: int, hz: float, amplitude: int, wave: str, pan: int, trigger: bool = False) -> None:
        if trigger:                 # the retrigger: phase from 0, this amplitude at once, then 0 pending
            self.phase[channel] = 0
            self.amplitude[channel] = max(0, min(FULL, amplitude))
            amplitude = 0
        self.frequency[channel] = music5000.frequency_register(hz) if hz > 0 else 0
        self.wave[channel] = self.names.index(wave)
        self.pending[channel] = max(0, min(FULL, amplitude))
        self.left[channel] = 0.0 if pan < 8 else 1.0 if pan < 11 else (16 - pan) / 6

    def render(self, samples: int) -> np.ndarray:
        out = np.zeros((samples, 2))
        steps = np.arange(1, samples + 1, dtype=np.int64)
        for channel in range(len(self.frequency)):
            frequency, phase = self.frequency[channel], self.phase[channel]
            old, new = self.amplitude[channel], self.pending[channel]
            if frequency == 0 or old == 0 and new == 0:
                if frequency and old != new:
                    self.amplitude[channel] = new
                continue
            phases = phase + frequency * steps
            amplitude = np.full(samples, old)
            if old != new:
                wrap = -(-((1 << PHASE_BITS) - phase) // frequency) - 1
                if wrap < samples:
                    amplitude[wrap:] = new
                    self.amplitude[channel] = new
            index = (phases >> INDEX_SHIFT) & (WAVE_BYTES - 1)
            wave = self.wave[channel]
            code = self.magnitude[wave][index] + amplitude - FULL
            value = np.where(code >= 0, LEVELS[np.clip(code, 0, 127)], 0) * self.sign[wave][index]
            out[:, 0] += value * self.left[channel]
            out[:, 1] += value * (1 - self.left[channel])
            self.phase[channel] = int(phases[-1]) & ((1 << PHASE_BITS) - 1)
        return out


class Voice:
    """One channel playing a patch: the player's envelope and vibrato, and
    the extensions."""

    def __init__(self, patch: Patch):
        self.patch = patch
        self.level = 0
        self.phase = "release"
        self.age = 0
        self.pitch = None           # MIDI, sounding (gliding toward target)
        self.target = 0.0
        self.glide_from = 0.0
        self.note: Note | None = None
        self.lfo = 0
        self.vibrato_count = 0
        self.wave = patch.wave

    def start(self, note: Note) -> None:
        if note.patch is not None:
            self.patch = note.patch
        p = self.patch
        self.glide_from = self.pitch if (p.glide and self.pitch is not None) else note.pitch
        self.target = note.pitch
        self.pitch = self.glide_from
        self.note = note
        self.age = 0
        self.phase = "attack"
        self.lfo = 0
        self.vibrato_count = p.vibrato

    def release(self) -> None:
        self.phase = "release"

    def tick(self, beat_tick: int) -> tuple[float, int, str, int]:
        p, n = self.patch, self.note
        if n is None:
            return 0.0, 0, p.wave, p.pan, False
        # pitch: glide, envelope, detune, vibrato
        if p.glide and self.age < p.glide:
            pitch = self.glide_from + (self.target - self.glide_from) * (self.age + 1) / p.glide
        else:
            pitch = self.target
        self.pitch = pitch
        if p.pitch:
            pitch += pitch_offset(p.pitch, self.age) / 16
        if p.oneshot:
            trigger = self.age == 0
            self.age += 1
            hz = 2 ** ((pitch - 60) / 12) / p.oneshot
            return hz, max(0, FULL - n.quieter) if trigger else 0, p.wave, (n.pan if n.pan is not None else p.pan), trigger
        hz = note_hz(pitch)
        unit = hz / (1 << p.shift)
        hz += n.detune * unit
        if p.vibrato:
            if self.vibrato_count:
                self.vibrato_count -= 1
            else:
                self.lfo = (self.lfo + 1) & 7
            hz += unit * [0, 1, 2, 1, 0, -1, -2, -1][self.lfo] if not self.vibrato_count else 0
        # wave sequence
        wave = p.wave
        if p.waves:
            t = self.age
            for name, ticks in p.waves:
                wave = name
                if t < ticks:
                    break
                t -= ticks
        # envelope, as the player's
        if self.phase == "attack":
            self.level = min(FULL, self.level + p.attack)
            if self.level == FULL:
                self.phase = "decay"
        elif self.phase == "decay":
            self.level = max(p.sustain, self.level - p.decay)
            if self.level == p.sustain:
                self.phase = "sustain"
        elif self.phase == "release":
            self.level = max(0, self.level - p.release)
        level = self.level - n.quieter
        if p.pump:
            level -= p.pump[min(beat_tick, len(p.pump) - 1)]
        self.age += 1
        return hz, max(0, level), wave, n.pan if n.pan is not None else p.pan, False


def render(waves: dict[str, bytes], tracks: list[tuple[Patch, list[Note]]], ticks: int,
           beat_ticks: float = 50 * 60 / 132, filtered: bool = True) -> np.ndarray:
    """Tracks (a patch and its notes, one channel each) for ticks, as the
    board plays them: stereo at the board's rate, through its output filter."""
    board = Board(waves, len(tracks))
    voices = [Voice(patch) for patch, _ in tracks]
    starts = [{n.start: n for n in notes} for _, notes in tracks]
    ends = [{n.start + n.length for n in notes} for _, notes in tracks]
    blocks, owed = [], 0
    for tick in range(ticks):
        beat_tick = int(tick % beat_ticks)
        for channel, voice in enumerate(voices):
            if tick in starts[channel]:
                voice.start(starts[channel][tick])
            elif tick in ends[channel]:
                voice.release()
            board.set(channel, *voice.tick(beat_tick))
        owed += SAMPLE_RATE
        samples, owed = owed // TICKS_PER_SECOND, owed % TICKS_PER_SECOND
        blocks.append(board.render(samples))
    audio = np.concatenate(blocks) / LEVELS[127] / 4
    return signal.sosfilt(OUTPUT_FILTER, audio, axis=0) if filtered else audio


def write_wav(audio: np.ndarray, filepath: Path, peak: float = 0.9) -> None:
    from scipy.io import wavfile
    filepath.parent.mkdir(parents=True, exist_ok=True)
    top = np.abs(audio).max() or 1.0
    wavfile.write(filepath, SAMPLE_RATE, (audio / top * peak * 32767).astype(np.int16))
