"""The ARM1 linter: known encodings."""

import pytest

from phgame.arm1lint import classify


def severities(word):
    return {s for s, _ in classify(word)}


@pytest.mark.parametrize("word,what", [
    (0xE0010392, "mul r1, r2, r3"),
    (0xE0214392, "mla r1, r2, r3, r4"),
    (0xE0810392, "umull"),
    (0xE1020091, "swp r0, r1, [r2]"),
    (0xE10F0000, "mrs r0, cpsr"),
    (0xE129F000, "msr cpsr_fc, r0"),
    (0xE12FFF1E, "bx lr"),
    (0xE1D000B0, "ldrh r0, [r0]"),
    (0xEE000010, "mcr p0, ..."),
    (0xED900100, "ldc p1, ..."),
    (0xEE012003, "cdp p0, ..."),
    (0xE8D00003, "ldmia r0, {r0, r1}^ (user bank, no pc)"),
    (0xF3A00001, "NV condition"),
])
def test_rejects(word, what):
    assert "error" in severities(word), what


@pytest.mark.parametrize("word,what", [
    (0xE3A00041, "mov r0, #65"),
    (0xE0811002, "add r1, r1, r2"),
    (0xE1B00062, "movs r0, r2, rrx"),  # warning only
    (0xE4D40001, "ldrb r0, [r4], #1"),
    (0xEF000000, "swi 0"),
    (0xE8FD8000, "ldmia sp!, {pc}^"),
    (0xE133F000, "teqp r3, #0 (26-bit PSR write)"),
    (0xE1A0F00E, "mov pc, lr"),
    (0x1A000000, "bne"),
    (0xE92D4000, "stmfd sp!, {lr}"),
    (0xE7910102, "ldr r0, [r1, r2, lsl #2]"),
])
def test_accepts(word, what):
    assert "error" not in severities(word), what


def test_arm1_bug_warnings():
    assert severities(0xE1B00062) == {"warning"}      # movs r0, r2, rrx
    assert severities(0xE1B00372) == {"warning"}      # movs r0, r2, ror r3
    assert "warning" in severities(0xE8FD8001)        # ldmia sp!, {r0, pc}^ : writeback with ^


def test_hello_builds_and_lints(tmp_path):
    from pathlib import Path
    from phgame.armbuild import build
    b = build([Path(__file__).parent.parent / "arm" / "hello.s"], tmp_path, "hello", 0x8000)
    assert b.data[:4] != b"\0\0\0\0"
    assert b.symbols["start"] == 0x8000
    assert not b.warnings
