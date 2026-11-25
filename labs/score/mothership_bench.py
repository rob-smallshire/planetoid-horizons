"""Mothership sounds on the bench: candidates for a board channel given over
to the motherships, driven directly each tick (frequency, amplitude, wave,
stereo) rather than by the score, so it can glide and follow the game.

    python3 labs/score/mothership_bench.py

writes, to labs/out/score:

- mothership-near-<name>.wav: proximity effects over the in-game patrol
  (drift then tune), a mothership approaching from 6 s, overhead from 20 to
  26 s, gone by 36 s, the music ducking by up to DUCK_DB as it nears
  (mostly when close: the closeness squared);
- mothership-calls.wav and mothership-calls-over-patrol.wav: three calls,
  wails that glide between their notes;
- carrier-<name>.wav: a raider carrying a human past the ship (alone: there
  is no music in flight now), rising with the raider's altitude.

The bench's own wave (cluster) goes beyond the board's 14; moan, chosen for
the throb, is now the orchestra's (in place of tine).
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import m5sketch  # noqa: E402
from m5sketch import OUT_DIRPATH, music5000  # noqa: E402

TICKS_PER_SECOND = 50
CENTRE, LEFT_ISH, RIGHT_ISH = 13, 11, 15

m5sketch.EXTRA_WAVES.update({
    # Close high partials over a low fundamental: they beat at its rate, a growl.
    "cluster": music5000.harmonic_wave({11: 1, 12: .9, 13: .85, 14: .7, 15: .5}),
    # (moan, the throb's and the calls', is now the orchestra's.)
})


def smoothstep(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def closeness(t: float) -> float:
    """0 far, 1 overhead: approaching from 6 s, overhead 20-26 s, gone by 36 s."""
    if t < 20:
        return smoothstep((t - 6) / 14)
    return 1 - smoothstep((t - 26) / 10)


def level(c: float, quietest: int = 84, loudest: int = 128) -> int:
    """An amplitude for a closeness: silent when far, then log steps up."""
    return 0 if c <= 0.01 else round(quietest + (loudest - quietest) * c)


# Proximity effects: tick -> (hz, amplitude, wave, stereo position).

def growl(tick: int, t: float, state: dict):
    c = closeness(t)
    return 28 * 2 ** c, level(c), "cluster", CENTRE


def throb(tick: int, t: float, state: dict):
    c = closeness(t)
    state["phase"] = state.get("phase", 0.0) + (1.0 + 5.0 * c) / TICKS_PER_SECOND
    dip = 22 * (0.5 - 0.5 * math.cos(2 * math.pi * state["phase"]))
    return 55 * 2 ** (c * 7 / 12), max(0, level(c) - round(dip)) if c > 0.01 else 0, "moan", CENTRE


def throb3(tick: int, t: float, state: dict):
    """The throb, and near the ship two channels more, borrowed from the
    ducked music: one a few cents sharp (the two beating slowly), one an
    octave down; their level rising from 60% of the way in."""
    hz, amp, wave, _ = throb(tick, t, state)
    extra = smoothstep((closeness(t) - 0.6) / 0.4)
    borrowed = 0 if extra <= 0 else max(0, amp - round(40 * (1 - extra)))
    return [(hz, amp, wave, CENTRE),
            (hz * 2 ** (4 / 1200), borrowed, wave, LEFT_ISH),
            (hz / 2, borrowed, wave, RIGHT_ISH)]


def theremin(tick: int, t: float, state: dict):
    c = closeness(t)
    wobble = 0.8 * math.sin(2 * math.pi * 0.35 * t) + 0.12 * math.sin(2 * math.pi * 6.25 * t)
    return 196 * 2 ** (c + wobble / 12), level(c, 76, 120), "sine", RIGHT_ISH


def siren(tick: int, t: float, state: dict):
    c = closeness(t)
    period = 5.0 - 3.8 * c
    state["phase"] = state.get("phase", 0.0) + 1 / (period * TICKS_PER_SECOND)
    tri = 1 - abs(2 * (state["phase"] % 1) - 1)
    return 110 * 2 ** (tri + c * 0.5), level(c, 76, 120), "hollow", LEFT_ISH


EFFECTS = {"growl": growl, "throb": throb, "throb3": throb3, "theremin": theremin, "siren": siren}


# Calls: (seconds, semitones from the base) breakpoints, glided between.

CALLS = {
    # "Ul-la": a held note, a quick fall of a minor third, held and dying.
    "ulla": (330, [(0, 0), (0.35, 0), (0.47, -3), (1.6, -3)]),
    # Up a tritone, held, then a slow fall of an octave: a dying moan.
    "moan": (247, [(0, 0), (0.25, 6), (0.85, 6), (1.65, -6)]),
    # A horn: a fifth up, held, the vibrato deepening.
    "horn": (196, [(0, 0), (0.5, 0), (0.6, 7), (1.7, 7)]),
}
CALL_RELEASE = 0.5


def call_effect(starts: list[tuple[float, str]]):
    def effect(tick: int, t: float, state: dict):
        for start, name in starts:
            base, points = CALLS[name]
            local = t - start
            end = points[-1][0]
            if not 0 <= local < end + CALL_RELEASE:
                continue
            semitones = points[-1][1]
            for (t0, s0), (t1, s1) in zip(points, points[1:]):
                if t0 <= local < t1:
                    semitones = s0 + (s1 - s0) * (local - t0) / (t1 - t0)
                    break
            depth = 0.1 + 0.25 * min(1.0, local / end)          # semitones, deepening
            semitones += depth * math.sin(2 * math.pi * 6.25 * local)
            if local < 0.08:
                amp = round(124 * local / 0.08)
            elif local < end:
                amp = 124
            else:
                amp = round(124 - 64 * (local - end) / CALL_RELEASE)
            return base * 2 ** (semitones / 12), max(0, amp), "moan", CENTRE
        return 100, 0, "moan", CENTRE
    return effect


DUCK_DB = 24                        # the music, quieter by this with a mothership overhead


def ducked(bed: np.ndarray) -> np.ndarray:
    """The music ducking as a mothership closes in (the conductor's level)."""
    t = np.arange(len(bed)) / music5000.SAMPLE_RATE
    c = np.vectorize(closeness)(t[::256])
    gain = np.repeat(10 ** (-DUCK_DB * c ** 2 / 20), 256)[:len(bed)]     # (mostly when close)
    return bed * gain[:, None]


# A raider carrying a human, passing the ship: closeness 0-1 (near from 2 s,
# closest 9-12 s, gone by 18 s), its altitude rising as it carries the human
# up, and its place left to right. The sound's pitch rises with altitude.

PANS = [8, 11, 12, 13, 14, 15, 0]       # left to right


def carrier(t: float) -> tuple[float, float, int]:
    if t < 9:
        c = smoothstep((t - 2) / 7)
    elif t < 12:
        c = 1.0
    else:
        c = 1 - smoothstep((t - 12) / 6)
    altitude = smoothstep((t - 2) / 16)
    x = min(1.0, max(0.0, (t - 2) / 16))
    return c, altitude, PANS[round(x * 6)]


def keen(tick: int, t: float, state: dict):
    """Two tones a semitone apart, beating, one wavering: rising an octave
    with the raider's altitude."""
    c, a, pan = carrier(t)
    hz = 262 * 2 ** a
    waver = 0.15 * math.sin(2 * math.pi * 5 * t)
    amp = level(c, 80, 120)
    return [(hz, amp, "hollow", pan), (hz * 2 ** ((1 + waver) / 12), amp, "hollow", pan)]


def cry(tick: int, t: float, state: dict):
    """A voice falling, again and again, like a cry for help: higher as the
    human is carried up."""
    c, a, pan = carrier(t)
    period, local = 1.3, t % 1.3
    base = 392 * 2 ** (a * 7 / 12)
    if local < 0.05:
        env = local / 0.05
    elif local < 0.65:
        env = 1.0
    elif local < 0.85:
        env = 1 - (local - 0.65) / 0.2
    else:
        env = 0.0
    fall = -5 * min(1.0, local / 0.65)
    amp = round(level(c, 84, 124) * env) if c > 0.01 else 0
    return (base * 2 ** ((fall + 0.2 * math.sin(2 * math.pi * 6.25 * local)) / 12), amp, "moan", pan)


def whine(tick: int, t: float, state: dict):
    """Pure tones a tritone apart, trembling: glassy, wrong."""
    c, a, pan = carrier(t)
    hz = 523 * 2 ** (a * 5 / 12)
    dip = round(26 * (0.5 - 0.5 * math.cos(2 * math.pi * 7 * t)))
    amp = max(0, level(c, 80, 120) - dip) if c > 0.01 else 0
    return [(hz, amp, "sine", pan), (hz * 2 ** 0.5, amp, "sine", pan)]


CARRIERS = {"keen": keen, "cry": cry, "whine": whine}


def render_channel(effect, ticks: int) -> np.ndarray:
    """Board channels driven tick by tick (an effect gives one, or a list),
    through the board's filter."""
    from scipy import signal
    from stratagem import m5_synth
    numbers = {name: n for n, name in enumerate(music5000.WAVES)}
    board = m5_synth.Board()
    blocks, owed, state = [], 0, {}
    for tick in range(ticks):
        channels = effect(tick, tick / TICKS_PER_SECOND, state)
        for channel, (hz, amp, wave, position) in enumerate(channels if isinstance(channels, list) else [channels]):
            board.frequency[channel] = music5000.frequency_register(hz)
            board.wave[channel] = numbers[wave]
            board.pending[channel] = amp
            board.left[channel] = m5_synth.left_share(position)
        owed += music5000.SAMPLE_RATE
        samples, owed = owed // TICKS_PER_SECOND, owed % TICKS_PER_SECOND
        blocks.append(board.render(samples))
    return signal.sosfilt(m5_synth.OUTPUT_FILTER, np.concatenate(blocks), axis=0)


def main() -> None:
    bed, _, ticks = m5sketch.render_audio("ingame", chain=["drift", "tune"])
    from stratagem import m5_synth
    for name, effect in EFFECTS.items():
        sound = render_channel(effect, ticks)
        filepath = OUT_DIRPATH / f"mothership-near-{name}.wav"
        m5_synth.write_wav(ducked(bed)[:len(sound)] + sound[:len(bed)], filepath)
        print(filepath)
    for name, effect in CARRIERS.items():
        filepath = OUT_DIRPATH / f"carrier-{name}.wav"
        m5_synth.write_wav(render_channel(effect, 20 * TICKS_PER_SECOND), filepath)
        print(filepath)
    calls = [(1.0, "ulla"), (5.0, "moan"), (9.0, "horn")]
    alone = render_channel(call_effect(calls), 12 * TICKS_PER_SECOND)
    m5_synth.write_wav(alone, OUT_DIRPATH / "mothership-calls.wav")
    over = render_channel(call_effect([(6 + s, n) for s, n in calls] + [(24 + s, n) for s, n in calls]), ticks)
    m5_synth.write_wav(bed[:len(over)] + over[:len(bed)], OUT_DIRPATH / "mothership-calls-over-patrol.wav")
    print(OUT_DIRPATH / "mothership-calls.wav", OUT_DIRPATH / "mothership-calls-over-patrol.wav")


if __name__ == "__main__":
    main()
