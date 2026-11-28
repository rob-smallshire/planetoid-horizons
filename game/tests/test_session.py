"""The play discs' session (host/session.asm, arm/live.s with SESSION): Planetoid's MODE 7
screens between games, in Beebium, on the shared quick-disc machine (conftest.quick_play).

Each test starts from whatever the last left (Escape, SPACE: a fresh game), so they run in any
order: the keys screen once the game is loaded; the keys, the Hall of Fame and the enemies in
turn every 16 s; SPACE plays (not as thrust); Escape quits at once, the score nothing, and the program is
again as loaded (so every new game is the first's: what the other tests on this machine rely
on); game over (lives and score poked into the ARM's game block) leads to the Hall of Fame, a
name entered for a score in it; SPACE plays again; a score not in it goes straight to the
table. Screen memory (&7C00) is checked against phgame.halloffame.
"""

import pytest
from conftest import needs_emulator

from phgame import halloffame as HF

pytestmark = [*needs_emulator, pytest.mark.xdist_group("quick")]


@pytest.fixture(scope="module")
def table():
    """The Hall of Fame as the host should have it (Escape never changes it: score 0)."""
    return list(HF.DEFAULT)


def expect(p, want: bytes, seconds: float = 2.0) -> None:
    p.until(lambda: p.screen() == want, seconds)
    got = p.screen()
    assert got == want, f"\ngot:\n{HF.show(got)}\nwant:\n{HF.show(want)}"


def test_the_keys_screen_after_loading(quick_play, capsys):
    p = quick_play
    want = HF.keys_screen()
    assert p.loaded_screen == want, f"\ngot:\n{HF.show(p.loaded_screen)}\nwant:\n{HF.show(want)}"
    assert want[23 * 40 + 4:23 * 40 + 6] == bytes([HF.CYAN, HF.FLASH])        # the prompt flashes
    rows = HF.visible(want)
    assert rows[HF.KEYS_ROW].startswith("     KEYS:")
    assert {rows[r].index(" - ") for r, _, _ in HF.KEYS} == {17}               # the keys end at column 16,
    assert all(rows[r][17 - len(k):17] == k for r, k, _ in HF.KEYS)            # the dashes line up
    with capsys.disabled():
        print(f"\nsession: the keys screen {p.loaded_at:.1f} s after Shift-Break")


def test_the_attract_screens_in_turn(quick_play, table):
    """The keys, the Hall of Fame and the enemies' screen (issue #13: MODE 2, phgame.enemies'
    picture unpacked onto it) in turn, 16 s each."""
    from phgame import enemies as E
    p = quick_play
    p.to_screens()
    keys, hof = HF.keys_screen(), HF.hof_screen(table, played=p.games > 0)
    first = p.screen()
    assert first in (keys, hof)
    order = [keys, hof, "enemies"]
    k = order.index(first)
    times = []
    for step in range(3):
        nxt = order[(k + 1 + step) % 3]
        if nxt == "enemies":
            assert p.until(lambda: p.mode() == 2, 18)
            times.append(p.now())
            p.run(0.5)
            assert p.m.host_peek(0x3000, 0x5000) == E.mode2_bytes(E.render())
        else:
            assert p.until(lambda: p.mode() == 7 and p.screen() == nxt, 18), HF.show(p.screen())
            times.append(p.now())
    assert all(15.8 < b - a < 16.6 for a, b in zip(times, times[1:])), times
    assert hof[23 * 40 + 2 + 3 * (p.games == 0):][:2] == bytes([HF.CYAN, HF.FLASH])   # (flashing)


def test_space_starts_the_game_not_thrusting(quick_play):
    p = quick_play
    p.to_screens()
    p.run(0.1)
    kb = p.m.bbc.keyboard
    kb.key_down(" ")
    assert p.until(lambda: p.mode() == 2, 2)
    p.games += 1
    assert p.until(lambda: p.frames() > 15, 10)
    assert p.ship().speed == 0                                                  # held, but not thrust
    kb.key_up(" ")
    p.until_frames(5, 5)
    kb.key_down(" ")                                                            # pressed anew: thrust
    p.until_frames(10, 5)
    kb.key_up(" ")
    assert p.ship().speed > 0
    g = p.game()
    assert g.lives == 3 and g.level == 1


def test_escape_quits_and_the_next_game_is_the_first(new_game, table):
    p = new_game
    assert p.until_frames(20, 10)
    p.poke_game(SCORE=50000)                                                    # (would be in the table)
    assert p.program() != p.loaded_program
    t0 = p.now()
    assert p.press("escape", lambda: p.mode() == 7, 2)
    assert p.now() - t0 < 0.5                                                   # at once: no GAME OVER wait
    expect(p, HF.hof_screen(table, played=True))                                # the score nothing: not in it
    assert p.program() == p.loaded_program                                      # the program as loaded
    p.new_game(frames=3)
    g = p.game()
    assert (g.lives, g.score, g.level, g.dead) == (3, 0, 1, 0)


def test_game_over_and_a_name_entered(new_game, table, capsys):
    p = new_game
    frame, first_palette = p.palette(10)
    p.poke_game(LIVES=0, SCORE=60000)
    t0 = p.now()
    assert p.until(lambda: p.mode() == 7, 10)
    t = p.now() - t0
    assert 1.8 < t < 3.3, t                                                     # GAME OVER up 2 s (its frames
    # counted: a level's first, where the test pokes it, run slower than 80 ms: 2.98 s before issue #17)
    rank = HF.insert(table, 60000)
    assert rank == 0
    expect(p, HF.hof_screen(table, "congratulations"))
    p.m.bbc.keyboard.type("TESTER\r")                                           # (Caps Lock on, as booted)
    table[rank] = (60000, "TESTER")
    expect(p, HF.hof_screen(table, played=True), 5)
    assert p.program() == p.loaded_program
    p.new_game(frames=3)                                                        # SPACE plays again
    g = p.game()
    assert (g.lives, g.score, g.level, g.dead) == (3, 0, 1, 0)                  # a new game
    assert p.palette(frame) == (frame, first_palette)                           # the palette as the first's,
                                                                                # frame for frame
    with capsys.disabled():
        print(f"\nsession: MODE 7 {t:.2f} s after GAME OVER")


def test_a_score_not_in_the_table(new_game, table):
    p = new_game
    p.poke_game(LIVES=0, SCORE=1000)                                            # (less than the last: not in it)
    assert p.until(lambda: p.mode() == 7, 10)
    expect(p, HF.hof_screen(table, played=True))
    hof = p.screen()
    assert p.until(lambda: p.mode() == 2, 17)                                   # and the attract again:
    assert p.until(lambda: p.mode() == 7, 17)                                   # the enemies, the keys
    expect(p, HF.keys_screen())
