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

The board, as Beebium models it from the schematic (beebium-music-5000; not
yet checked against a recording of a real board):
- the retrigger: hold the frequency at &FFFFFF (the phase held; byte 127
  played, so drum waves end in a silent byte); write the amplitude; write
  the frequency LOW, then HIGH, then MIDDLE (any other order can leave the
  phase near the top and lose the hit); more than a sample later, amplitude
  0, latched at the end of the first full pass: a one-shot.
- modulate (control bit 5) switches all of column r+1's register reads to
  the alternate bank while r's wave sample is positive (or r wrapped), each
  sample. Use modulators in columns 0-6 and 8-14 only: 7 and 15 pair
  differently between emulators.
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


def sampled(f, seed=1) -> bytes:
    """A short hit drawn whole into a wave, normalised, its last byte silent
    (the retrigger holds byte 127)."""
    rng = np.random.default_rng(seed)
    noise = rng.uniform(-1, 1, WAVE_BYTES)
    values = np.array([f(i / WAVE_BYTES, noise[i]) for i in range(WAVE_BYTES)])
    values /= np.abs(values).max()
    wave = bytearray(music5000.encode_sample(v) for v in values)
    wave[127] = 0x80
    return bytes(wave)


def highpassed(seed, cutoff):
    """Noise high-passed at a fraction of the wave's own rate: its energy
    near the top, where a hat's is."""
    rng = np.random.default_rng(seed)
    x = rng.normal(0, 1, WAVE_BYTES * 3)
    y = signal.lfilter(*signal.butter(2, cutoff, btype="high"), x)[WAVE_BYTES:WAVE_BYTES * 2]
    return y / np.abs(y).max()


HAT_NOISE = highpassed(5, 0.45)
OPEN_NOISE = highpassed(6, 0.35)
CLAP_NOISE = highpassed(7, 0.12)


def snare_shape(x, n):      # 128 samples over ~85 ms: a body at 190 Hz and a crack of noise
    t = x * 0.085
    body = math.sin(2 * math.pi * (180 * t + 60 * 0.006 * (1 - math.exp(-t / 0.006)))) * math.exp(-t / 0.03)
    return 0.7 * body + n * math.exp(-t / 0.035) * 0.9


def clap_shape(x, n):       # ~60 ms: three bursts 10 ms apart, then a short tail
    t = x * 0.06
    k = int(x * WAVE_BYTES)
    burst = sum(math.exp(-(t - d) / 0.003) for d in (0, 0.01, 0.02) if t >= d)
    tail = math.exp(-(t - 0.025) / 0.02) if t >= 0.025 else 0
    return CLAP_NOISE[k] * (0.6 * burst + tail)


WAVES = {
    "sine": m5x.harmonic_wave({1: 1}),
    "thump": m5x.harmonic_wave({1: 1, 2: .3, 3: .1}),
    "snap": m5x.harmonic_wave({1: 1, 3: .7, 4: -.5, 6: .6, 7: -.5, 9: .45, 11: .4, 13: -.35, 15: .3}),
    "hiss": m5x.noise_wave(3),
    "hiss2": m5x.noise_wave(11),
    "metal": m5x.harmonic_wave({11: 1, 17: -.9, 23: .8, 29: -.7, 37: .6, 41: -.5, 47: .45, 53: -.4}),
    "metal2": m5x.harmonic_wave({7: 1, 10: -.8, 13: .9, 19: -.7, 26: .6, 31: -.6, 38: .5}),
    "kickwave": sampled_kick(),
    "snarewave": sampled(snare_shape, 2),
    "clapwave": sampled(clap_shape, 3),
    "hatwave": sampled(lambda x, n: HAT_NOISE[int(x * 128)] * math.exp(-x * 4.5), 4),
    "ohatwave": sampled(lambda x, n: OPEN_NOISE[int(x * 128)] * math.exp(-x * 2.2), 5),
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
        self.oneshot = [False] * channels

    def set(self, channel, hz, amplitude, wave, pan, reset=False, alternate=None, modulates=False, oneshot=False):
        super().set(channel, hz, amplitude, wave, pan)
        self.reset[channel] = reset or oneshot
        self.oneshot[channel] = oneshot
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
            if self.oneshot[channel]:       # amplitude 0 just after: latched at the pass's end
                self.pending[channel] = 0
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


def shot(wave, seconds, level=128, pan=13):
    """A wave played once from its start, lasting `seconds`."""
    def play(age):
        return (1 / seconds, level if age == 0 else 0, wave, pan, False, None, False, age == 0)
    return play


def snare_sampled(age):     # the snare drawn in a wave
    return [shot("snarewave", 0.085)(age)]


def snare_sampled_tail(age):    # and a jittered noise tail to carry it
    jitter = [0, 3, -2, 4, -3, 1][min(age, 5)]
    return [shot("snarewave", 0.085)(age), (note(72 + jitter), decay(age - 1, 104, 10) if age else 0, "hiss", 13)]


def clap_sampled(age):
    return [shot("clapwave", 0.06)(age)]


def clap_sampled_tail(age):
    jitter = [0, 3, -2, 4, -3, 1][min(age, 5)]
    return [shot("clapwave", 0.06)(age), (note(70 + jitter), decay(age - 2, 100, 12) if age > 1 else 0, "hiss2", 13)]


def hat_sampled(age):
    return [shot("hatwave", 0.025, pan=14)(age)]


def hat_sampled_fast(age):  # shorter, so brighter
    return [shot("hatwave", 0.016, pan=14)(age)]


def ohat_sampled(age):
    return [shot("ohatwave", 0.09, pan=14)(age)]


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


# The Beeb's own SN76489 noise channel, as another way: a 15-bit shift
# register (white: taps 0 and 1) clocked at 4 MHz / 16 / (16 << rate) for
# rates 0-2 (7.8, 3.9, 1.95 kHz), volume in 2 dB steps (15 silent), written
# a tick at a time by the player; the Beeb's speaker, not the board's filter.

SN_RATES = [4_000_000 / 16 / 32, 4_000_000 / 16 / 64, 4_000_000 / 16 / 128]


def sn_noise(volumes: list[tuple[int, int]], ticks: int, rate: int = 0) -> np.ndarray:
    """volumes: (start tick, list of attenuations a tick) hits; mono at the
    board's rate."""
    n = int(ticks * SAMPLE_RATE / 50)
    att = np.full(ticks, 15)
    for start, levels in volumes:
        for k, a in enumerate(levels):
            if start + k < ticks:
                att[start + k] = min(att[start + k], a)
    shift_hz = SN_RATES[rate]
    shifts = int(n * shift_hz / SAMPLE_RATE) + 2
    reg, bits = 0x4000, np.empty(shifts)
    for i in range(shifts):
        bit = (reg ^ (reg >> 1)) & 1
        bits[i] = 1.0 if reg & 1 else -1.0
        reg = (reg >> 1) | (bit << 14)
    x = bits[(np.arange(n) * shift_hz / SAMPLE_RATE).astype(int)]
    gain = np.where(att == 15, 0, 10 ** (-2 * att / 20))
    x = x * gain[np.minimum((np.arange(n) * 50 // SAMPLE_RATE), ticks - 1)]
    # the Beeb's little speaker and its amplifier: roughly 200 Hz to 6 kHz
    return signal.sosfilt(signal.butter(1, [200, 6000], btype="band", fs=SAMPLE_RATE, output="sos"), x)


def render_with_sn(parts, sn_hits, rate=0, sn_level=0.5, bars=2):
    board = render(parts, bars)
    ticks = int(bars * 4 * TICKS_PER_BEAT) + 30
    hits = [(int(round((bar * 16 + s) * TICKS_PER_BEAT / 4)), levels)
            for bar in range(bars) for s, levels in sn_hits]
    sn = sn_noise(hits, ticks, rate)[:len(board)]
    if not parts:
        board = np.zeros((len(sn), 2))
    return board[:len(sn)] + sn_level * sn[:, None]


SN_SNARE = [0, 1, 2, 4, 6, 8, 11]          # attenuations a tick: a crack, then dying
SN_CLAP = [2, 0, 1, 3, 5, 8, 12]
SN_HAT = [1, 9]
SN_OHAT = [1, 3, 5, 8, 12]


# Rendering: hits placed on a two-bar beat.

def render(parts, bars=2):
    """parts: (drum function, beats it hits on, in sixteenths within a bar)."""
    if not parts:
        return np.zeros((int((bars * 4 * TICKS_PER_BEAT + 30) * SAMPLE_RATE / 50), 2))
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
    "snare-d-sampled": [(snare_sampled, BACKBEAT)],
    "snare-e-sampled-tail": [(snare_sampled_tail, BACKBEAT)],
    "clap-a-draft": [(clap_noise, BACKBEAT)],
    "clap-c-sampled": [(clap_sampled, BACKBEAT)],
    "clap-d-sampled-tail": [(clap_sampled_tail, BACKBEAT)],
    "clap-b-layered": [(clap_layered, BACKBEAT)],
    "hat-a-draft": [(hat_noise, OFFBEATS)],
    "hat-b-metal": [(hat_metal, OFFBEATS)],
    "hat-c-modulated": [(hat_modulated, OFFBEATS)],
    "hat-d-sampled": [(hat_sampled, SIXTEENTHS)],
    "hat-e-sampled-short": [(hat_sampled_fast, SIXTEENTHS)],
    "hat-f-open-sampled": [(ohat_sampled, OFFBEATS)],
    "hat-g-closed-and-open": [(hat_sampled, [0, 1, 3, 4, 5, 7, 8, 9, 11, 12, 13, 15]), (ohat_sampled, OFFBEATS)],
}
KITS = {
    "kit-4-sampled": [(kick_fit, FOUR), (snare_sampled_tail, BACKBEAT), (hat_sampled, [0, 1, 3, 4, 5, 7, 8, 9, 11, 12, 13, 15]),
                      (ohat_sampled, OFFBEATS)],
    "kit-1-layered": [(kick_layered, FOUR), (snare_layered, BACKBEAT), (hat_metal, OFFBEATS)],
    "kit-2-sampled": [(kick_sampled, FOUR), (clap_layered, BACKBEAT), (hat_metal, OFFBEATS)],
    "kit-3-modulated": [(kick_layered, FOUR), (snare_modulated, BACKBEAT), (hat_modulated, OFFBEATS)],
}


SN_SOLOS = {
    "snare-f-sn-noise-with-body": ([(lambda age: [(180 + 60 * math.exp(-age / 0.6), decay(age, 124, 9), "thump", 13)], BACKBEAT)],
                                   [(s, SN_SNARE) for s in BACKBEAT], 1),
    "clap-e-sn-noise": ([], [(s, SN_CLAP) for s in BACKBEAT], 1),
    "hat-h-sn-noise": ([], [(s, SN_HAT) for s in SIXTEENTHS if s % 2 == 0] + [(s, SN_HAT[:1] + [12]) for s in SIXTEENTHS if s % 2], 0),
    "hat-i-sn-open-offbeats": ([], [(s, SN_OHAT) for s in OFFBEATS] + [(s, [6, 14]) for s in (0, 4, 8, 12)], 0),
    "kit-5-board-kick-sn-noise": ([(kick_fit, FOUR), (lambda age: [(180 + 60 * math.exp(-age / 0.6), decay(age, 124, 9), "thump", 13)], BACKBEAT)],
                                  [(s, SN_SNARE) for s in BACKBEAT] + [(s, SN_OHAT[:3]) for s in OFFBEATS] +
                                  [(s, [7, 14]) for s in (1, 3, 5, 7, 9, 11, 13, 15)], 0),
}


def main():
    OUT_DIRPATH.mkdir(parents=True, exist_ok=True)
    for name, (parts, hits, rate) in SN_SOLOS.items():
        audio = render_with_sn(parts, hits, rate)
        m5x.write_wav(audio, OUT_DIRPATH / f"{name}.wav")
        print(OUT_DIRPATH / f"{name}.wav")
    reel = []
    for name, parts in {**SOLOS, **KITS}.items():
        audio = render(parts)
        m5x.write_wav(audio, OUT_DIRPATH / f"{name}.wav")
        reel += [audio / np.abs(audio).max(), np.zeros((SAMPLE_RATE // 2, 2))]
        print(OUT_DIRPATH / f"{name}.wav")
    m5x.write_wav(np.concatenate(reel), OUT_DIRPATH / "all-drums.wav")


if __name__ == "__main__":
    main()
