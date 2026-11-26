"""Drums on the bench: several ways to make each drum on the board, by hand
(fit.py's targets missed what makes a drum good), each heard in a two-bar
beat at 132 bpm, alone and in kits.

    python3 labs/score/drum_bench.py        # writes labs/out/score/drums/

Ways tried, beyond one channel with a pitch envelope:
- layers: a drum on two or three channels (a kick's body and its click; a
  snare's body and noise; noise at two clashing pitches, whose loops'
  harmonics don't line up, so their buzz smears toward hiss);
- a drum in a wave: the whole hit drawn into the 128 bytes and played once,
  slowly, from its start (the phase reset) and cut at the wrap: a sample;
- the modulate bit (experimental; as Beebium models it, unverified on a
  real board): a noise channel switching the next channel between two
  settings at audio rate, sample by sample: a truer hiss.
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np
from scipy import signal

sys.path.insert(0, str(Path(__file__).resolve().parent))
import m5x  # noqa: E402
from m5x import FULL, LEVELS, PHASE_BITS, INDEX_SHIFT, SAMPLE_RATE, WAVE_BYTES, music5000  # noqa: E402

OUT_DIRPATH = Path(__file__).resolve().parent.parent / "out" / "score" / "drums"
TEMPO = 132
TICKS_PER_BEAT = 50 * 60 / TEMPO


def wave_of_function(f) -> bytes:
    return bytes(music5000.encode_sample(max(-1, min(1, f(i / WAVE_BYTES)))) for i in range(WAVE_BYTES))


def sampled_kick() -> bytes:
    """A kick drawn whole into one wave: a sine sweeping 4.5 to 1 cycles per
    1/16 of the wave, dying; played once at ~3.6 Hz it lasts ~280 ms."""
    def f(x):
        t = x * 0.28
        ph = 52 * t + 238 * 0.019 * (1 - math.exp(-t / 0.019))
        return math.sin(2 * math.pi * ph) * math.exp(-t / 0.12)
    wave = bytearray(wave_of_function(f))
    wave[127] = 0x80        # silent: the board holds byte 127 while the phase is set
    return bytes(wave)


WAVES = {
    "sine": m5x.harmonic_wave({1: 1}),
    "thump": m5x.harmonic_wave({1: 1, 2: .3, 3: .1}),
    "snap": m5x.harmonic_wave({1: 1, 3: .7, 4: -.5, 6: .6, 7: -.5, 9: .45, 11: .4, 13: -.35, 15: .3}),
    "hiss": m5x.noise_wave(3),
    "hiss2": m5x.noise_wave(11),
    "metal": m5x.harmonic_wave({11: 1, 17: -.9, 23: .8, 29: -.7, 37: .6, 41: -.5, 47: .45, 53: -.4}),
    "metal2": m5x.harmonic_wave({7: 1, 10: -.8, 13: .9, 19: -.7, 26: .6, 31: -.6, 38: .5}),
    "kickwave": sampled_kick(),
}
NAMES = list(WAVES)


class Board(m5x.Board):
    """The board as m5x has it, and two things more: a channel's phase reset
    (its pending amplitude taken at once), and the modulate bit: channel n
    switching n+1 to its alternate registers while n's sample is positive."""

    def __init__(self, channels):
        super().__init__(WAVES, channels)
        self.reset = [False] * channels
        self.alternate = [None] * channels      # for n+1: (frequency, wave, amplitude)
        self.modulates = [False] * channels

    def set(self, channel, hz, amplitude, wave, pan, reset=False, alternate=None, modulates=False):
        super().set(channel, hz, amplitude, wave, pan)
        self.reset[channel] = reset
        self.modulates[channel] = modulates
        if alternate:
            ahz, aamp, awave = alternate
            self.alternate[channel] = (music5000.frequency_register(ahz), self.names.index(awave), aamp)
        else:
            self.alternate[channel] = None

    def channel_samples(self, channel, samples, steps, control=None):
        frequency, phase = self.frequency[channel], self.phase[channel]
        if self.reset[channel]:
            phase = 0
            self.amplitude[channel] = self.pending[channel]
            self.reset[channel] = False
        old, new = self.amplitude[channel], self.pending[channel]
        wave = self.wave[channel]
        if control is not None and self.alternate[channel]:
            af, aw, aa = self.alternate[channel]
            f = np.where(control, af, frequency)
            phases = phase + np.cumsum(f)
            w = np.where(control, aw, wave)
            amp = np.where(control, aa, new)
            index = (phases >> INDEX_SHIFT) & (WAVE_BYTES - 1)
            code = self.magnitude[w, index] + amp - FULL
            value = np.where(code >= 0, LEVELS[np.clip(code, 0, 127)], 0) * self.sign[w, index]
            self.amplitude[channel] = new
        else:
            if frequency == 0 or old == 0 and new == 0:
                if frequency and old != new:
                    self.amplitude[channel] = new
                return np.zeros(samples)
            phases = phase + frequency * steps
            amplitude = np.full(samples, old)
            if old != new:
                wrap = -(-((1 << PHASE_BITS) - phase) // frequency) - 1
                if wrap < samples:
                    amplitude[wrap:] = new
                    self.amplitude[channel] = new
            index = (phases >> INDEX_SHIFT) & (WAVE_BYTES - 1)
            code = self.magnitude[wave][index] + amplitude - FULL
            value = np.where(code >= 0, LEVELS[np.clip(code, 0, 127)], 0) * self.sign[wave][index]
        self.phase[channel] = int(phases[-1]) & ((1 << PHASE_BITS) - 1)
        return value

    def render(self, samples):
        out = np.zeros((samples, 2))
        steps = np.arange(1, samples + 1, dtype=np.int64)
        control = None
        for channel in range(len(self.frequency)):
            value = self.channel_samples(channel, samples, steps, control)
            control = (value > 0) if self.modulates[channel] else None
            out[:, 0] += value * self.left[channel]
            out[:, 1] += value * (1 - self.left[channel])
        return out


# Drums: functions of the hit's age in ticks, giving their channels' settings
# (hz, amplitude, wave, pan, and optionally reset, alternate, modulates), or
# None when done. Amplitudes in the board's log steps (16 = 6 dB).

def decay(age, start, per_tick):
    return max(0, round(start - per_tick * age))


def note(n):
    return 440 * 2 ** ((n - 69) / 12)


SWEEP = [36, 19, 10, 5, 2, 0.6, 0]          # semitones above the note, a tick each


def kick_fit(age):          # as the draft: one channel, the fitted sweep
    p = [259, 134, 155, 117, 49, 0]
    return [(note(33 + p[min(age, 5)] / 16), decay(age, 128, 4), "thump", 13)]


def kick_punch(age):        # a steeper sweep, the first tick a bright snap
    return [(note(33 + SWEEP[min(age, 6)]), decay(age, 128, 3.2), "snap" if age == 0 else "sine", 13)]


def kick_layered(age):      # the punch, and a click of noise on its own channel
    return kick_punch(age) + [(note(96), 128 if age == 0 else 0, "hiss", 13)]


def kick_sampled(age):      # the kick drawn in a wave, played once from its start
    return [(1 / 0.28, 128 if age < 13 else 0, "kickwave", 13, age == 0)]


def snare_noise(age):       # as the draft
    return [(note(67), decay(age, 128, 5), "hiss", 13)]


def snare_layered(age):     # a body falling 240 to 180 Hz, two noises at clashing pitches
    body = (180 + 60 * math.exp(-age / 0.6), decay(age, 128, 9), "snap" if age == 0 else "thump", 13)
    return [body, (note(70), decay(age, 124, 4), "hiss", 14), (note(70) * 1.37, decay(age, 116, 4), "hiss2", 12)]


def snare_modulated(age):   # noise switching the next channel: true hiss; and the body
    level = decay(age, 128, 4)
    return [(note(82), 128, "hiss", 13, False, None, True),
            (note(64), level, "hiss2", 13, False, (note(71) * 1.21, level, "hiss")),
            (180 + 60 * math.exp(-age / 0.6), decay(age, 120, 10), "thump", 13)]


def hat_noise(age):         # as the draft
    return [(note(66), decay(age, 128, 9), "hiss", 14)]


def hat_metal(age):         # two metallic waves at clashing pitches, as an 808's
    level = decay(age, 128, 16)
    return [(note(76), level, "metal", 14), (note(76) * 1.47, level - 6, "metal2", 15)]


def hat_modulated(age):
    level = decay(age, 128, 14)
    return [(note(90), 128, "hiss", 14, False, None, True),
            (note(84), level, "metal", 14, False, (note(88) * 1.3, level, "hiss2"))]


def clap_layered(age):      # three bursts a tick apart, on three channels, then the tail
    out = []
    for k, pitch in enumerate((67, 69.5, 72)):
        a = age - k
        out.append((note(pitch), decay(a, 120 - 4 * k, 9 if k < 2 else 4) if a >= 0 else 0,
                    "hiss" if k % 2 == 0 else "hiss2", 12 + k))
    return out


def clap_noise(age):
    return [(note(67), decay(age, 128, 5), "hiss", 13)]


# Rendering: hits placed on a two-bar beat.

def render(parts, bars=2):
    """parts: (drum function, beats it hits on, in sixteenths within a bar)."""
    ticks = int(bars * 4 * TICKS_PER_BEAT) + 30
    lanes = []
    for drum, sixteenths in parts:
        starts = sorted(int(round((bar * 16 + s) * TICKS_PER_BEAT / 4)) for bar in range(bars) for s in sixteenths)
        width = len(drum(0))
        lanes.append((drum, starts, width))
    channels = sum(w for _, _, w in lanes)
    board = Board(channels)
    blocks, owed = [], 0
    for tick in range(ticks):
        base = 0
        for drum, starts, width in lanes:
            last = max([s for s in starts if s <= tick], default=None)
            settings = drum(tick - last) if last is not None else [(0, 0, "sine", 13)] * width
            for k, s in enumerate(settings):
                board.set(base + k, *s)
            base += width
        owed += SAMPLE_RATE
        samples, owed = owed // 50, owed % 50
        blocks.append(board.render(samples))
    audio = np.concatenate(blocks) / LEVELS[127] / 4
    return signal.sosfilt(m5x.OUTPUT_FILTER, audio, axis=0)


FOUR = [0, 4, 8, 12]
BACKBEAT = [4, 12]
OFFBEATS = [2, 6, 10, 14]
SIXTEENTHS = list(range(16))

SOLOS = {
    "kick-a-draft": [(kick_fit, FOUR)],
    "kick-b-punch": [(kick_punch, FOUR)],
    "kick-c-layered": [(kick_layered, FOUR)],
    "kick-d-sampled": [(kick_sampled, FOUR)],
    "snare-a-draft": [(snare_noise, BACKBEAT)],
    "snare-b-layered": [(snare_layered, BACKBEAT)],
    "snare-c-modulated": [(snare_modulated, BACKBEAT)],
    "clap-a-draft": [(clap_noise, BACKBEAT)],
    "clap-b-layered": [(clap_layered, BACKBEAT)],
    "hat-a-draft": [(hat_noise, OFFBEATS)],
    "hat-b-metal": [(hat_metal, OFFBEATS)],
    "hat-c-modulated": [(hat_modulated, OFFBEATS)],
}
KITS = {
    "kit-1-layered": [(kick_layered, FOUR), (snare_layered, BACKBEAT), (hat_metal, OFFBEATS)],
    "kit-2-sampled": [(kick_sampled, FOUR), (clap_layered, BACKBEAT), (hat_metal, OFFBEATS)],
    "kit-3-modulated": [(kick_layered, FOUR), (snare_modulated, BACKBEAT), (hat_modulated, OFFBEATS)],
}


def main():
    OUT_DIRPATH.mkdir(parents=True, exist_ok=True)
    reel = []
    for name, parts in {**SOLOS, **KITS}.items():
        audio = render(parts)
        m5x.write_wav(audio, OUT_DIRPATH / f"{name}.wav")
        reel += [audio / np.abs(audio).max(), np.zeros((SAMPLE_RATE // 2, 2))]
        print(OUT_DIRPATH / f"{name}.wav")
    m5x.write_wav(np.concatenate(reel), OUT_DIRPATH / "all-drums.wav")


if __name__ == "__main__":
    main()
