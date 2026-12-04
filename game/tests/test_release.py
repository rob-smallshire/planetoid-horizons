"""The release disc's text files, read on the machine as a player would: *TYPE in MODE 7."""


def test_text_files_type_at_40_columns(tmp_path):
    from phgame.disc import make_adl
    from phgame.emu import Machine
    from phgame.release import README, license_text, text_files
    with Machine(make_adl(tmp_path / "text.adl", text_files())) as m:
        m.boot()
        m.command("*MOUNT 0")
        for name, text in (("README", README), ("LICENSE", license_text())):
            screen = [r.strip() for r in m.command(f"*TYPE {name}").split("\n")]
            tail = [line.strip() for line in text.rstrip("\n").split("\n")][-18:]
            assert any(screen[k:k + len(tail)] == tail for k in range(len(screen))), (name, screen)
