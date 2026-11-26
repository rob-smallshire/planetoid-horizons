"""Sketch renders of the Music 5000 score: the score's MML, parsed and played
through Stratagem's own model of the player and the board, to WAV, to
audition without the emulator.

    python3 labs/score/m5sketch.py title [battle ...] [--loops N] [--open]
    python3 labs/score/m5sketch.py ingame --layer attack=9-28 --tempo 2=9-28
    python3 labs/score/m5sketch.py ingame --random 8 --seed 3 --layer attack=17-32 --tempo 1.5=17-32

A voice with layer=NAME is heard only in the bars --layer gives it (the
game will switch layers on and off as it plays; the file is named for them).
--tempo multiplies the tempo in bars, as the game would on an attack.

reads labs/score/orchestra.m5 (the waves and instruments every piece shares)
and labs/score/<piece>.m5, and writes labs/out/score/<piece>.wav.

Stratagem's model (~/Code/stratagem, or $STRATAGEM_DIRPATH: tools/stratagem
sequencer.py, music5000.py, m5_synth.py; MIT, Copyright (c) 2026 Robert
Smallshire) is used as it is, with this score's waves and instruments put in
its tables. Not yet modelled, because its player doesn't have them: legato,
portamento, tempo changes and markers (parsed and ignored here, or refused).

The notation (docs/music-5000.md):

    wave saw: 1:1 2:.5 3:.333          # harmonic:amplitude (a sign flips its phase)
    wave hiss: noise seed=3            # 128 random samples
    inst lead: wave=saw attack=16 decay=2 sustain=-6 release=4 pan=C vibrato=12 depth=7
        # attack, decay, release: amplitude steps a tick (16 steps = 6dB, 128 = full);
        # sustain: dB below full; pan L L1 L2 C R2 R1 R; vibrato: ticks before it
        # starts (0 none); depth 7 or 14 cents (also the detune unit, 3.4 or 6.8 cents)

    piece title: tempo=100 steps=24 time=4/4 level=-2
    voices: lead bass bass2=bass(+12 v-6 k3 pR @other) echo=lead(>18 v-9) hat(fixed layer=attack)
    pattern A:
      lead: @lead o4 l8 q2 c e g >c< g e c4 r4 |
      bass+12: ...                     # a voice's line, transposed
    order: A A+5 B,L | loop 2          # B,L: played together; loop to the 2nd entry, or "| end"
    conductor: 1.1:-48 5.1:0           # bar.beat:dB, straight lines between
    section drift: P,X,D P,T,X,D       # a section the game may choose at run time;
    order: drift quiet | loop 1        #   order entries may name sections

A section starts every voice afresh (instrument, volume, pan, detune: set
them again), since the game may come to it from any other. --chain plays
sections in turn, --random as the game might choose them (never the same
twice running); the size printed is then of every section once.

MML: a-g with + or # (sharp) or - (flat), a length (1 2 4 8 16 32, 3 6 12 24
for triplets..., or %n for n steps) and dots; r rest; o octave; < > octave down, up; l default
length; [...]n repeated n times; q gate (steps cut from each note's end); v-n n dB quieter (v0
reset); p pan; k detune units (-8 to 7); @ instrument; & tie (at a line's end,
into the next pattern); {...}4 a tuplet, its notes sharing a quarter; | a bar
line, checked. Octave, length and gate start afresh on every line; the
instrument, volume, pan and detune carry on through the voice.
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import types
from dataclasses import dataclass, field, replace
from fractions import Fraction
from pathlib import Path

SCORE_DIRPATH = Path(__file__).resolve().parent
OUT_DIRPATH = SCORE_DIRPATH.parent / "out" / "score"
STRATAGEM_DIRPATH = Path(os.environ.get("STRATAGEM_DIRPATH", Path.home() / "Code" / "stratagem"))

sys.path.insert(0, str(STRATAGEM_DIRPATH / "tools"))
from stratagem import music5000, sequencer  # noqa: E402

PANS = {"L": 8, "L1": 11, "L2": 12, "C": 13, "R2": 14, "R1": 15, "R": 0}
NOTE_OFFSETS = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}
TAIL_SECONDS = 2.5


class ScoreError(Exception):
    pass


# The orchestra

def parse_wave(spec: str) -> bytes:
    spec = spec.strip()
    if spec.startswith("noise"):
        import random
        seed = int(re.search(r"seed=(\d+)", spec).group(1)) if "seed=" in spec else 1
        rng = random.Random(seed)
        values = [rng.uniform(-1, 1) for _ in range(music5000.WAVE_BYTES)]
        values[0] = 0.0
        peak = max(abs(v) for v in values)
        return bytes(music5000.encode_sample(v / peak) for v in values)
    harmonics = {}
    for term in spec.split():
        n, a = term.split(":")
        harmonics[int(n)] = float(a)
    return music5000.harmonic_wave(harmonics)


def db_steps(db: float) -> int:
    return round(-db / music5000.DB_PER_STEP)


def parse_settings(text: str) -> dict[str, str]:
    return dict(term.split("=", 1) for term in text.split())


def parse_instrument(text: str) -> music5000.Instrument:
    s = parse_settings(text)
    depth = int(s.get("depth", 7))
    if depth not in (7, 14):
        raise ScoreError(f"depth is 7 or 14 cents, not {depth}")
    return music5000.Instrument(
        wave=s["wave"],
        attack=int(s.get("attack", 128)),
        decay=int(s.get("decay", 0)),
        sustain=max(0, music5000.FULL - db_steps(float(s.get("sustain", 0)))),
        release=int(s.get("release", 8)),
        stereo=PANS[s.get("pan", "C")],
        shift=8 if depth == 14 else 9,
        vibrato=int(s.get("vibrato", 0)),
    )


# Pieces

@dataclass
class VoiceSpec:
    name: str
    fixed: bool = False
    source: str | None = None           # a doubled voice: another's notes
    transpose: int = 0
    quieter_db: float = 0.0
    detune: int = 0
    pan: str | None = None
    instrument: str | None = None
    delay: int = 0                      # steps later: an echo
    layer: str | None = None            # heard only while the game has this layer on


@dataclass
class Piece:
    name: str
    tempo: float = 100
    steps: int = 24                     # a quarter's
    time: tuple[int, int] = (4, 4)
    level_db: float = 0.0
    voices: list[VoiceSpec] = field(default_factory=list)
    patterns: dict[str, dict[str, list[str]]] = field(default_factory=dict)
    order: list[tuple[str, int, bool]] = field(default_factory=list)   # (patterns, transpose, a section starts)
    sections: dict[str, list[tuple[str, int, bool]]] = field(default_factory=dict)
    loop: int | None = None             # the entry looped to (0-based), None: played once
    conductor: list[tuple[str, float]] = field(default_factory=list)

    @property
    def bar_steps(self) -> int:
        n, d = self.time
        bar = Fraction(self.steps * 4 * n, d)
        if bar.denominator != 1:
            raise ScoreError("a bar isn't a whole number of steps")
        return int(bar)

    @property
    def ticks_per_step(self) -> float:
        return 3000 / (self.tempo * self.steps)


def read_lines(filepath: Path) -> list[tuple[int, str]]:
    out = []
    for number, line in enumerate(filepath.read_text().splitlines(), 1):
        line = line.split("#", 1)[0].rstrip()
        if line.strip():
            out.append((number, line))
    return out


def parse_voice_spec(term: str) -> VoiceSpec:
    m = re.fullmatch(r"(\w+)(?:=(\w+))?(?:\((.*)\))?", term)
    if not m:
        raise ScoreError(f"a voice: {term!r}")
    name, source, options = m.groups()
    spec = VoiceSpec(name, source=source)
    for option in (options or "").split():
        if option == "fixed":
            spec.fixed = True
        elif option[0] in "+-" and option[1:].isdigit():
            spec.transpose = int(option)
        elif option[0] == "v":
            spec.quieter_db = float(option[1:])        # v-10: 10 dB quieter
        elif option[0] == "k":
            spec.detune = int(option[1:])
        elif option[0] == "p":
            spec.pan = option[1:]
        elif option.startswith("layer="):
            spec.layer = option[6:]
        elif option[0] == ">":
            spec.delay = int(option[1:])
        elif option[0] == "@":
            spec.instrument = option[1:]
        else:
            raise ScoreError(f"a voice option: {option!r}")
    return spec


def split_voice_terms(text: str) -> list[str]:
    terms, depth, current = [], 0, ""
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch.isspace() and depth == 0:
            if current:
                terms.append(current)
            current = ""
        else:
            current += ch
    if current:
        terms.append(current)
    return terms


def order_entries(piece: Piece, text: str, section: bool = False) -> list[tuple[str, int, bool]]:
    """Order entries: patterns (A, A+5, A,B together) or, outside a section,
    whole sections, each starting its voices afresh."""
    out = []
    for entry in text.split():
        m = re.fullmatch(r"([\w,]+?)([+-]\d+)?", entry)
        name, transpose = m.group(1), int(m.group(2) or 0)
        if not section and name in piece.sections:
            out += [(n, t + transpose, i == 0) for i, (n, t, _) in enumerate(piece.sections[name])]
        else:
            out.append((name, transpose, section and not out))
    return out


def parse_files(orchestra_filepath: Path, piece_filepath: Path):
    waves: dict[str, bytes] = {}
    instruments: dict[str, music5000.Instrument] = {}
    piece: Piece | None = None
    pattern: dict[str, list[str]] | None = None
    for filepath in (orchestra_filepath, piece_filepath):
        for number, line in read_lines(filepath):
            where = f"{filepath.name}:{number}"
            try:
                indented = line[0].isspace()
                text = line.strip()
                if indented and pattern is not None:
                    voice, mml = text.split(":", 1)
                    pattern.setdefault(voice.strip(), []).append(mml)
                    continue
                pattern = None
                keyword, rest = text.split(None, 1) if " " in text else (text, "")
                if keyword == "wave":
                    name, spec = rest.split(":", 1)
                    waves[name.strip()] = parse_wave(spec)
                elif keyword == "inst":
                    name, spec = rest.split(":", 1)
                    instruments[name.strip()] = parse_instrument(spec)
                elif keyword == "piece":
                    name, spec = rest.split(":", 1)
                    s = parse_settings(spec)
                    piece = Piece(name.strip(), tempo=float(s.get("tempo", 100)), steps=int(s.get("steps", 24)),
                                  time=tuple(int(x) for x in s.get("time", "4/4").split("/")),
                                  level_db=float(s.get("level", 0)))
                elif keyword == "voices:":
                    piece.voices = [parse_voice_spec(t) for t in split_voice_terms(rest)]
                elif keyword == "pattern":
                    pattern = piece.patterns[rest.rstrip(":").strip()] = {}
                elif keyword == "section":
                    name, entries = rest.split(":", 1)
                    piece.sections[name.strip()] = order_entries(piece, entries, section=True)
                elif keyword == "order:":
                    entries, _, tail = rest.partition("|")
                    piece.order = order_entries(piece, entries)
                    tail = tail.split()
                    if tail and tail[0] == "loop":
                        piece.loop = int(tail[1]) - 1 if len(tail) > 1 else 0
                elif keyword == "conductor:":
                    for point in rest.split():
                        at, db = point.split(":")
                        piece.conductor.append((at, float(db)))
                else:
                    raise ScoreError(f"what is {keyword!r}?")
            except ScoreError as e:
                raise ScoreError(f"{where}: {e}") from None
            except (ValueError, KeyError, AttributeError) as e:
                raise ScoreError(f"{where}: can't read {line.strip()!r} ({e!r})") from None
    if piece is None:
        raise ScoreError(f"{piece_filepath.name} has no piece")
    return waves, instruments, piece


# MML

@dataclass
class Sounding:
    start: int                          # steps
    end: int
    pitch: int
    instrument: str
    quieter: int                        # amplitude steps
    pan: int
    detune: int


@dataclass
class VoiceState:
    instrument: str | None = None
    quieter: int = 0
    pan: int | None = None
    detune: int = 0
    tie_open: bool = False              # a tie at the last line's end


TOKEN = re.compile(r"""
    (?P<note>[a-g])(?P<acc>[+#-]*)(?P<len>%\d+|\d*)(?P<dots>\.*)
  | (?P<rest>r)(?P<rlen>%\d+|\d*)(?P<rdots>\.*)
  | o(?P<octave>\d)
  | (?P<shift>[<>])
  | l(?P<deflen>%\d+|\d+)(?P<defdots>\.*)
  | q(?P<gate>\d+)
  | v(?P<volume>-?\d+(?:\.\d+)?)
  | p(?P<pan>L1|L2|R1|R2|L|R|C)
  | k(?P<detune>-?\d+)
  | @(?P<inst>\w+)
  | (?P<tie>&)(?P<tlen>%\d+|\d*)(?P<tdots>\.*)
  | (?P<open>\{)
  | \}(?P<tuplet>%\d+|\d+)(?P<tupdots>\.*)
  | (?P<bar>\|)
  | (?P<space>\s+)
""", re.VERBOSE)


def length_steps(piece: Piece, length: str, dots: str, default: Fraction) -> Fraction:
    if length.startswith("%"):
        base = Fraction(int(length[1:]))
    else:
        base = Fraction(piece.steps * 4, int(length)) if length else default
    total, part = base, base
    for _ in dots:
        part /= 2
        total += part
    return total


REPEAT = re.compile(r"\[([^\[\]]*)\](\d*)")


def expand_repeats(mml: str) -> str:
    """[...]n: the bracketed n times (nesting; no n: once, a group)."""
    while (m := REPEAT.search(mml)):
        mml = mml[:m.start()] + " ".join([m.group(1)] * int(m.group(2) or 1)) + mml[m.end():]
    if "[" in mml or "]" in mml:
        raise ScoreError("an unmatched [ or ]")
    return mml


def parse_line(piece: Piece, mml: str, state: VoiceState, instruments, transpose: int, where: str):
    """A line's notes, as (start, length, pitch, instrument, quieter, pan,
    detune, tied-from-before) with times in steps from the line's start; its
    length; and whether it ends in a tie."""
    events = []                         # [start, length, pitch|None, settings, tied]
    time = Fraction(0)
    octave, default, gate = 4, Fraction(piece.steps), 0
    tuplet_stack: list[tuple[int, Fraction]] = []   # (events index, time at open)
    position, tie_next = 0, False
    first_note = True
    mml = expand_repeats(mml)

    def settings():
        if state.instrument is None:
            raise ScoreError(f"{where}: a note before an instrument")
        pan = state.pan if state.pan is not None else instruments[state.instrument].stereo
        return state.instrument, state.quieter, pan, state.detune, gate

    while position < len(mml):
        m = TOKEN.match(mml, position)
        if not m:
            raise ScoreError(f"{where}: can't read {mml[position:position + 12]!r}")
        position = m.end()
        g = m.groupdict()
        if g["note"]:
            pitch = 12 * (octave + 1) + NOTE_OFFSETS[g["note"]] + transpose
            for a in g["acc"]:
                pitch += -1 if a == "-" else 1
            steps = length_steps(piece, g["len"], g["dots"], default)
            if tie_next and events and events[-1][2] == pitch:
                events[-1][1] += steps
            elif tie_next and not events and first_note and state.tie_open:
                events.append([time, steps, pitch, settings(), True])
            else:
                if tie_next:
                    raise ScoreError(f"{where}: a tie between different pitches")
                events.append([time, steps, pitch, settings(), first_note and state.tie_open])
            first_note, tie_next = False, False
            time += steps
        elif g["rest"]:
            steps = length_steps(piece, g["rlen"], g["rdots"], default)
            events.append([time, steps, None, None, False])
            first_note, tie_next = False, False
            time += steps
        elif g["octave"]:
            octave = int(g["octave"])
        elif g["shift"]:
            octave += 1 if g["shift"] == ">" else -1
        elif g["deflen"]:
            default = length_steps(piece, g["deflen"], g["defdots"], default)
        elif g["gate"]:
            gate = int(g["gate"])
        elif g["volume"]:
            state.quieter = db_steps(float(g["volume"]))
        elif g["pan"]:
            state.pan = PANS[g["pan"]]
        elif g["detune"]:
            state.detune = int(g["detune"])
        elif g["inst"]:
            if g["inst"] not in instruments:
                raise ScoreError(f"{where}: no instrument {g['inst']!r}")
            state.instrument = g["inst"]
            state.pan = None
        elif g["tie"]:
            if g["tlen"] or g["tdots"]:
                steps = length_steps(piece, g["tlen"], g["tdots"], default)
                events[-1][1] += steps
                time += steps
            else:
                tie_next = True
        elif g["open"]:
            tuplet_stack.append((len(events), time))
        elif g["tuplet"]:
            index, began = tuplet_stack.pop()
            target = length_steps(piece, g["tuplet"], g["tupdots"], default)
            inner = time - began
            scale = target / inner
            t = began
            for event in events[index:]:
                event[0] = t
                event[1] *= scale
                t += event[1]
            time = began + target
        elif g["bar"]:
            if time % piece.bar_steps:
                raise ScoreError(f"{where}: a bar line {float(time % piece.bar_steps)} steps into a bar")
    for event in events:
        for value in event[:2]:
            if value.denominator != 1:
                raise ScoreError(f"{where}: a length of {float(value)} steps, not whole")
    state.tie_open = tie_next
    return events, time


def entry_lines(piece: Piece, entry: str):
    """An order entry's patterns (A,B: played together), line by line."""
    for pattern_name in entry.split(","):
        if pattern_name not in piece.patterns:
            raise ScoreError(f"order: no pattern {pattern_name!r}")
        for key, lines in piece.patterns[pattern_name].items():
            yield pattern_name, key, lines


def flatten(piece: Piece, instruments) -> tuple[dict[str, list[Sounding]], int]:
    """Every voice's notes through the order list, played through once from
    the start then the loop's entries again (the sketch's repeats)."""
    states = {v.name: VoiceState() for v in piece.voices if v.source is None}
    notes: dict[str, list[Sounding]] = {name: [] for name in states}
    time = 0
    for entry_index, (pattern_name, entry_transpose, starts_section) in enumerate(piece.order):
        if starts_section:
            # The game may jump here from any section: nothing carries over.
            states = {name: VoiceState() for name in states}
        lengths = {}
        for pattern_name, key, lines in entry_lines(piece, pattern_name):
            m = re.fullmatch(r"(\w+?)([+-]\d+)?", key.strip())
            name, line_transpose = m.group(1), int(m.group(2) or 0)
            if name not in states:
                raise ScoreError(f"pattern {pattern_name}: no voice {name!r}")
            spec = next(v for v in piece.voices if v.name == name)
            transpose = line_transpose + (0 if spec.fixed else entry_transpose)
            where = f"pattern {pattern_name}, {name}"
            events, length = parse_line(piece, " ".join(lines), states[name], instruments, transpose, where)
            lengths[name] = length
            for start, steps, pitch, s, tied in events:
                if pitch is None:
                    continue
                instrument, quieter, pan, detune, gate = s
                begin = time + int(start)
                if tied and notes[name] and notes[name][-1].end == begin and notes[name][-1].pitch == pitch:
                    notes[name][-1].end = begin + int(steps) - gate
                    continue
                sounding = int(steps) - gate if int(steps) > gate else int(steps)
                notes[name].append(Sounding(begin, begin + sounding, pitch, instrument, quieter, pan, detune))
        if len(set(lengths.values())) > 1:
            raise ScoreError(f"entry {entry_index + 1}: its voices' lengths differ: "
                             + ", ".join(f"{k} {float(v)}" for k, v in lengths.items()))
        length = int(next(iter(lengths.values())))
        if length % piece.bar_steps:
            raise ScoreError(f"entry {entry_index + 1} isn't whole bars")
        time += length
    for spec in piece.voices:
        if spec.source is not None and spec.layer is None:
            spec.layer = next(v for v in piece.voices if v.name == spec.source).layer
        if spec.source is not None:
            notes[spec.name] = [replace(n, start=n.start + spec.delay, end=min(time, n.end + spec.delay),
                                        pitch=n.pitch + spec.transpose,
                                        quieter=n.quieter + db_steps(spec.quieter_db),
                                        detune=spec.detune or n.detune,
                                        pan=PANS[spec.pan] if spec.pan else n.pan,
                                        instrument=spec.instrument or n.instrument)
                                for n in notes[spec.source] if n.start + spec.delay < time]
    return notes, time


def entry_steps(piece: Piece, instruments) -> list[int]:
    """Each order entry's start, in steps."""
    starts = []
    for i in range(len(piece.order)):
        sub = replace(piece, order=piece.order[:i])
        starts.append(flatten(sub, instruments)[1] if i else 0)
    return starts


def conductor_points(piece: Piece, total: int) -> list[tuple[int, float]]:
    base = db_steps(piece.level_db)
    if not piece.conductor:
        return [(0, base)]
    beat_steps = Fraction(piece.steps * 4, piece.time[1])
    points = []
    for at, db in piece.conductor:
        bar, _, beat = at.partition(".")
        step = (int(bar) - 1) * piece.bar_steps + (Fraction(beat) - 1 if beat else 0) * beat_steps
        points.append((int(step), base + db_steps(db)))
    return points


# Rendering

EXTRA_WAVES: dict[str, bytes] = {}     # the bench's, beyond the board's 14 (see mothership_bench.py)


def install(waves: dict[str, bytes], instruments: dict[str, music5000.Instrument]) -> None:
    """The score's orchestra in place of Stratagem's, before the synth is
    imported (it builds its wave tables then)."""
    if len(waves) > music5000.WAVE_COUNT:
        raise ScoreError(f"{len(waves)} waves, but the board has {music5000.WAVE_COUNT}")
    if len(instruments) > music5000.MAX_INSTRUMENTS:
        raise ScoreError(f"{len(instruments)} instruments, but the player has {music5000.MAX_INSTRUMENTS}")
    for name, inst in instruments.items():
        if inst.wave not in waves:
            raise ScoreError(f"instrument {name}: no wave {inst.wave!r}")
    music5000.WAVES.clear()
    music5000.WAVES.update(waves)
    music5000.WAVES.update(EXTRA_WAVES)
    music5000.WAVE_NUMBERS.clear()
    music5000.WAVE_NUMBERS.update({name: n for n, name in enumerate(waves)})
    music5000.INSTRUMENTS.clear()
    music5000.INSTRUMENTS.update(instruments)
    sequencer.INSTRUMENT_NUMBERS.clear()
    sequencer.INSTRUMENT_NUMBERS.update({name: n for n, name in enumerate(instruments)})
    sequencer.INSTRUMENT_NAMES[:] = list(instruments)
    sys.modules.setdefault("stratagem.build", types.SimpleNamespace(PROJECT_DIRPATH=OUT_DIRPATH))


def apply_layers(piece: Piece, notes: dict[str, list[Sounding]], layers: dict[str, list[tuple[int, int]]]):
    """Each layer's voices kept only in its bars (first to last, inclusive):
    as the game would switch them, at bar lines here."""
    for spec in piece.voices:
        if spec.layer is None:
            continue
        spans = [((a - 1) * piece.bar_steps, b * piece.bar_steps) for a, b in layers.get(spec.layer, [])]
        kept = []
        for n in notes[spec.name]:
            for start, end in spans:
                if start <= n.start < end:
                    kept.append(replace(n, end=min(n.end, end)))
                    break
        notes[spec.name] = kept


def render(piece: Piece, played, total_steps: int, tempo_spans: list[tuple[float, int, int]]):
    """The player model's ticks as audio (m5_synth.render's loop), its tempo
    multiplied as the game would, in the bars of tempo_spans (factor, first,
    last)."""
    from scipy import signal
    from stratagem import m5_synth
    player = sequencer.SequencePlayer(played)
    board = m5_synth.Board()
    base = played.steps_per_tick
    blocks, owed, elapsed, ticks = [], 0, 0, 0
    while elapsed >> 16 < total_steps:
        bar = (elapsed >> 16) // piece.bar_steps + 1
        factor = next((f for f, a, b in tempo_spans if a <= bar <= b), 1)
        object.__setattr__(played, "steps_per_tick", round(base * factor))     # (a frozen dataclass)
        if played.steps_per_tick >= 65536:
            raise ScoreError(f"at {factor} times the tempo, a step is shorter than a tick")
        for register, value in player.tick():
            board.write(register, value)
        elapsed += played.steps_per_tick
        ticks += 1
        owed += music5000.SAMPLE_RATE
        samples, owed = owed // m5_synth.TICKS_PER_SECOND, owed % m5_synth.TICKS_PER_SECOND
        blocks.append(board.render(samples))
    return signal.sosfilt(m5_synth.OUTPUT_FILTER, __import__("numpy").concatenate(blocks), axis=0), ticks


def chain_sections(piece: Piece, chain: list[str]) -> Piece:
    """The piece as the game would play these sections, one after another."""
    order = []
    for name in chain:
        if name not in piece.sections:
            raise ScoreError(f"no section {name!r} (there are {', '.join(piece.sections)})")
        order += piece.sections[name]
    return replace(piece, order=order, loop=None)


def random_chain(piece: Piece, count: int, seed: int) -> list[str]:
    """As the game might choose: the first section, then any but the last."""
    import random
    rng = random.Random(seed)
    names = list(piece.sections)
    chain = [names[0]]
    while len(chain) < count:
        chain.append(rng.choice([n for n in names if n != chain[-1]]))
    return chain


def render_audio(name: str, loops: int = 2, layers: dict[str, list[tuple[int, int]]] | None = None,
                 tempo_spans: list[tuple[float, int, int]] = (), chain: list[str] | None = None):
    """The piece as heard (unnormalised, at the board's rate, filtered), its
    size encoded, and its length in ticks."""
    layers = layers or {}
    waves, instruments, piece = parse_files(SCORE_DIRPATH / "orchestra.m5", SCORE_DIRPATH / f"{name}.m5")
    if chain:
        everything = [n for names in piece.sections.values() for n in names]
        piece = replace(piece, order=everything)        # (encoded: every section once)
    install(waves, instruments)
    if len(piece.voices) > music5000.CHANNELS:
        raise ScoreError(f"{len(piece.voices)} voices, but the board has {music5000.CHANNELS}")
    # The piece as encoded (for its size), and as heard: through, then the loop again.
    once_notes, once_steps = flatten(piece, instruments)
    heard = piece
    if chain:
        heard = chain_sections(piece, chain)
        print("  " + " ".join(chain))
    elif piece.loop is not None and loops > 1:
        heard = replace(piece, order=piece.order + piece.order[piece.loop:] * (loops - 1))
    notes, steps = flatten(heard, instruments)
    apply_layers(piece, notes, layers)
    ticks_per_step = piece.ticks_per_step
    if ticks_per_step < 1:
        raise ScoreError(f"at {piece.tempo} bpm and {piece.steps} steps a quarter, a step is shorter than a tick")
    tail = int(TAIL_SECONDS * 50 / ticks_per_step)

    def encoded(notes, steps):
        voices = []
        for spec in piece.voices:
            v = sequencer.Voice()
            v.notes = [sequencer.Note(n.start, n.end, n.pitch, spec.name, n.instrument, n.quieter, n.pan, n.detune)
                       for n in notes[spec.name]]
            for n in v.notes:
                if not 0 <= n.pitch - music5000.LOWEST_NOTE < music5000.NOTES:
                    raise ScoreError(f"{spec.name}: pitch {n.pitch} is outside the board's 96")
            voices.append(sequencer.voice_events(v, steps))
        conductor = sequencer.conductor_events(conductor_points(piece, steps), steps)
        return sequencer.encode(voices, conductor, ticks_per_step, ending=sequencer.END)

    size = encoded(once_notes, once_steps).size()
    played = encoded(notes, steps + tail)
    audio, ticks = render(piece, played, steps + tail, list(tempo_spans))
    return audio, size, ticks


def render_piece(name: str, loops: int, layers: dict[str, list[tuple[int, int]]],
                 tempo_spans: list[tuple[float, int, int]] = (), chain: list[str] | None = None,
                 tag: str = "") -> tuple[Path, int, float]:
    audio, size, ticks = render_audio(name, loops, layers, tempo_spans, chain)
    from stratagem import m5_synth     # (after install: it builds its wave tables on import)
    factors = sorted({f"x{f:g}" for f, _, _ in tempo_spans})
    filepath = OUT_DIRPATH / ("-".join([name, *([tag] if tag else []), *sorted(layers), *factors]) + ".wav")
    m5_synth.write_wav(audio, filepath)
    return filepath, size, ticks / 50


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("pieces", nargs="+")
    parser.add_argument("--loops", type=int, default=2, help="times round the loop (default 2)")
    parser.add_argument("--layer", action="append", default=[], metavar="NAME=BARS",
                        help="a layer on in these bars as heard, e.g. attack=9-24,33-40 or attack=all")
    parser.add_argument("--tempo", action="append", default=[], metavar="FACTOR=BARS",
                        help="the tempo multiplied in these bars as heard, e.g. 2=9-28")
    parser.add_argument("--chain", help="sections to play in turn, e.g. \"drift tune quiet\"")
    parser.add_argument("--random", type=int, metavar="N", help="N sections, chosen as the game might")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--open", action="store_true", help="open the WAVs")
    args = parser.parse_args()
    tempo_spans = []
    for term in args.tempo:
        factor, _, bars = term.partition("=")
        for span in bars.split(","):
            a, _, b = span.partition("-")
            tempo_spans.append((float(factor), int(a), int(b or a)))
    layers = {}
    for term in args.layer:
        layer, _, bars = term.partition("=")
        spans = []
        for span in bars.split(","):
            if span == "all":
                spans.append((1, 10 ** 6))
            else:
                a, _, b = span.partition("-")
                spans.append((int(a), int(b or a)))
        layers[layer] = spans
    for name in args.pieces:
        try:
            chain, tag = None, ""
            if args.chain:
                chain, tag = args.chain.split(), "chain"
            elif args.random:
                _, _, piece = parse_files(SCORE_DIRPATH / "orchestra.m5", SCORE_DIRPATH / f"{name}.m5")
                chain, tag = random_chain(piece, args.random, args.seed), f"random{args.seed}"
            filepath, size, seconds = render_piece(name, args.loops, layers, tempo_spans, chain, tag)
        except ScoreError as e:
            sys.exit(f"{name}: {e}")
        print(f"{filepath} ({seconds:.1f}s; {size} bytes encoded)")
        if args.open:
            subprocess.run(["open", str(filepath)])


if __name__ == "__main__":
    main()
