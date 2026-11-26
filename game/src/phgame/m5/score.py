"""The score's compiler: the composer's notation (labs/score: orchestra.m5 and a .m5 a piece;
the notation in labs/score/m5sketch.py, the composer's sketch tool, whose parser this is,
lifted) to the player's pieces (phgame.m5.sequencer), for the music bank (phgame.m5.bank).

A piece with a loop point partway (`order: I A A,L | loop 2`) is two of the player's: its
intro, played once, then its body, looped (the bank starts the body as the intro ends); with
the loop at its start, one, looped; with none, one, played once.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field, replace
from fractions import Fraction
from pathlib import Path

from . import music5000
from . import sequencer

GAME_DIRPATH = Path(__file__).resolve().parents[3]
MAX_LAYERS = sequencer.MAX_LAYERS     # the player's (layer 0: always heard)
SCORE_DIRPATH = GAME_DIRPATH / "data" / "score"    # (the composer's labs/score, pinned: updated deliberately)

PANS = {"L": 8, "L1": 11, "L2": 12, "C": 13, "R2": 14, "R1": 15, "R": 0}
NOTE_OFFSETS = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}
TAIL_SECONDS = 2.5


class ScoreError(Exception):
    pass


# The orchestra

def parse_wave(spec: str) -> bytes:
    spec = spec.strip()
    if spec.startswith("bytes"):                       # the 128 bytes as the board holds them
        data = bytes.fromhex(spec[5:].strip())
        if len(data) != music5000.WAVE_BYTES:
            raise ScoreError(f"a wave is {music5000.WAVE_BYTES} bytes, not {len(data)}")
        return data
    if spec.startswith("lowpass"):
        return lowpass_wave(spec[7:])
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


def lowpass_wave(spec: str) -> bytes:
    """A saw (mix 1) to a square (0), its harmonics through a 2-pole low-pass at a harmonic
    (labs/score/m5flight.py's)."""
    s = parse_settings(spec)
    mix, cutoff, resonance = float(s.get("mix", 1)), float(s.get("cutoff", 99)), float(s.get("resonance", 0))
    amps = {}
    for n in range(1, 41):
        a = mix / n + ((1 - mix) / n if n % 2 else 0)
        x = n / cutoff
        amps[n] = a / math.sqrt(1 + x ** 4) * (1 + resonance * math.exp(-((x - 1) ** 2) / 0.05))
    return music5000.harmonic_wave(amps)


def parse_pitch(text: str) -> tuple[int, ...]:
    """A pitch envelope, in 1/16 semitones a tick: one a tick (the last held), or breakpoints
    (offset@tick), straight lines between, each tick's to the nearest."""
    terms = [t for t in text.split(",") if t]
    if not any("@" in t for t in terms):
        return tuple(int(t) for t in terms)
    points = [(int(t.split("@")[1]), int(t.split("@")[0])) for t in terms]
    values = []
    for age in range(points[-1][0] + 1):
        value = points[-1][1]
        for (t0, v0), (t1, v1) in zip(points, points[1:]):
            if age < t1:
                value = v0 + (v1 - v0) * max(0, age - t0) / (t1 - t0)
                break
        values.append(round(value))
    return tuple(values)


def db_steps(db: float) -> int:
    return round(-db / music5000.DB_PER_STEP)


def parse_settings(text: str) -> dict[str, str]:
    return dict(term.split("=", 1) for term in text.split())


def parse_instrument(text: str) -> music5000.Instrument:
    s = parse_settings(text)
    depth = int(s.get("depth", 7))
    if depth not in (7, 14):
        raise ScoreError(f"depth is 7 or 14 cents, not {depth}")
    waves = []
    for term in filter(None, s.get("waves", "").split(",")):
        wave, _, ticks = term.partition(":")
        waves.append((wave, int(ticks or 1)))
    return music5000.Instrument(
        wave=s["wave"],
        attack=int(s.get("attack", 128)),
        decay=int(s.get("decay", 0)),
        sustain=max(0, music5000.FULL - db_steps(float(s.get("sustain", 0)))),
        release=int(s.get("release", 8)),
        stereo=PANS[s.get("pan", "C")],
        shift=8 if depth == 14 else 9,
        vibrato=int(s.get("vibrato", 0)),
        waves=tuple(waves),
        pitch=parse_pitch(s.get("pitch", "")),
        glide=int(s.get("glide", 0)),
        pump=tuple(int(v) for v in filter(None, s.get("pump", "").split(","))),
        oneshot=music5000.oneshot_register(float(s["oneshot"])) if "oneshot" in s else 0,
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
            spec.quieter_db = float(option[1:])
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


@dataclass
class Compiled:
    """A piece as the player plays it: its parts (the intro, if any, then the looped body or
    the once-played whole), and whether the last loops; or, a piece of sections, its sections
    (each played once, the bank choosing the next: phgame.m5.bank)."""
    name: str
    parts: list[sequencer.Piece]
    loops: bool
    layers: list[str] = field(default_factory=list)     # the game's layers, numbered from 1
    voice_layers: list[int] = field(default_factory=list)   # each voice's (0: always heard)
    sections: list[str] = field(default_factory=list)   # its parts' names, if it is of sections
    voice_names: list[str] = field(default_factory=list)     # its voices', in channel order


def silence(name: str) -> Compiled:
    """A piece of no music: one voice resting, looped (so the bank ticks on, for the throb, and a
    stinger has a piece to give way to)."""
    steps = 96
    piece = sequencer.encode([[("rest", steps)]], sequencer.conductor_events([(0, 0)], steps), 1.25,
                             ending=sequencer.LOOP)
    return Compiled(name, [piece], True)


def orchestra(orchestra_filepath: Path | None = None, piece_filepath: Path | None = None):
    """The waves and instruments (orchestra.m5's), as parse_files reads them."""
    orchestra_filepath = orchestra_filepath or SCORE_DIRPATH / "orchestra.m5"
    piece_filepath = piece_filepath or SCORE_DIRPATH / "title.m5"
    waves, instruments, _ = parse_files(orchestra_filepath, piece_filepath)
    return waves, instruments


def encode_notes(piece: Piece, notes, steps: int, ending: int) -> sequencer.Piece:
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
    return sequencer.encode(voices, conductor, piece.ticks_per_step, ending=ending)


def compile_piece(name: str, orchestra_filepath: Path | None = None) -> Compiled:
    """labs/score/<name>.m5, compiled (the orchestra installed: sequencer.use_orchestra)."""
    orchestra_filepath = orchestra_filepath or SCORE_DIRPATH / "orchestra.m5"
    waves, instruments, piece = parse_files(orchestra_filepath, SCORE_DIRPATH / f"{name}.m5")
    sequencer.use_orchestra(waves, instruments)
    if len(piece.voices) > music5000.CHANNELS:
        raise ScoreError(f"{len(piece.voices)} voices, but the board has {music5000.CHANNELS}")
    if piece.ticks_per_step < 1:
        raise ScoreError(f"at {piece.tempo} bpm and {piece.steps} steps a quarter, a step is shorter than a tick")
    notes, _ = flatten(piece, instruments)             # (doubled voices take their sources' layers)
    check_extensions(piece, notes, instruments)
    layers = sorted({v.layer for v in piece.voices if v.layer})
    if len(layers) > MAX_LAYERS:
        raise ScoreError(f"{len(layers)} layers, but the player has {MAX_LAYERS}")
    voice_layers = [layers.index(v.layer) + 1 if v.layer else 0 for v in piece.voices]
    names = [v.name for v in piece.voices]
    if piece.sections:                                 # each section a part, played once, at the
        parts = []                                     # piece's level (its conductor the sketch's)
        for section in piece.sections:
            one = replace(piece, order=piece.sections[section], loop=None, conductor=[])
            notes, steps = flatten(one, instruments)
            parts.append(encode_notes(one, notes, steps, sequencer.END))
        return Compiled(name, parts, False, layers, voice_layers, list(piece.sections), names)
    if piece.loop is None:
        notes, steps = flatten(piece, instruments)
        return Compiled(name, [encode_notes(piece, notes, steps, sequencer.END)], False, layers, voice_layers,
                        voice_names=names)
    parts = []
    if piece.loop:
        intro = replace(piece, order=piece.order[:piece.loop])
        notes, steps = flatten(intro, instruments)
        parts.append(encode_notes(intro, notes, steps, sequencer.END))
    body = replace(piece, order=piece.order[piece.loop:], conductor=body_conductor(piece, instruments))
    notes, steps = flatten(body, instruments)
    parts.append(encode_notes(body, notes, steps, sequencer.LOOP))
    return Compiled(name, parts, True, layers, voice_layers, voice_names=names)


def check_extensions(piece: Piece, notes, instruments) -> None:
    """The extensions as the player can play them (labs/score/flight-player.md): one-shots at
    c4; pitch envelopes within the pitch table; a pump's beat the player's (BEAT_STEPS)."""
    for name, instrument in instruments.items():
        try:
            music5000.check_extensions(name, instrument)
        except AssertionError as e:
            raise ScoreError(f"instrument {name}: {e}") from None
    for voice, sounding in notes.items():
        for n in sounding:
            i = instruments[n.instrument]
            if i.oneshot and n.pitch != music5000.ONESHOT_NOTE:
                raise ScoreError(f"{voice}: the one-shot {n.instrument} at {n.pitch}, not c4")
            if i.pitch:
                index = (n.pitch - music5000.LOWEST_NOTE) * 16
                if index + min(i.pitch) < 0 or index + max(i.pitch) > (music5000.NOTES - 1) * 16:
                    raise ScoreError(f"{voice}: {n.instrument}'s pitch envelope leaves the pitch table")
            if i.pump and piece.steps != sequencer.BEAT_STEPS:
                raise ScoreError(f"a pump's beat is {sequencer.BEAT_STEPS} steps, not {piece.steps}")


def body_conductor(piece: Piece, instruments) -> list[tuple[str, float]]:
    """The conductor's points from the loop's entry on, as the body counts its bars (the level
    there first, as the whole piece's line has it)."""
    if not piece.conductor or not piece.loop:
        return piece.conductor
    start = entry_steps(piece, instruments)[piece.loop]
    bar = start // piece.bar_steps
    points = []
    whole = conductor_points(piece, 10 ** 9)
    base = db_steps(piece.level_db)
    level = whole[0][1]
    for step, value in whole:
        if step <= start:
            level = value
    points.append(("1.1", (level - base) * -sequencer.DB_PER_STEP))
    for at, db in piece.conductor:
        b, _, beat = at.partition(".")
        if int(b) - 1 >= bar and (int(b) - 1 > bar or (beat and Fraction(beat) > 1)):
            points.append((f"{int(b) - bar}.{beat or 1}", db))
    return points
