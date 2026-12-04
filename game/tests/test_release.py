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


def test_preset_boots_the_game(tmp_path):
    """The Beebium preset carries the disc, its own ROM and a thumbnail, and no other ROM; its
    machine, switched on and nothing pressed, boots to the loading screen and the game plays."""
    import zipfile

    from phgame import preset
    from phgame.emu import Machine
    from phgame.hwdiscs import play_aes
    filepath = preset.build(play_aes(tmp_path), tmp_path / "game.beebium-preset")
    assert sorted(n for n in zipfile.ZipFile(filepath).namelist() if not n.endswith("/")) == [
        f"discs/{preset.DISC_FILENAME}", "preset.json", f"roms/{preset.BOOT_ROM_FILENAME}", "thumbnail.png"]
    with Machine(preset_filepath=filepath) as m:
        assert m.run_until(lambda: m.host_peek(0x355, 1)[0] == 1, 15)          # the title's MODE 1
        m.play()
