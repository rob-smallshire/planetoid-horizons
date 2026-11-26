"""Fitting Music 5000 sounds to targets: a recording of the sound wanted
(cut from the reference track, a sample, or a clean reference synth), and
the board's sound for a set of parameters (m5x), compared as the ear might,
spectrogram against spectrogram, both through the board's output filter
(nothing above it can count); the parameters refined until they match.

    python3 labs/score/fit.py orchhit kick ...    # writes labs/out/score/sounds/

For each sound: <name>-target.wav (as the board's filter leaves it),
<name>-m5.wav (the fit) and <name>-pair.wav (target, then fit, twice), and
the fitted parameters, printed and saved to <name>.json.
"""

from __future__ import annotations

import json
import math
import sys
from dataclasses import asdict
from pathlib import Path

import numpy as np
from scipy import signal

sys.path.insert(0, str(Path(__file__).resolve().parent))
import m5x  # noqa: E402
from m5x import Note, Patch, SAMPLE_RATE  # noqa: E402

SCORE_DIRPATH = Path(__file__).resolve().parent
SOUNDS_DIRPATH = SCORE_DIRPATH.parent / "out" / "score" / "sounds"
TICK = SAMPLE_RATE // 50


# Comparing sounds.

N_FFT, HOP = 1024, 256
FREQS = np.fft.rfftfreq(N_FFT, 1 / SAMPLE_RATE)
# Bands a sixth of an octave wide, 40 Hz to 6 kHz, each counting about
# equally, as critical bands do: harmonics of low notes still resolve, and
# a noise is judged by its colour, not its every grain.
EDGES = 40 * 2 ** (np.arange(0, 44) / 6)
BANDS = np.array([(FREQS >= lo) & (FREQS < hi) for lo, hi in zip(EDGES, EDGES[1:])], float)
BANDS = BANDS[BANDS.sum(1) > 0]
BANDS /= BANDS.sum(1, keepdims=True)


def spectrogram(mono: np.ndarray) -> np.ndarray:
    _, _, z = signal.stft(mono, SAMPLE_RATE, nperseg=N_FFT, noverlap=N_FFT - HOP, boundary=None)
    return np.sqrt(BANDS @ np.abs(z) ** 2)


def db(s: np.ndarray, ref: float) -> np.ndarray:
    return np.maximum(20 * np.log10(s / ref + 1e-9), -60)


def loss(target: np.ndarray, candidate: np.ndarray) -> float:
    """Spectrogram distance, dB, each normalised to its own loudest band:
    the sound's colour over time, not its level; and its loudness over
    time, which the ear follows closely."""
    n = min(target.shape[1], candidate.shape[1])
    t, c = target[:, :n], candidate[:, :n]
    shape = np.sqrt(((db(t, t.max()) - db(c, c.max())) ** 2).mean())
    te, ce = (np.sqrt((x ** 2).sum(0)) for x in (t, c))
    envelope = np.sqrt(((db(te, te.max()) - db(ce, ce.max())) ** 2).mean())
    return float(shape + envelope)


def mono(audio: np.ndarray) -> np.ndarray:
    return audio.mean(axis=1) if audio.ndim == 2 else audio


def board_filtered(audio: np.ndarray, rate: int) -> np.ndarray:
    """A target at the board's rate, through the board's output filter."""
    audio = signal.resample_poly(audio, SAMPLE_RATE, rate) if rate != SAMPLE_RATE else audio
    return signal.sosfilt(m5x.OUTPUT_FILTER, audio)


# Searching: a simple evolution strategy over a box of parameters, some whole numbers.

def search(objective, lows, highs, integer, iterations=600, population=16, seed=1, start=None):
    rng = np.random.default_rng(seed)
    lows, highs = np.array(lows, float), np.array(highs, float)
    integer = np.array(integer, bool)

    def clip(x):
        x = np.clip(x, lows, highs)
        return np.where(integer, np.round(x), x)

    best = clip(np.array(start, float)) if start is not None else clip(rng.uniform(lows, highs))
    best_loss = objective(best)
    sigma = (highs - lows) / 4
    for i in range(iterations // population):
        trials = [clip(best + rng.normal(0, 1, len(best)) * sigma) for _ in range(population)]
        losses = [objective(x) for x in trials]
        j = int(np.argmin(losses))
        if losses[j] < best_loss:
            best, best_loss = trials[j], losses[j]
            sigma *= 1.1
        else:
            sigma *= 0.85
        sigma = np.maximum(sigma, (highs - lows) / 200)
    return best, best_loss


# Wave families: a saw (or square) through a low-pass, harmonics up to a cutoff.

def lowpass_wave(cutoff: float, shape: str = "saw", resonance: float = 0.0, top: int = 40) -> bytes:
    amps = {}
    for n in range(1, top + 1):
        if shape == "square" and n % 2 == 0:
            continue
        base = 1 / n
        x = n / cutoff
        gain = 1 / math.sqrt(1 + x ** 4)            # 2-pole
        gain *= 1 + resonance * math.exp(-((x - 1) ** 2) / 0.05)
        amps[n] = base * gain
    return m5x.harmonic_wave(amps)


def save(name: str, target: np.ndarray, fit: np.ndarray, params: dict) -> None:
    SOUNDS_DIRPATH.mkdir(parents=True, exist_ok=True)
    m5x.write_wav(np.stack([target, target], 1), SOUNDS_DIRPATH / f"{name}-target.wav")
    m5x.write_wav(np.stack([fit, fit], 1), SOUNDS_DIRPATH / f"{name}-m5.wav")
    gap = np.zeros(SAMPLE_RATE // 3)
    t, f = target / np.abs(target).max(), fit / np.abs(fit).max()
    pair = np.concatenate([t, gap, f, gap, t, gap, f])
    m5x.write_wav(np.stack([pair, pair], 1), SOUNDS_DIRPATH / f"{name}-pair.wav")
    (SOUNDS_DIRPATH / f"{name}.json").write_text(json.dumps(params, indent=1, default=str))


# Sounds: each a target and a model, the model's parameters (name, low,
# high, whole) and how they make a patch, notes and waves.

def load_audio(filepath: Path, start: float, seconds: float) -> np.ndarray:
    import librosa
    y, rate = librosa.load(filepath, sr=SAMPLE_RATE, mono=True, offset=start, duration=seconds)
    return signal.sosfilt(m5x.OUTPUT_FILTER, y)


class Model:
    params: list[tuple[str, float, float, bool]] = []
    ticks = 30
    start: dict | None = None

    def target(self) -> np.ndarray:
        raise NotImplementedError

    def build(self, p: dict):
        raise NotImplementedError

    def render(self, p: dict) -> np.ndarray:
        waves, tracks = self.build(p)
        return mono(m5x.render(waves, tracks, self.ticks))

    def fit(self, iterations=1500, seeds=(1, 2, 3)):
        target = self.target()
        ts = spectrogram(target)
        names = [n for n, *_ in self.params]

        def objective(x):
            return loss(ts, spectrogram(self.render(dict(zip(names, x)))))

        best = None
        start = [self.start[n] for n in names] if self.start else None
        for seed in seeds:
            x, l = search(objective, [p[1] for p in self.params], [p[2] for p in self.params],
                          [p[3] for p in self.params], iterations=iterations, seed=seed, start=start)
            print(f"  seed {seed}: {l:.2f} dB")
            if best is None or l < best[1]:
                best = (x, l)
        p = dict(zip(names, (float(v) for v in best[0])))
        return target, self.render(p), p, best[1]


def harmonics_from(p: dict, prefix: str, count: int) -> dict[int, float]:
    return {n: p[f"{prefix}{n}"] for n in range(1, count + 1) if abs(p[f"{prefix}{n}"]) > 0.01}


def filtered_harmonics(h: dict[int, float], cutoff: float) -> dict[int, float]:
    return {n: a / math.sqrt(1 + (n / cutoff) ** 4) for n, a in h.items()}


ORCH_FILEPATH = SCORE_DIRPATH.parent / "refs" / "orchestra-hit.ogg"


class OrchHit(Model):
    """The orchestra hit (after the Fairlight's ORCH5, from a sample of it):
    a root at two octaves on a wave rich in the major chord's partials
    (3: the fifth, 5: the third), a detuned double for the ensemble, its
    wave dulling over three stages, its pitch settling from a little sharp;
    a burst of noise on the bite."""
    ticks = 30
    H = 12
    params = ([(f"h{n}", 0.0, 1.0, False) for n in range(1, 13)] +
              [("stage_ticks", 1, 5, True), ("cutoff1", 2, 10, False), ("cutoff2", 1, 5, False),
               ("decay", 2, 24, True), ("sustain", 0, 100, True), ("release", 2, 24, True),
               ("length", 2, 20, True), ("bend", 0, 48, True), ("bend_ticks", 1, 6, True),
               ("octave_down", 0, 40, True), ("double", 0, 40, True), ("detune", 1, 6, True),
               ("noise_level", 0, 60, True), ("noise_pitch", 40, 100, True), ("noise_decay", 8, 64, True)])

    def target(self):
        return load_audio(ORCH_FILEPATH, 0.27, self.ticks / 50)

    def build(self, p):
        h = harmonics_from(p, "h", self.H) or {1: 1}
        waves = {"orch": m5x.harmonic_wave(h),
                 "orch2": m5x.harmonic_wave(filtered_harmonics(h, p["cutoff1"])),
                 "orch3": m5x.harmonic_wave(filtered_harmonics(h, p["cutoff2"])),
                 "hiss": m5x.noise_wave(3)}
        bend = [round(p["bend"] * (1 - t / p["bend_ticks"])) for t in range(int(p["bend_ticks"]) + 1)]
        st = int(p["stage_ticks"])
        patch = Patch("orch", attack=128, decay=int(p["decay"]), sustain=int(p["sustain"]),
                      release=int(p["release"]), waves=[("orch", st), ("orch2", st), ("orch3", 1)], pitch=bend)
        noise = Patch("hiss", attack=128, decay=int(p["noise_decay"]), sustain=0, release=64)
        root = 48 - 0.17                       # C3, the sample a little flat
        length = int(p["length"])
        return waves, [(patch, [Note(0, length, root + 12)]),
                       (patch, [Note(0, length, root + 12, quieter=int(p["double"]), detune=int(p["detune"]))]),
                       (patch, [Note(0, length, root, quieter=int(p["octave_down"]))]),
                       (noise, [Note(0, 2, p["noise_pitch"], quieter=int(p["noise_level"]))])]


def ref_target(name: str):
    import refsynth
    return signal.sosfilt(m5x.OUTPUT_FILTER, refsynth.SOUNDS[name]())


def blend_harmonics(mix: float, count: int = 24) -> dict[int, float]:
    """Saw (mix 1) to square (mix 0)."""
    return {n: mix / n + ((1 - mix) / n if n % 2 else 0) for n in range(1, count + 1)}


class Kick(Model):
    """The kick, after the track's: a pitch envelope sweeping a near-sine
    from about 290 Hz to the note (A1) in a few ticks, and a click."""
    ticks = 22
    params = ([("h2", 0, 0.6, False), ("h3", 0, 0.3, False)] +
              [(f"p{t}", 0, 640, True) for t in range(5)] +
              [("decay", 0, 12, True), ("sustain", 0, 128, True), ("release", 1, 16, True), ("length", 2, 20, True),
               ("click", 0, 80, True), ("click_pitch", 60, 110, True)])

    def target(self):
        return ref_target("kick")

    def build(self, p):
        waves = {"thump": m5x.harmonic_wave({1: 1, 2: p["h2"], 3: p["h3"]}), "hiss": m5x.noise_wave(3)}
        sweep = [int(p[f"p{t}"]) for t in range(5)] + [0]
        body = Patch("thump", attack=128, decay=int(p["decay"]), sustain=int(p["sustain"]),
                     release=int(p["release"]), pitch=sweep)
        click = Patch("hiss", attack=128, decay=64, sustain=0, release=64)
        return waves, [(body, [Note(0, int(p["length"]), 33)]),
                       (click, [Note(0, 1, p["click_pitch"], quieter=int(p["click"]))])]


class Drum(Model):
    """A pitched drum (snare, tom): a near-sine body swept by a pitch
    envelope, and, for the snare, noise beside it."""

    def __init__(self, name, note, ticks, noise=True):
        self.name, self.note, self.ticks, self.noisy = name, note, ticks, noise
        self.params = ([("h2", 0, 0.5, False)] + [(f"p{t}", 0, 192, True) for t in range(4)] +
                       [("decay", 1, 24, True), ("release", 1, 24, True), ("length", 1, 10, True)])
        if noise:
            self.params += [("noise", 0, 40, True), ("noise_pitch", 60, 120, True),
                            ("noise_decay", 1, 24, True)]

    def target(self):
        return ref_target(self.name)

    def build(self, p):
        waves = {"thump": m5x.harmonic_wave({1: 1, 2: p["h2"]}), "hiss": m5x.noise_wave(3)}
        sweep = [int(p[f"p{t}"]) for t in range(4)] + [0]
        body = Patch("thump", attack=128, decay=int(p["decay"]), sustain=0, release=int(p["release"]), pitch=sweep)
        tracks = [(body, [Note(0, int(p["length"]), self.note)])]
        if self.noisy:
            noise = Patch("hiss", attack=128, decay=int(p["noise_decay"]), sustain=0, release=int(p["noise_decay"]))
            tracks.append((noise, [Note(0, int(p["length"]), p["noise_pitch"], quieter=int(p["noise"]))]))
        return waves, tracks


# A shared table of pseudo-random offsets, -1 to 1, for jittering a noise's
# pitch each tick: the board's noise is a loop of 128 samples, so at any one
# pitch it is a buzz of harmonics; moved about every tick, it smears to a hiss.
JITTER = [0.62, -0.91, 0.18, -0.35, 0.97, -0.08, -0.66, 0.41, -0.99, 0.73, 0.05, -0.52, 0.88, -0.24, 0.31, -0.79]


class Noise(Model):
    """A noise sound (clap, hats, crash, riser): the 128-sample noise wave,
    its pitch its colour, jittered each tick, swept by a pitch envelope; an
    envelope; for the clap, a second, later burst."""

    def __init__(self, name, ticks, swept=False, burst=False, wave="hiss"):
        self.name, self.ticks, self.swept, self.burst, self.wave = name, ticks, swept, burst, wave
        self.params = [("pitch", 20, 110, True), ("jitter", 0, 192, True), ("attack", 1, 128, True),
                       ("decay", 0, 64, True), ("sustain", 0, 128, True), ("release", 1, 64, True),
                       ("length", 1, ticks, True)]
        if swept:
            self.params += [("sweep", -48 * 16, 64 * 16, True)]
        if burst:
            self.params += [("burst_at", 1, 3, True), ("burst", 0, 40, True)]

    def target(self):
        return ref_target(self.name)

    def envelope(self, p):
        return [round((p["sweep"] * t / self.ticks if self.swept else 0) + p["jitter"] * JITTER[t % 16])
                for t in range(self.ticks)]

    def build(self, p):
        waves = {"hiss": m5x.noise_wave(3), "metal": m5x.harmonic_wave(
            {11: 1, 17: -.9, 23: .8, 29: -.7, 37: .6, 41: -.5, 47: .45, 53: -.4})}
        patch = Patch(self.wave, attack=int(p["attack"]), decay=int(p["decay"]), sustain=int(p["sustain"]),
                      release=int(p["release"]), pitch=self.envelope(p))
        tracks = [(patch, [Note(0, int(p["length"]), p["pitch"])])]
        if self.burst:
            tracks.append((patch, [Note(int(p["burst_at"]), int(p["length"]), p["pitch"], quieter=int(p["burst"]))]))
        return waves, tracks


class Tone(Model):
    """A pitched synth: a saw-to-square wave dulling through three stages (a
    filter's sweep), an envelope, a detuned double (the ensemble) and a sub
    an octave down; vibrato for the leads."""

    def __init__(self, name, note, ticks, length, sub=False, double=True, vibrato=False):
        self.name, self.note, self.ticks, self.length = name, note, ticks, length
        self.sub, self.double, self.vibrato = sub, double, vibrato
        self.params = [("mix", 0, 1, False), ("cutoff0", 1, 24, False), ("fall1", 0.15, 1, False),
                       ("fall2", 0.15, 1, False), ("stage0", 1, 6, True), ("stage1", 1, 8, True),
                       ("attack", 2, 128, True), ("decay", 0, 24, True), ("sustain", 0, 128, True),
                       ("release", 1, 48, True)]
        if double:
            self.params += [("double", 0, 48, True), ("detune", 1, 7, True)]
        if sub:
            self.params += [("sub", 0, 48, True)]

    def target(self):
        return ref_target(self.name)

    def build(self, p):
        h = blend_harmonics(p["mix"])
        # the filter only ever closes: each stage's cutoff a fall from the last's
        cutoffs = [p["cutoff0"], p["cutoff0"] * p["fall1"], p["cutoff0"] * p["fall1"] * p["fall2"]]
        p.update({f"cutoff{k}": c for k, c in enumerate(cutoffs)})
        waves = {f"{self.name}{k}": m5x.harmonic_wave(filtered_harmonics(h, cutoffs[k])) for k in range(3)}
        waves["sine"] = m5x.harmonic_wave({1: 1})
        n = self.name
        patch = Patch(f"{n}0", attack=int(p["attack"]), decay=int(p["decay"]), sustain=int(p["sustain"]),
                      release=int(p["release"]), vibrato=20 if self.vibrato else 0,
                      waves=[(f"{n}0", int(p["stage0"])), (f"{n}1", int(p["stage1"])), (f"{n}2", 1)])
        tracks = [(patch, [Note(0, self.length, self.note)])]
        if self.double:
            tracks.append((patch, [Note(0, self.length, self.note, quieter=int(p["double"]), detune=int(p["detune"]))]))
        if self.sub:
            sub = Patch("sine", attack=128, decay=int(p["decay"]), sustain=int(p["sustain"]), release=int(p["release"]))
            tracks.append((sub, [Note(0, self.length, self.note, quieter=int(p["sub"]))]))
        return waves, tracks


MODELS = {
    "orchhit": OrchHit,
    "kick": Kick,
    "snare": lambda: Drum("snare", 54, 15),
    "tom": lambda: Drum("tom", 45, 20, noise=False),
    "clap": lambda: Noise("clap", 18, burst=True),
    "hat": lambda: Noise("hat", 6),
    "ohat": lambda: Noise("ohat", 20),
    "hatm": lambda: Noise("hat", 6, wave="metal"),
    "crash": lambda: Noise("crash", 100),
    "riser": lambda: Noise("riser", 180, swept=True),
    "bass": lambda: Tone("bass", 33, 16, 4, sub=True),
    "pluck": lambda: Tone("pluck", 69, 25, 20),
    "lead": lambda: Tone("lead", 76, 60, 45, vibrato=True),
    "pad": lambda: Tone("pad", 69, 100, 75),
}


# The orchestra: the fits made into one bank's instruments. The board holds
# 14 waves, so the fitted waves are pooled and clustered, each instrument's
# stages given the nearest of the few kept.

def wave_spectrum(wave: bytes) -> np.ndarray:
    """A wave's harmonics 1-24, in dB: what tells waves apart."""
    v = m5x.wave_values(wave)
    h = np.abs(np.fft.rfft(v))[1:25]
    return 20 * np.log10(h / h.max() + 1e-3)


def cluster(waves: dict[str, bytes], keep: int, fixed: list[str]) -> dict[str, str]:
    """Each wave's stand-in among `keep` (k-medoids by spectral distance),
    the fixed ones kept as themselves."""
    names = list(waves)
    spectra = {n: wave_spectrum(waves[n]) for n in names}
    dist = {(a, b): float(np.sqrt(((spectra[a] - spectra[b]) ** 2).mean())) for a in names for b in names}
    free = [n for n in names if n not in fixed]
    k = keep - len(fixed)
    medoids = free[:: max(1, len(free) // k)][:k]
    for _ in range(20):
        assign = {n: min(medoids + fixed, key=lambda m: dist[n, m]) for n in names}
        new = []
        for m in medoids:
            members = [n for n in free if assign[n] == m] or [m]
            new.append(min(members, key=lambda c: sum(dist[c, x] for x in members)))
        if new == medoids:
            break
        medoids = new
    return {n: min(medoids + fixed, key=lambda m: dist[n, m]) for n in names}


def load_fit(name: str) -> dict:
    return json.loads((SOUNDS_DIRPATH / f"{name}.json").read_text())


def orchestra() -> None:
    """Writes labs/score/orchestra-flight.m5 from the fits."""
    import refsynth  # noqa: F401  (the targets' module, for the record)
    waves, insts = {}, []

    def add_wave(name, wave):
        waves[name] = wave

    # drums
    k = load_fit("kick")
    add_wave("thump", m5x.harmonic_wave({1: 1, 2: k["h2"], 3: k["h3"]}))
    add_wave("hiss", m5x.noise_wave(3))
    sweep = ",".join(str(int(k[f"p{t}"])) for t in range(5)) + ",0"
    click = "waves=hiss:1,thump " if k["click"] < 24 else ""
    # as the user chose it on the drum bench (kick-a): the fitted sweep, dying 4 steps a tick
    insts.append(f"inst kick: wave=thump attack=128 decay=4 sustain=-48 release=4 {click}pitch={sweep}")
    for name in ("snare", "tom"):
        d = load_fit(name)
        sweep = ",".join(str(int(d[f"p{t}"])) for t in range(4)) + ",0"
        insts.append(f"inst {name}: wave=thump attack=128 decay={int(d['decay'])} sustain=-48 "
                     f"release={int(d['release'])} pitch={sweep}")
        if name == "snare":     # its noise: the clap voice plays it alongside
            insts.append(f"inst snoise: wave=hiss attack=128 decay={int(d['noise_decay'])} sustain=-48 "
                         f"release={int(d['noise_decay'])}")
    # the drums drawn whole into waves, played once (drum_bench: the user's picks
    # snare-e, clap-d, hat-d), and the noise tails beside the snare and clap
    import drum_bench
    for name, seconds in (("snarewave", 0.085), ("clapwave", 0.06), ("hatwave", 0.025)):
        add_wave(name, drum_bench.WAVES[name])
        insts.append(f"inst {name[:-4]}hit: wave={name} oneshot={seconds}  # c4 plays it as drawn")
    insts.append("inst tail: wave=hiss attack=128 decay=11 sustain=-48 release=11 pitch=0,48,-32,64,-48,16"
                 "  # the snare's and clap's noise tail, a step after them; play at c5")
    # set by hand: the fits buzzed (crash) and swept the wrong way (riser)
    insts.append("inst crash: wave=hiss attack=128 decay=3 sustain=-48 release=3 pan=L2 "
                 "pitch=112,-164,32,-63,175,-14,-119,74,-178,131,9,-94,158,-43,56,-142  # play at o4 f+")
    insts.append("inst riser: wave=hiss attack=1 decay=0 sustain=0 release=16 pitch=0@0,768@180"
                 "  # play at o2 c: four octaves up over two bars, swelling")
    # pitched: their stage waves pooled
    tones = {}
    for name in ("bass", "pluck", "lead", "pad"):
        t = load_fit(name)
        h = blend_harmonics(t["mix"])
        for s in range(3):
            tones[f"{name}{s}"] = m5x.harmonic_wave(filtered_harmonics(h, t[f"cutoff{s}"]))
    o = load_fit("orchhit")
    oh = harmonics_from(o, "h", OrchHit.H)
    tones["orch0"] = m5x.harmonic_wave(oh)
    tones["orch1"] = m5x.harmonic_wave(filtered_harmonics(oh, o["cutoff1"]))
    tones["orch2"] = m5x.harmonic_wave(filtered_harmonics(oh, o["cutoff2"]))
    stand_in = cluster(tones, 14 - len(waves), fixed=["orch0"])
    for name in sorted(set(stand_in.values())):
        add_wave(name, tones[name])
    for name in ("bass", "pluck", "lead", "pad"):
        t = load_fit(name)
        seq = [stand_in[f"{name}{s}"] for s in range(3)]
        stages = f"{seq[0]}:{int(t['stage0'])},{seq[1]}:{int(t['stage1'])},{seq[2]}"
        extra = {"lead": " vibrato=20 depth=7 glide=2 pan=L1 pump=12,9,6,3,0",
                 "pad": " pump=40,32,24,16,10,6,3,0", "pluck": " pan=L2", "bass": ""}[name]
        insts.append(f"inst {name}: wave={seq[0]} attack={int(t['attack'])} decay={int(t['decay'])} "
                     f"sustain={sus(t['sustain'])} release={int(t['release'])} waves={stages}{extra}")
    bend = [round(o["bend"] * (1 - i / o["bend_ticks"])) for i in range(int(o["bend_ticks"]) + 1)]
    st = int(o["stage_ticks"])
    seq = [stand_in[f"orch{s}"] for s in range(3)]
    insts.append(f"inst orch: wave={seq[0]} attack=128 decay={int(o['decay'])} sustain={sus(o['sustain'])} "
                 f"release={int(o['release'])} waves={seq[0]}:{st},{seq[1]}:{st},{seq[2]} "
                 f"pitch={','.join(map(str, bend))}")
    lines = ["# The flight's orchestra: bank 7's own 14 waves and the instruments made",
             "# of them, written by fit.py from its fits (labs/out/score/sounds/*.json):",
             "# each sound fitted to the reference track's or a clean target's, its",
             "# waves pooled and clustered to the board's 14. Edit by hand after; read",
             "# by m5flight.py (the extended keys: waves, pitch, glide, pump).", ""]
    for name, wave in waves.items():
        lines.append(f"wave {name}: bytes " + wave.hex())
    lines.append("")
    lines += insts
    (SCORE_DIRPATH / "orchestra-flight.m5").write_text("\n".join(lines) + "\n")
    print(SCORE_DIRPATH / "orchestra-flight.m5", f"{len(waves)} waves", stand_in)


def sus(amplitude: float) -> str:
    """A sustain amplitude as the orchestra writes it, dB below full."""
    return f"{-(128 - amplitude) * 6.0206 / 16:.1f}"


def librosa_note(midi: float) -> str:
    names = "c c+ d d+ e f f+ g g+ a a+ b".split()
    m = int(round(midi))
    return f"o{m // 12 - 1} {names[m % 12]}"


def main() -> None:
    if sys.argv[1:] == ["orchestra"]:
        orchestra()
        return
    for name in sys.argv[1:]:
        print(name)
        target, fit, params, l = MODELS[name]().fit()
        params["loss_db"] = l
        save(name, target, fit, params)
        print(" ", json.dumps(params))


if __name__ == "__main__":
    main()
