"""The music bank: the Music 5000 player (host/music5000.asm), its tables and the pieces,
assembled for sideways RAM bank MUSIC_BANK at &8000 (docs/music-5000.md); and BankModel, the
same in Python, the tests' reference for it.

Its entry points are a jump table at the bank's start, so the vsync event's handler in main
RAM (host/music.asm) needs nothing else of it:

    &8000  m5_start   X = a piece's number: clear the board, write the waves, start it
    &8003  m5_tick    A = the layers on (bit k-1: layer k), Y = fast (1: x1.5): a tick (the
                      vsync event's, 50 a second); a part over, its following one started
    &8006  m5_silence every channel to amplitude 0
    &8009  m5_play    X = a piece's number: start it (the board as it is)
    &800C  "M5PH"     its mark, which host/music.asm checks before using the bank
    &8010  m5_sting   X = a stinger's number: the music cut (CUT_TICKS: fading out, then it)
    &8013  m5_whine   3 bytes: the nearest carrier's closeness, height and side (host/music.asm
                      sets them before each tick), for the whine
    &8016  m5_host    3 bytes: the loader's (host/loader.asm): 1 once it started the title, and
                      EVNTV as it was, so HFRAME's music_install takes the ticks over
    &8019  m5_fade    the music faded out: FADE_STEP steps quieter a tick, more and more, until a
                      piece is started (issue #2: the title's, as a game starts)

A piece is parts (score.Compiled): an intro and a looped body, or one part; or sections, each
played once and followed by another of them at random (never the same twice running). A part
over, its following one: the next of its piece, or a random section of its group, or (a
stinger's) a random section of the piece it cut (the resumed piece's), or none. A stinger plays
at its own tempo (not x1.5); the rest x1.5 while the game has it fast.

The player's zero page is M5_ZP (four bytes: zp_ptr, zp_score), borrowed (host/music.asm saves
and restores it); its variables are in the bank, so the tick sees them whatever shadow RAM is
selected.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from pathlib import Path

from .. import hostbuild
from . import sequencer as S

GAME_DIRPATH = Path(__file__).resolve().parents[3]
PLAYER_FILEPATH = GAME_DIRPATH / "host" / "music5000.asm"
MUSIC_BANK = 6
M5_ZP = 0x50
ENTRIES = {"m5_start": 0x8000, "m5_tick": 0x8003, "m5_silence": 0x8006, "m5_play": 0x8009,
           "m5_sting": 0x8010, "m5_fade": 0x8019}
WHINE_AT = 0x8013                   # the whine's carrier: closeness, height, side (the host's, each tick)
HOST_AT = 0x8016                    # the loader's: playing, and EVNTV as it was (host/loader.asm, music.asm)
MARK = "M5PH"                       # at &800C: the bank is the music's (host/music.asm)
NEXT_END, NEXT_RANDOM, NEXT_RESUME = 0xFF, 0xFE, 0xFD     # a part's following one, but an index
CUT_TICKS = 4                       # a stinger's cut: 3 ticks fading out, then it
CUT_STEP = 43                       # steps quieter each (after 3 of them: 129, silent)
FADE_STEP = 3                       # a fade's steps quieter, more each tick (after 43: 129, silent)


@dataclass(frozen=True)
class Throb:
    """The motherships' throb (the composer's throb3, labs/score/mothership_bench.py): channel
    `channel` driven each tick from the nearest mothership's closeness k (0-63, game_ref.near_of);
    near, two more (sharp: +4 cents, pan 11; low: an octave down, pan 15). Dedicated, those are
    its own (silent but near); else borrowed from the music, which is ducked meanwhile."""
    channel: int
    sharp: int
    low: int
    wave: int                       # its wave's number (the orchestra's moan)
    dedicated: bool = False         # its three channels its own: no borrowing, no duck


def smoothstep(x: float) -> float:
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)


def throb_tables(dedicated: bool = False) -> dict[str, list[int]]:
    """By closeness k (c = k / 63): the frequencies (A1 rising a fifth: 55 2^(7c/12) Hz; +4 cents;
    an octave down), the level (0 at c 0.01 or less, else 84 to 128), the tremolo's phase step
    (1 to 6 Hz, 65536ths of a cycle a tick), the borrowed channels' drop below it (255: none
    borrowed; from c 0.6, 40 (1 - smoothstep) steps), the music's duck (64 c^2 steps: 24 c^2 dB);
    and by the tremolo's phase (its top six bits) its dip (0 to 22 steps)."""
    from .music5000 import frequency_register
    t = {"f": [], "fs": [], "fl": [], "level": [], "rate": [], "drop": [], "duck": []}
    for k in range(64):
        c = k / 63
        hz = 55 * 2 ** (7 * c / 12)
        t["f"].append(frequency_register(hz))
        t["fs"].append(frequency_register(hz * 2 ** (4 / 1200)))
        t["fl"].append(frequency_register(hz / 2))
        t["level"].append(0 if c <= 0.01 else round(84 + 44 * c))
        t["rate"].append(round(65536 * (1 + 5 * c) / 50))
        extra = smoothstep((c - 0.6) / 0.4)
        t["drop"].append(255 if extra <= 0 else round(40 * (1 - extra)))
        t["duck"].append(0 if dedicated else round(64 * c * c))
    t["dip"] = [round(22 * (0.5 - 0.5 * math.cos(2 * math.pi * i / 64))) for i in range(64)]
    return t


def throb_source(throb: Throb | None) -> list[str]:
    """The throb's code (BankModel.throb_tick, in 6502) and tables; without one, none."""
    if throb is None:
        return [".m5_throb", "    RTS", ".throb_duck", "    EQUB " + ", ".join(["0"] * 64)]
    t = throb_tables(throb.dedicated)

    def table(label, values):
        return [f".{label}"] + ["    EQUB " + ", ".join(str(v) for v in values[i:i + 16]) for i in range(0, len(values), 16)]
    T, S_, L = throb.channel, throb.sharp, throb.low
    lines = [
        ".m5_throb                       \\ the throb (m5_near: the closeness), after the tick",
        "    LDY m5_near : BNE m5_th_run",
        "    LDA m5_throb_on : BNE m5_th_run   \\ (off: once more at 0, then nothing)",
        "    RTS",
        ".m5_th_run",
        "    CLC : LDA m5_phase : ADC throb_rate_low,Y : STA m5_phase",
        "    LDA m5_phase + 1 : ADC throb_rate_high,Y : STA m5_phase + 1",
        "    LDA throb_level,Y : BEQ m5_th_amp",
        "    STA m5_amp",
        "    LDA m5_phase + 1 : LSR A : LSR A : TAX",
        "    LDA m5_amp : SEC : SBC throb_dip,X : BCS m5_th_amp",
        "    LDA #0",
        ".m5_th_amp",
        "    STA m5_amp",
        f"    LDA throb_f_low,Y : STA FREQ_LOW + {T}",
        f"    LDA throb_f_middle,Y : STA FREQ_MIDDLE + {T}",
        f"    LDA throb_f_high,Y : STA FREQ_HIGH + {T}",
        f"    LDA m5_amp : STA AMPLITUDE + {T}",
        f"    LDA #{throb.wave << 4} : STA WAVE_SELECT + {T}",
        f"    LDA #13 : STA CONTROL + {T}",
        "    LDA throb_drop,Y : CMP #255 : BEQ m5_th_unborrow",
        "    STA m5_t",
        "    LDA m5_amp : SEC : SBC m5_t : BCS m5_th_b",
        "    LDA #0",
        ".m5_th_b",
        "    STA m5_amp",
        *([] if throb.dedicated else [f"    LDA #{S_ | 0x80} : STA voice_port + {S_}",
                                      f"    LDA #{L | 0x80} : STA voice_port + {L}"]),
        ".m5_th_extra",
        f"    LDA throb_fs_low,Y : STA FREQ_LOW + {S_}",
        f"    LDA throb_fs_middle,Y : STA FREQ_MIDDLE + {S_}",
        f"    LDA throb_fs_high,Y : STA FREQ_HIGH + {S_}",
        f"    LDA m5_amp : STA AMPLITUDE + {S_}",
        f"    LDA #{throb.wave << 4} : STA WAVE_SELECT + {S_}",
        f"    LDA #11 : STA CONTROL + {S_}",
        f"    LDA throb_fl_low,Y : STA FREQ_LOW + {L}",
        f"    LDA throb_fl_middle,Y : STA FREQ_MIDDLE + {L}",
        f"    LDA throb_fl_high,Y : STA FREQ_HIGH + {L}",
        f"    LDA m5_amp : STA AMPLITUDE + {L}",
        f"    LDA #{throb.wave << 4} : STA WAVE_SELECT + {L}",
        f"    LDA #15 : STA CONTROL + {L}",
        "    LDA #1 : STA m5_borrowed",
        "    JMP m5_th_end",
        ".m5_th_unborrow",
        *(["    LDA #0 : STA m5_amp           \\ (dedicated: the two silent, but near)",
           "    JMP m5_th_extra"] if throb.dedicated else
          ["    LDA m5_borrowed : BEQ m5_th_end",
           "    LDA #0 : STA m5_borrowed",
           f"    LDX #{S_} : JSR m5_give_back",
           f"    LDX #{L} : JSR m5_give_back"]),
        ".m5_th_end",
        "    LDA m5_near : BEQ m5_th_off",
        "    LDA #1",
        ".m5_th_off",
        "    STA m5_throb_on",
        "    RTS",
        ".m5_give_back                   \\ X = a borrowed channel: its own again, its voice's wave,",
        "    TXA : STA voice_port,X      \\ control and frequency written back",
        "    LDA voice_wave,X : STA WAVE_SELECT,X",
        "    LDA voice_control,X : STA CONTROL,X",
        "    JMP write_frequency",
        ".m5_throb_on EQUB 0",
        ".m5_borrowed EQUB 0",
        ".m5_phase EQUW 0",
        ".m5_t EQUB 0",
    ]
    for name in ("f", "fs", "fl"):
        for part, shift in (("low", 0), ("middle", 8), ("high", 16)):
            lines += table(f"throb_{name}_{part}", [v >> shift & 0xFF for v in t[name]])
    lines += table("throb_level", t["level"])
    lines += table("throb_rate_low", [v & 0xFF for v in t["rate"]])
    lines += table("throb_rate_high", [v >> 8 for v in t["rate"]])
    lines += table("throb_drop", t["drop"])
    lines += table("throb_duck", t["duck"])
    lines += table("throb_dip", t["dip"])
    return lines


@dataclass
class Part:
    label: str
    piece: S.Piece
    layers: list[int]
    following: int                  # a part's index, or NEXT_*
    group_first: int                # its group (a piece of sections' sections; else itself)
    group_count: int
    fastable: int                   # 1: x1.5 while the game has it fast (0: a stinger, or a step
                                    # x1.5 shorter than a tick)


def parts_of(pieces, stingers=(), resume: str | None = None) -> tuple[list[Part], list[int], int]:
    """The bank's parts, each piece's first, and the resumed piece's number (0 if none)."""
    items = list(pieces.items()) if isinstance(pieces, dict) else [(c.name, c) for c in pieces]
    names = [name for name, _ in items]
    parts, first = [], []
    for name, piece in items:
        chain = getattr(piece, "parts", [piece])
        layers = getattr(piece, "voice_layers", None) or []
        sections = bool(getattr(piece, "sections", None))
        start = len(parts)
        first.append(start)
        for k, part in enumerate(chain):
            label = name if len(chain) == 1 else f"{name}_{k}"
            if sections:
                following, group = NEXT_RANDOM, (start, len(chain))
            else:
                last = k + 1 == len(chain)
                following = (NEXT_RESUME if name in stingers else NEXT_END) if last else len(parts) + 1
                group = (len(parts), 1)
            tempo = part.steps_per_tick
            fastable = 0 if name in stingers or tempo + (tempo >> 1) >= 65536 else 1   # (x1.5 in 16 bits)
            parts.append(Part(label, part, layers, following, *group, fastable))
    assert len(parts) < NEXT_RESUME
    return parts, first, names.index(resume) if resume else 0


def bank_source(parts: list[Part], first: list[int], resume: int, throb: Throb | None = None,
                whine: "Whine | None" = None) -> str:
    """The bank's top-level source: the jump table, the bank's own code (BankModel's, in 6502),
    the player, the parts' tables."""
    def table(label, values):
        return [f".{label}", "    EQUB " + ", ".join(str(v) for v in values)]
    return "\n".join([
        "\\ Generated by phgame.m5.bank: do not edit.",
        "JIM_PAGE = &FCFF",
        "JIM_COPY = &EE",
        f"zp_ptr = &{M5_ZP:02X}",
        f"zp_score = &{M5_ZP + 2:02X}",
        f"NEXT_RANDOM = &{NEXT_RANDOM:02X}",
        f"NEXT_RESUME = &{NEXT_RESUME:02X}",
        f"CUT_TICKS = {CUT_TICKS}",
        f"CUT_STEP = {CUT_STEP}",
        f"FADE_STEP = {FADE_STEP}",
        f"RESUME = {resume}",
        "ORG &8000",
        "GUARD &C000",
        ".bank_start",
        "    JMP m5_start",
        "    JMP m5_tick",
        "    JMP music_silence",
        "    JMP m5_play",
        f'    EQUS "{MARK}"                \\ the mark (&800C: host/music.asm checks it)',
        "    JMP m5_sting                \\ (&8010)",
        ".m5_whine EQUB 0, 0, 0          \\ (&8013) the whine's carrier: closeness, height, side",
        ".m5_host EQUB 0, 0, 0           \\ (&8016) the loader's: playing, EVNTV as it was",
        "    JMP m5_fade                 \\ (&8019)",
        ".m5_start                       \\ X = a piece: the board cleared, its waves, the piece",
        "    LDA #0 : STA m5_cut : STA m5_fading",
        "    LDA m5_first,X : TAX",
        "    JSR m5_part_set",
        "    JSR m5_score",
        "    JSR music_init",
        "    JMP m5_based",
        ".m5_play                        \\ X = a piece: started (a cut forgotten)",
        "    LDA m5_first,X : TAX",
        "    LDA #0 : STA music_keep_pitch : STA m5_cut : STA m5_fading",
        ".m5_part_play                   \\ X = a part: started (its tempo the base, the next tick",
        "    JSR m5_part_set             \\ to set it, fast or not)",
        "    JSR m5_score",
        "    JSR music_play",
        ".m5_based",
        "    LDA piece_tempo : STA m5_base",
        "    LDA piece_tempo + 1 : STA m5_base + 1",
        "    LDA #&FF : STA m5_fast",
        "    RTS",
        ".m5_part_set                    \\ X = a part: the one playing; a section, the last",
        "    STX m5_part",
        "    LDA m5_gcount,X : CMP #2 : BCC m5_set",
        "    STX m5_last",
        ".m5_set",
        "    RTS",
        ".m5_fade                        \\ the music faded out, until a piece is started",
        "    LDA #1 : STA m5_fading",
        "    LDA #0 : STA m5_fade_q",
        "    RTS",
        ".m5_sting                       \\ X = a stinger: the music cut, then it",
        "    LDA m5_first,X : STA m5_sting_part",
        "    LDA #CUT_TICKS : STA m5_cut",
        "    LDA #0 : STA m5_cut_q",
        "    RTS",
        ".m5_tick                        \\ A = the layers on (bit k - 1: layer k), Y = fast (0, 1),",
        "    STX m5_near                 \\ X = the nearest mothership's closeness (0-63):",
        "    STA m5_on                   \\ the tempo, the layers' levels, a cut, the duck, a tick; a",
        "    LDX m5_part                 \\ part over, its following one started, the channels'",
        "    LDA m5_fastable,X : BNE m5_may_be_fast  \\ frequencies kept",
        "    LDY #0",
        ".m5_may_be_fast",
        "    CPY m5_fast : BEQ m5_tempo_set",
        "    STY m5_fast",
        "    LDA m5_base : STA piece_tempo",
        "    LDA m5_base + 1 : STA piece_tempo + 1",
        "    TYA : BEQ m5_tempo_set",
        "    LDA m5_base + 1 : LSR A : STA m5_half + 1     \\ fast: base + base >> 1",
        "    LDA m5_base : ROR A",
        "    CLC : ADC m5_base : STA piece_tempo",
        "    LDA m5_half + 1 : ADC m5_base + 1 : STA piece_tempo + 1",
        ".m5_tempo_set",
        "    LDX #0",
        ".m5_layer",
        "    LSR m5_on : BCC m5_layer_off",
        "    SEC : LDA m5_levels_low,X : SBC #LO(LAYER_IN) : STA m5_levels_low,X   \\ on: towards full",
        "    LDA m5_levels_high,X : SBC #HI(LAYER_IN) : BCS m5_layer_at",
        "    LDA #0 : STA m5_levels_low,X",
        "    BEQ m5_layer_at             \\ (always)",
        ".m5_layer_off                   \\ off: towards silent",
        "    CLC : LDA m5_levels_low,X : ADC #LO(LAYER_OUT) : STA m5_levels_low,X",
        "    LDA m5_levels_high,X : ADC #HI(LAYER_OUT)",
        "    CMP #LAYER_SILENT_HIGH : BCC m5_layer_at",
        "    LDA #0 : STA m5_levels_low,X",
        "    LDA #LAYER_SILENT_HIGH",
        ".m5_layer_at",
        "    STA m5_levels_high,X",
        "    STA layer_quieter + 1,X",
        "    INX : CPX #MAX_LAYERS : BNE m5_layer",
        "    LDA #0 : STA layer_quieter",
        "    LDA m5_cut : BEQ m5_uncut   \\ a cut: fading out, then the stinger",
        "    DEC m5_cut : BNE m5_cutting",
        "    LDX m5_sting_part",
        "    LDA #1 : STA music_keep_pitch",
        "    JSR m5_part_play",
        "    JMP m5_uncut",
        ".m5_cutting",
        "    LDA m5_cut_q : CLC : ADC #CUT_STEP : BCC m5_cut_at",
        "    LDA #255",
        ".m5_cut_at",
        "    STA m5_cut_q",
        "    LDX #MAX_LAYERS",
        ".m5_cut_layer",
        "    LDA layer_quieter,X : CLC : ADC m5_cut_q : BCC m5_cut_layered",
        "    LDA #255",
        ".m5_cut_layered",
        "    STA layer_quieter,X",
        "    DEX : BPL m5_cut_layer",
        ".m5_uncut",
        "    LDA m5_fading : BEQ m5_unfaded  \\ a fade: every layer quieter, more each tick",
        "    LDA m5_fade_q : CLC : ADC #FADE_STEP : BCC m5_fade_at",
        "    LDA #255",
        ".m5_fade_at",
        "    STA m5_fade_q",
        "    LDX #MAX_LAYERS",
        ".m5_fade_layer",
        "    LDA layer_quieter,X : CLC : ADC m5_fade_q : BCC m5_faded",
        "    LDA #255",
        ".m5_faded",
        "    STA layer_quieter,X",
        "    DEX : BPL m5_fade_layer",
        ".m5_unfaded",
        "    LDY m5_near : BEQ m5_unducked   \\ the duck: every layer quieter, near a mothership",
        "    LDX #MAX_LAYERS",
        ".m5_duck_layer",
        "    LDA layer_quieter,X : CLC : ADC throb_duck,Y : BCC m5_ducked",
        "    LDA #255",
        ".m5_ducked",
        "    STA layer_quieter,X",
        "    DEX : BPL m5_duck_layer",
        ".m5_unducked",
        "    JSR music_tick",
        "    LDA voice_count : BNE m5_ticked",
        "    LDX m5_part : LDA m5_next,X",
        "    CMP #&FF : BEQ m5_ticked",
        "    CMP #NEXT_RANDOM : BNE m5_not_random",
        "    JSR m5_random : JMP m5_chain",
        ".m5_not_random",
        "    CMP #NEXT_RESUME : BNE m5_not_resume",
        "    LDX #RESUME",
        "    LDA m5_first,X : TAX",
        "    JSR m5_random : JMP m5_chain",
        ".m5_not_resume",
        "    TAX",
        ".m5_chain",
        "    LDA #1 : STA music_keep_pitch",
        "    JSR m5_part_play",
        ".m5_ticked",
        "    JSR m5_throb",
        "    JMP m5_whine_tick",
        ".m5_random                      \\ X = a part: X = one of its group at random, not the last",
        "    LDA m5_gcount,X : STA m5_n  \\ section (rng = 5 rng + 1, its top four bits)",
        "    LDA m5_gfirst,X : STA m5_g",
        "    LDA m5_n : CMP #2 : BCC m5_r_one   \\ (a group of one: itself)",
        "    LDA m5_rng : ASL A : ASL A : CLC : ADC m5_rng : CLC : ADC #1 : STA m5_rng",
        "    LSR A : LSR A : LSR A : LSR A : STA m5_pick",
        "    LDY #0",
        "    LDA m5_last : SEC : SBC m5_g : CMP m5_n : BCS m5_r_all",
        "    DEC m5_n : INY              \\ the last in it: one of the others",
        ".m5_r_all",
        "    STY m5_skip",
        "    LDA m5_pick",
        ".m5_r_mod",
        "    CMP m5_n : BCC m5_r_at",
        "    SBC m5_n : JMP m5_r_mod",
        ".m5_r_at",
        "    CLC : ADC m5_g : TAX",
        "    LDA m5_skip : BEQ m5_r_x",
        "    CPX m5_last : BCC m5_r_x",
        "    INX",
        ".m5_r_x",
        "    RTS",
        ".m5_r_one",
        "    LDX m5_g",
        "    RTS",
        ".m5_score                       \\ X = a part: its table at zp_score",
        "    LDA m5_parts_low,X : STA zp_score",
        "    LDA m5_parts_high,X : STA zp_score + 1",
        "    RTS",
        ".m5_part EQUB 0                 \\ the part playing",
        ".m5_last EQUB &FF               \\ the last section played (&FF: none)",
        ".m5_rng EQUB 0",
        ".m5_n EQUB 0",
        ".m5_g EQUB 0",
        ".m5_pick EQUB 0",
        ".m5_skip EQUB 0",
        ".m5_cut EQUB 0                  \\ a cut's ticks left (0: none)",
        ".m5_fading EQUB 0               \\ fading out (1) or not",
        ".m5_fade_q EQUB 0               \\ the fade's steps quieter",
        ".m5_cut_q EQUB 0                \\ its steps quieter",
        ".m5_sting_part EQUB 0           \\ the stinger it cuts to",
        ".m5_on EQUB 0",
        ".m5_near EQUB 0                 \\ the nearest mothership's closeness (0-63)",
        ".m5_amp EQUB 0                  \\ (the throb's and the whine's)",
        ".m5_fast EQUB &FF               \\ (&FF: to be set)",
        ".m5_base EQUW 0                 \\ the part's tempo",
        ".m5_half EQUW 0",
        ".m5_levels_low EQUB 0, 0, 0     \\ each layer's level, 8.8 steps quieter: silent at first",
        ".m5_levels_high EQUB LAYER_SILENT_HIGH, LAYER_SILENT_HIGH, LAYER_SILENT_HIGH",
        *throb_source(throb),
        *whine_source(whine),
        f'INCLUDE "{PLAYER_FILEPATH}"',
        ".m5_parts_low",
        "    EQUB " + ", ".join(f"LO(score_{p.label})" for p in parts),
        ".m5_parts_high",
        "    EQUB " + ", ".join(f"HI(score_{p.label})" for p in parts),
        *table("m5_first", first),
        *table("m5_next", [p.following for p in parts]),
        *table("m5_gfirst", [p.group_first for p in parts]),
        *table("m5_gcount", [p.group_count for p in parts]),
        *table("m5_fastable", [p.fastable for p in parts]),
        'INCLUDE "m5_pieces.asm"',
        ".bank_end",
        "SAVE bank_start, bank_end",
        "",
    ])


def build(out_dirpath: Path, pieces, stingers=(), resume: str | None = None,
          throb: Throb | None = None, whine: "Whine | None" = None) -> hostbuild.HostBinary:
    """The bank into out_dirpath, from these pieces (numbered in order): each a player's piece
    (played once or looped, as encoded), or a score.Compiled; stingers (names) cut in and, at
    their ends, resume the piece named resume at a random section."""
    out_dirpath.mkdir(parents=True, exist_ok=True)
    parts, first, resume_number = parts_of(pieces, stingers, resume)
    header = ["\\ Generated by phgame.m5.bank: do not edit."]
    (out_dirpath / "m5_tables.asm").write_text("\n".join(header + S.common_source()) + "\n")
    lines = list(header)
    for p in parts:
        lines += S.piece_source(p.label, p.piece, p.layers)
    (out_dirpath / "m5_pieces.asm").write_text("\n".join(lines) + "\n")
    top_filepath = out_dirpath / "mbank.asm"
    top_filepath.write_text(bank_source(parts, first, resume_number, throb, whine))
    binary = hostbuild.build(top_filepath, out_dirpath, "MUSIC")
    assert binary.symbols["bank_start"] == min(ENTRIES.values()) and binary.symbols["m5_whine"] == WHINE_AT and binary.symbols["m5_host"] == HOST_AT
    assert binary.data[ENTRIES["m5_fade"] - 0x8000] == 0x4C          # (its JMP, after m5_host)
    return binary


@dataclass(frozen=True)
class Whine:
    """A raider carrying a human, near: its whine (the composer's whine, mothership_bench.py at
    90197e5) on channels first and second, two sines a tritone apart, C5 rising a fourth to F5
    with its height, panned to its side, trembling at 7 Hz, louder as it nears."""
    first: int
    second: int
    wave: int                       # the orchestra's sine


WHINE_RATE = round(65536 * 7 / 50)  # the tremolo: 7 Hz, 65536ths of a cycle a tick
WHINE_PANS = (8, 11, 12, 13, 14, 15, 0)   # by side, left to right


def whine_tables() -> dict[str, list[int]]:
    """By closeness k (c = k / 63) its level (0 at c 0.01 or less, else 80 to 120); by height a
    (0-63) its two frequencies (523 2^(5a / (12 63)) Hz, and a tritone above); by the tremolo's
    phase its dip (0 to 26 steps)."""
    from .music5000 import frequency_register
    t = {"level": [], "f": [], "ft": []}
    for k in range(64):
        c = k / 63
        t["level"].append(0 if c <= 0.01 else round(80 + 40 * c))
        hz = 523 * 2 ** (5 * (k / 63) / 12)
        t["f"].append(frequency_register(hz))
        t["ft"].append(frequency_register(hz * 2 ** 0.5))
    t["dip"] = [round(26 * (0.5 - 0.5 * math.cos(2 * math.pi * i / 64))) for i in range(64)]
    return t


def whine_source(whine: Whine | None) -> list[str]:
    """The whine's code (BankModel.whine_tick, in 6502) and tables; without one, none."""
    if whine is None:
        return [".m5_whine_tick", "    RTS"]
    t = whine_tables()

    def table(label, values):
        return [f".{label}"] + ["    EQUB " + ", ".join(str(v) for v in values[i:i + 16]) for i in range(0, len(values), 16)]
    A, B_ = whine.first, whine.second
    lines = [
        ".m5_whine_tick                  \\ the whine (m5_whine: its carrier), after the throb",
        "    LDY m5_whine : BNE m5_wh_run",
        "    LDA m5_whine_on : BNE m5_wh_run   \\ (off: once more at 0, then nothing)",
        "    RTS",
        ".m5_wh_run",
        f"    CLC : LDA m5_wh_phase : ADC #LO({WHINE_RATE}) : STA m5_wh_phase",
        f"    LDA m5_wh_phase + 1 : ADC #HI({WHINE_RATE}) : STA m5_wh_phase + 1",
        "    LDA whine_level,Y : BEQ m5_wh_amp",
        "    STA m5_amp",
        "    LDA m5_wh_phase + 1 : LSR A : LSR A : TAX",
        "    LDA m5_amp : SEC : SBC whine_dip,X : BCS m5_wh_amp",
        "    LDA #0",
        ".m5_wh_amp",
        "    STA m5_amp",
        "    LDY m5_whine + 1            \\ its height: the pitches",
        f"    LDA whine_f_low,Y : STA FREQ_LOW + {A}",
        f"    LDA whine_f_middle,Y : STA FREQ_MIDDLE + {A}",
        f"    LDA whine_f_high,Y : STA FREQ_HIGH + {A}",
        f"    LDA whine_ft_low,Y : STA FREQ_LOW + {B_}",
        f"    LDA whine_ft_middle,Y : STA FREQ_MIDDLE + {B_}",
        f"    LDA whine_ft_high,Y : STA FREQ_HIGH + {B_}",
        "    LDA m5_amp",
        f"    STA AMPLITUDE + {A} : STA AMPLITUDE + {B_}",
        f"    LDA #{whine.wave << 4}",
        f"    STA WAVE_SELECT + {A} : STA WAVE_SELECT + {B_}",
        "    LDY m5_whine + 2            \\ its side: the pan",
        "    LDA whine_pans,Y",
        f"    STA CONTROL + {A} : STA CONTROL + {B_}",
        "    LDA m5_whine : BEQ m5_wh_off",
        "    LDA #1",
        ".m5_wh_off",
        "    STA m5_whine_on",
        "    RTS",
        ".m5_whine_on EQUB 0",
        ".m5_wh_phase EQUW 0",
    ]
    for name in ("f", "ft"):
        for part, shift in (("low", 0), ("middle", 8), ("high", 16)):
            lines += table(f"whine_{name}_{part}", [v >> shift & 0xFF for v in t[name]])
    lines += table("whine_level", t["level"])
    lines += table("whine_dip", t["dip"])
    lines += table("whine_pans", list(WHINE_PANS))
    return lines


@dataclass
class BankModel:
    """The bank as the 6502 has it (its parts, their following ones, the random sections, the
    cut to a stinger, the layers and the tempo), in Python: tick() returns the board writes of
    a tick, as m5_tick makes them."""
    parts: list[Part]
    first: list[int]
    resume: int = 0
    part: int = 0
    player: S.SequencePlayer | None = None
    last: int = 0xFF
    rng: int = 0
    cut: int = 0
    cut_q: int = 0
    fading: int = 0
    fade_q: int = 0
    sting_part: int = 0
    fast: int | None = None
    levels: list[int] = field(default_factory=lambda: [S.LAYER_SILENT] * S.MAX_LAYERS)
    throb: Throb | None = None
    throb_on: int = 0
    borrowed: int = 0
    phase: int = 0
    tables: dict = field(default_factory=throb_tables)
    whine: Whine | None = None
    whine_on: int = 0
    whine_phase: int = 0
    whine_t: dict = field(default_factory=whine_tables)

    @classmethod
    def of(cls, pieces, stingers=(), resume: str | None = None, throb: Throb | None = None,
           whine: Whine | None = None) -> "BankModel":
        parts, first, resume_number = parts_of(pieces, stingers, resume)
        return cls(parts, first, resume_number, throb=throb,
                   tables=throb_tables(throb is not None and throb.dedicated), whine=whine)

    def set_part(self, part: int) -> None:
        self.part = part
        if self.parts[part].group_count >= 2:
            self.last = part
        p = self.parts[part]
        ports = self.player.ports if self.player else None
        self.player = S.SequencePlayer(p.piece, voice_layers=p.layers)
        if ports:
            self.player.ports = ports                   # (the bank's: kept across parts)
        self.fast = None

    def play(self, piece: int) -> None:
        """m5_start or m5_play (the model has no board to clear): a cut and a fade forgotten."""
        self.cut = self.fading = 0
        self.set_part(self.first[piece])

    def fade(self) -> None:
        """m5_fade: the music faded out, FADE_STEP steps quieter a tick more, until a piece starts."""
        self.fading, self.fade_q = 1, 0

    def sting(self, piece: int) -> None:
        self.sting_part = self.first[piece]
        self.cut = CUT_TICKS
        self.cut_q = 0

    def random(self, part: int) -> int:
        g, n = self.parts[part].group_first, self.parts[part].group_count
        if n < 2:
            return g
        self.rng = (self.rng * 5 + 1) & 0xFF
        pick = self.rng >> 4
        skip = (self.last - g) & 0xFF < n
        if skip:
            n -= 1
        x = g + pick % n
        if skip and x >= self.last:
            x += 1
        return x

    def tick(self, on: int = 0, fast: int = 0, near: int = 0, carrier=(0, 0, 0)) -> list[tuple[int, int]]:
        p = self.player
        fast = fast if self.parts[self.part].fastable else 0
        if fast != self.fast:
            self.fast = fast
            base = p.piece.steps_per_tick
            p.tempo = base + (base >> 1) if fast else base
        quieter = [0]
        for k in range(S.MAX_LAYERS):
            if on >> k & 1:
                self.levels[k] = max(0, self.levels[k] - S.LAYER_IN)
            else:
                self.levels[k] = min(S.LAYER_SILENT, self.levels[k] + S.LAYER_OUT)
            quieter.append(self.levels[k] >> 8)
        if self.cut:
            self.cut -= 1
            if self.cut == 0:
                self.set_part(self.sting_part)
            else:
                self.cut_q = min(255, self.cut_q + CUT_STEP)
                quieter = [min(255, q + self.cut_q) for q in quieter]
        if self.fading:
            self.fade_q = min(255, self.fade_q + FADE_STEP)
            quieter = [min(255, q + self.fade_q) for q in quieter]
        if near and self.throb:
            quieter = [min(255, q + self.tables["duck"][near]) for q in quieter]
        self.player.layer_quieter = quieter
        writes = self.player.tick()
        if not self.player.voices:
            following = self.parts[self.part].following
            if following == NEXT_RANDOM:
                self.set_part(self.random(self.part))
            elif following == NEXT_RESUME:
                self.set_part(self.random(self.first[self.resume]))
            elif following != NEXT_END:
                self.set_part(following)
        return writes + self.throb_tick(near) + self.whine_tick(*carrier)

    def whine_tick(self, k: int, alt: int, pan: int) -> list[tuple[int, int]]:
        """The whine's writes this tick (m5_whine_tick's)."""
        wh, t = self.whine, self.whine_t
        if wh is None or not k and not self.whine_on:
            return []
        from .music5000 import AMPLITUDE, CONTROL, FREQ_HIGH, FREQ_LOW, FREQ_MIDDLE, WAVE_SELECT
        self.whine_phase = (self.whine_phase + WHINE_RATE) & 0xFFFF
        amp = t["level"][k]
        if amp:
            amp = max(0, amp - t["dip"][self.whine_phase >> 10])
        f, ft = t["f"][alt], t["ft"][alt]
        writes = [(FREQ_LOW + wh.first, f & 0xFF), (FREQ_MIDDLE + wh.first, f >> 8 & 0xFF),
                  (FREQ_HIGH + wh.first, f >> 16), (FREQ_LOW + wh.second, ft & 0xFF),
                  (FREQ_MIDDLE + wh.second, ft >> 8 & 0xFF), (FREQ_HIGH + wh.second, ft >> 16),
                  (AMPLITUDE + wh.first, amp), (AMPLITUDE + wh.second, amp),
                  (WAVE_SELECT + wh.first, wh.wave << 4), (WAVE_SELECT + wh.second, wh.wave << 4),
                  (CONTROL + wh.first, WHINE_PANS[pan]), (CONTROL + wh.second, WHINE_PANS[pan])]
        self.whine_on = int(k > 0)
        return writes

    def throb_tick(self, near: int) -> list[tuple[int, int]]:
        """The throb's writes this tick (m5_throb's)."""
        th, t = self.throb, self.tables
        if th is None or not near and not self.throb_on:
            return []
        from .music5000 import AMPLITUDE, CONTROL, FREQ_HIGH, FREQ_LOW, FREQ_MIDDLE, WAVE_SELECT

        def channel(c, f, amp, pan):
            return [(FREQ_LOW + c, f & 0xFF), (FREQ_MIDDLE + c, f >> 8 & 0xFF), (FREQ_HIGH + c, f >> 16),
                    (AMPLITUDE + c, amp), (WAVE_SELECT + c, th.wave << 4), (CONTROL + c, pan)]
        self.phase = (self.phase + t["rate"][near]) & 0xFFFF
        amp = t["level"][near]
        if amp:
            amp = max(0, amp - t["dip"][self.phase >> 10])
        writes = channel(th.channel, t["f"][near], amp, 13)
        if t["drop"][near] != 255 or th.dedicated:
            amp2 = max(0, amp - t["drop"][near]) if t["drop"][near] != 255 else 0
            if not th.dedicated:
                self.player.ports[th.sharp] = th.sharp | 0x80
                self.player.ports[th.low] = th.low | 0x80
            writes += channel(th.sharp, t["fs"][near], amp2, 11) + channel(th.low, t["fl"][near], amp2, 15)
            self.borrowed = int(not th.dedicated) or self.borrowed
        elif self.borrowed:
            self.borrowed = 0
            writes += self.player.given_back(th.sharp) + self.player.given_back(th.low)
        self.throb_on = int(near > 0)
        return writes
