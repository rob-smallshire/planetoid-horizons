"""The flight piece, rendered through the extended voice (m5x): the score's
MML as m5sketch reads it, played by instruments with wave sequences, pitch
envelopes, glides and pumps.

    python3 labs/score/m5flight.py flight [--loops N] [--open] [--bars A-B]

reads labs/score/orchestra-flight.m5 (its own 14 waves: the flight's bank,
bank 7, writes them to the board when flight starts) and
labs/score/<piece>.m5; writes labs/out/score/<piece>.wav.

The orchestra's notation is m5sketch's, and more:

    wave pluck0: lowpass mix=.8 cutoff=9       # saw (mix 1) to square (0), its harmonics
                                               #   through a 2-pole low-pass at a harmonic
    wave pluck1: bytes 80a3...                 # the 128 bytes themselves, as fit.py writes them
    inst pluck: wave=pluck0 attack=128 decay=6 sustain=-20 release=8
        waves=pluck0:2,pluck1:2,pluck2         # a wave sequence: (wave:ticks), the last held
        pitch=480,240,96,0                     # a pitch envelope: 1/16 semitones a tick,
        pitch=0@0,576@180                      #   or breakpoints, offset@tick, lines between
        glide=3                                # portamento: ticks to slide from the last note
        pump=24,18,12,6,0                      # steps quieter, a tick from each beat
    inst hathit: wave=hatwave oneshot=0.025    # a drum drawn in its wave, played once (25 ms at c4)

The size printed is the score's notes, as Stratagem's encoder packs them,
and the instruments' extra tables.
"""

from __future__ import annotations

import argparse
import math
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import m5sketch  # noqa: E402
import m5x  # noqa: E402
from m5sketch import OUT_DIRPATH, SCORE_DIRPATH, ScoreError, music5000  # noqa: E402

ORCHESTRA_FILEPATH = SCORE_DIRPATH / "orchestra-flight.m5"
EXTENDED_KEYS = ("waves", "pitch", "glide", "pump", "oneshot")


def lowpass_wave(spec: str) -> bytes:
    s = m5sketch.parse_settings(spec)
    mix, cutoff = float(s.get("mix", 1)), float(s.get("cutoff", 99))
    resonance = float(s.get("resonance", 0))
    amps = {}
    for n in range(1, 41):
        a = mix / n + ((1 - mix) / n if n % 2 else 0)
        x = n / cutoff
        amps[n] = a / math.sqrt(1 + x ** 4) * (1 + resonance * math.exp(-((x - 1) ** 2) / 0.05))
    return music5000.harmonic_wave(amps)


def parse_pitch(text: str) -> list:
    terms = [t for t in text.split(",") if t]
    if any("@" in t for t in terms):
        return [(int(t.split("@")[1]), int(t.split("@")[0])) for t in terms]
    return [int(t) for t in terms]


def read_orchestra(filepath: Path) -> tuple[dict[str, bytes], dict[str, m5x.Patch], list[str]]:
    """The waves and the extended patches; and the file's lines with the
    extensions taken out, for m5sketch to read as it reads any orchestra."""
    waves, patches, plain = {}, {}, []
    for line in filepath.read_text().splitlines():
        text = line.split("#", 1)[0].strip()
        if text.startswith("wave ") and ":" in text:
            name, spec = text[5:].split(":", 1)
            name, spec = name.strip(), spec.strip()
            if spec.startswith("lowpass") or spec.startswith("bytes"):
                waves[name] = lowpass_wave(spec[7:]) if spec.startswith("lowpass") else bytes.fromhex(spec[5:].strip())
                plain.append(f"wave {name}: 1:1")       # (a stand-in: m5sketch is only counting)
                continue
            waves[name] = m5sketch.parse_wave(spec)
        elif text.startswith("inst ") and ":" in text:
            name, spec = text[5:].split(":", 1)
            s = m5sketch.parse_settings(spec)
            base = m5sketch.parse_instrument(" ".join(f"{k}={v}" for k, v in s.items() if k not in EXTENDED_KEYS))
            seq = []
            for term in filter(None, s.get("waves", "").split(",")):
                w, _, ticks = term.partition(":")
                seq.append((w, int(ticks or 1)))
            patches[name.strip()] = m5x.Patch(
                base.wave, attack=base.attack, decay=base.decay, sustain=base.sustain, release=base.release,
                pan=base.stereo, vibrato=base.vibrato, shift=base.shift, waves=seq,
                pitch=parse_pitch(s.get("pitch", "")),
                glide=int(s.get("glide", 0)),
                pump=[int(v) for v in filter(None, s.get("pump", "").split(","))],
                oneshot=float(s.get("oneshot", 0)))
            line = "inst " + name + ": " + " ".join(f"{k}={v}" for k, v in s.items() if k not in EXTENDED_KEYS)
        plain.append(line)
    return waves, patches, plain


def extra_bytes(patches: dict[str, m5x.Patch]) -> int:
    """The instruments' tables: a byte a wave-sequence stage (wave, ticks: a
    nibble each), a byte a pitch-envelope tick, a byte a pump tick, and a
    byte for glide; shared tables counted once."""
    seen = set()
    total = 0
    for p in patches.values():
        for table, width in ((tuple(p.waves), 1), (tuple(p.pitch), 2 if p.pitch and isinstance(p.pitch[0], tuple) else 1),
                             (tuple(p.pump), 1)):
            if table and table not in seen:
                seen.add(table)
                total += len(table) * width + 1
        total += 1 if p.glide else 0
        total += 1 if p.oneshot else 0
    return total


def render(name: str, loops: int = 2, bars: tuple[int, int] | None = None):
    piece_filepath = SCORE_DIRPATH / f"{name}.m5"
    waves, patches, plain = read_orchestra(ORCHESTRA_FILEPATH)
    if len(waves) > music5000.WAVE_COUNT:
        raise ScoreError(f"{len(waves)} waves, but the board holds {music5000.WAVE_COUNT}")
    plain_filepath = OUT_DIRPATH / ".orchestra-flight-plain.m5"
    plain_filepath.parent.mkdir(parents=True, exist_ok=True)
    plain_filepath.write_text("\n".join(plain) + "\n")
    stand_ins, instruments, piece = m5sketch.parse_files(plain_filepath, piece_filepath)
    if len(piece.voices) > music5000.CHANNELS:
        raise ScoreError(f"{len(piece.voices)} voices, but the board has {music5000.CHANNELS}")
    m5sketch.install(stand_ins, instruments)
    once_notes, once_steps = m5sketch.flatten(piece, instruments)
    heard = piece
    if piece.loop is not None and loops > 1:
        from dataclasses import replace
        heard = replace(piece, order=piece.order + piece.order[piece.loop:] * (loops - 1))
    notes, steps = m5sketch.flatten(heard, instruments)
    size = encoded_size(piece, once_notes, once_steps) + extra_bytes(patches)

    tps = piece.ticks_per_step
    first, last = 0, steps
    if bars:
        first, last = (bars[0] - 1) * piece.bar_steps, bars[1] * piece.bar_steps
    tick_of = lambda step: int(round((step - first) * tps))
    tracks = []
    for spec in piece.voices:
        out = []
        for n in notes[spec.name]:
            if n.end <= first or n.start >= last:
                continue
            patch = patches[n.instrument]
            start = max(0, tick_of(n.start))
            out.append(m5x.Note(start, max(1, tick_of(n.end) - start), n.pitch, quieter=n.quieter,
                                detune=n.detune, pan=n.pan, patch=patch))
        tracks.append((out[0].patch if out else m5x.Patch(next(iter(waves))), out))
    ticks = tick_of(last) + 125
    beat_ticks = 50 * 60 / piece.tempo
    audio = m5x.render(waves, tracks, ticks, beat_ticks=beat_ticks)
    level = 10 ** (piece.level_db / 20)
    return audio * level, size, ticks


def encoded_size(piece, notes, steps) -> int:
    from stratagem import sequencer
    voices = []
    for spec in piece.voices:
        v = sequencer.Voice()
        v.notes = [sequencer.Note(n.start, n.end, n.pitch, spec.name, n.instrument, n.quieter, n.pan, n.detune)
                   for n in notes[spec.name]]
        voices.append(sequencer.voice_events(v, steps))
    conductor = sequencer.conductor_events(m5sketch.conductor_points(piece, steps), steps)
    return sequencer.encode(voices, conductor, piece.ticks_per_step, ending=sequencer.END).size()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("pieces", nargs="+")
    parser.add_argument("--loops", type=int, default=1)
    parser.add_argument("--bars", help="only these bars, e.g. 17-32")
    parser.add_argument("--open", action="store_true")
    args = parser.parse_args()
    bars = tuple(int(b) for b in args.bars.split("-")) if args.bars else None
    for name in args.pieces:
        audio, size, ticks = render(name, args.loops, bars)
        tag = f"-bars{args.bars}" if args.bars else ""
        filepath = OUT_DIRPATH / f"{name}{tag}.wav"
        m5x.write_wav(audio, filepath)
        print(f"{filepath} ({ticks / 50:.1f}s; {size} bytes encoded)")
        if args.open:
            subprocess.run(["open", str(filepath)])


if __name__ == "__main__":
    main()
