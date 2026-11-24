"""The host's sounds (host/sound.asm) in py65: Planetoid's envelopes and ours (the clunk's), and the
clunk's voices, as the OS is asked for them (OSWORD 8 and 7)."""

from pathlib import Path

from phgame import game_ref as GR
from phgame import hostbuild
from phgame.m6502 import Host6502

GAME_DIRPATH = Path(__file__).resolve().parents[1]


def calls(cpu, sym, n):
    log = cpu.mem[sym["log"]:sym["log"] + 15 * n]
    return [(log[15 * k], log[15 * k + 1:15 * k + 15]) for k in range(n)]


def test_the_clunk(tmp_path):
    """Envelope 5: an instant attack to 126, then down 6 a centisecond to silence (0.21 s), after
    Planetoid's four; sound 20 (game_ref.SND_CLUNK, a hull hit): two voices together, square tones
    on channels 1 and 2 (flushed, synchronised: &0111, &0112), envelope 5, pitches 103 and 130 (about
    540 and 800 Hz: the OS's 4 a semitone from 89, A at 440 Hz), 0.25 s; each byte sign-extended to
    a word, as Planetoid's ins_param (the OS takes the pitch's low byte)."""
    b = hostbuild.build(GAME_DIRPATH / "host" / "sound_bench.asm", tmp_path, "sound.bin")
    cpu = Host6502(b)
    sym = b.symbols
    cpu.call(sym["define_envelopes"])
    envs = calls(cpu, sym, 5)
    assert [a for a, _ in envs] == [8] * 5 and [blk[0] for _, blk in envs] == [1, 2, 3, 4, 5]
    assert envs[4][1] == [5, 1, 0, 0, 0, 0, 0, 0, 126, 250, 0, 250, 126, 0]
    cpu.mem[sym["log_n"]] = 0
    cpu.call(sym["play_sound"], a=GR.SND_CLUNK)
    (a0, v0), (a1, v1) = calls(cpu, sym, 2)
    assert (a0, a1) == (7, 7) and cpu.mem[sym["log_n"]] == 30
    assert v0[:8] == [0x11, 1, 5, 0, 103, 0, 5, 0] and v1[:8] == [0x12, 1, 5, 0, 130, 255, 5, 0]   # (sign-extended, as Planetoid's 130)
    for pitch, hz in ((103, 540), (130, 800)):
        assert abs(440 * 2 ** ((pitch - 89) / 48) - hz) / hz < 0.01
    assert GR.SND_CLUNK == 20 and GR.SND_CLUNK < 32       # (a bit of the frame's sounds word)
