"""Muzyka: playlisty kampanii, źródła, muzyka sceny i odtwarzacz mpv (prawdziwy, gdy jest zainstalowany)."""
import shutil
import subprocess
import sys
import time

import pytest

from rpg_chronicler import music, session_plans
from rpg_chronicler.web import music_api

needs_mpv = pytest.mark.skipif(not (shutil.which("mpv") and shutil.which("ffmpeg")) or sys.platform == "win32",
                               reason="brak mpv albo ffmpeg")


def test_playlists(workspace):
    created = music.create("Zakon", "Karczma pod Jeleniem")
    assert created.id.startswith("karczma-pod-jeleniem-") and created.loop and not created.shuffle
    path = music.music_dir("Zakon") / f"{created.id}.toml"
    assert path.relative_to(workspace.dirs["txt"]).as_posix().startswith("kampanie/Zakon/muzyka/")
    saved = music.save("Zakon", created.id, created.version, tags=["karczma", " spokój", "karczma", ""],
                       tracks=[("Lutnia", "https://example.com/a"), ("", "muzyka/b.mp3"), ("pusty", " ")],
                       shuffle=True)
    loaded = music.load("Zakon", created.id)
    assert loaded.tags == ["karczma", "spokój"] and loaded.shuffle
    assert loaded.tracks == [("Lutnia", "https://example.com/a"), ("", "muzyka/b.mp3")]
    with pytest.raises(music.VersionConflict):
        music.save("Zakon", created.id, created.version, name="Stara wersja")
    music.create("Zakon", "Bitwa")
    assert [p.name for p in music.list_playlists("Zakon")] == ["Bitwa", "Karczma pod Jeleniem"]
    with pytest.raises(music.MusicError):
        music.save("Zakon", created.id, saved.version, name="  ")
    music.delete("Zakon", created.id)
    with pytest.raises(music.MusicError):
        music.load("Zakon", created.id)
    with pytest.raises(music.MusicError):
        music.load("Zakon", "../x")


def test_sources_and_music_folder(tmp_path, monkeypatch):
    (tmp_path / "sesje").mkdir()
    (tmp_path / "sesje" / "las.ogg").write_bytes(b"x")
    assert music.resolve("https://youtu.be/xyz", str(tmp_path)) == "https://youtu.be/xyz"
    assert music.resolve("sesje/las.ogg", str(tmp_path)) == str(tmp_path / "sesje" / "las.ogg")
    assert music.resolve(str(tmp_path / "sesje" / "las.ogg"), "/nie/ma") == str(tmp_path / "sesje" / "las.ogg")
    assert music.resolve("sesje/brak.ogg", str(tmp_path)) is None
    config = tmp_path / "config"
    config.mkdir()
    (config / "user-dirs.dirs").write_text('XDG_MUSIC_DIR="$HOME/Muzyka"\n', encoding="utf-8")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(config))
    assert music.default_folder().endswith("Muzyka")


def test_scene_music(workspace):
    session_plans.create("Zakon_261204")
    scene = session_plans.add_scene("Zakon_261204", "Karczma")
    session_plans.save_scene("Zakon_261204", scene.id, scene.version, music="karczma-1a2b")
    assert session_plans.load("Zakon_261204").scenes[0].music == "karczma-1a2b"
    with pytest.raises(ValueError):
        music_api.control("tańcz")


@pytest.fixture
def tones(tmp_path):
    files = []
    for number, freq in enumerate((330, 550)):
        path = tmp_path / f"ton{number}.ogg"
        subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"sine=f={freq}:d=30", str(path)], check=True)
        files.append(path)
    return files


def wait_for(condition, seconds=10.0):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.1)
    return False


@needs_mpv
def test_player_with_real_mpv(workspace, tones, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", "/tmp")   # gniazdo: krótka ścieżka
    monkeypatch.setattr(music, "FADE_SECONDS", 0.1)
    player = music.Player(["--ao=null"])
    try:
        first = music.create("Zakon", "Las")
        first = music.save("Zakon", first.id, first.version, tracks=[("A", str(tones[0])), ("B", str(tones[1])),
                                                                         ("brak", "nie-ma.ogg")])
        status = player.play("Zakon", first, str(tones[0].parent))
        assert status["missing"] == 1 and status["playlist"]["name"] == "Las"
        assert wait_for(lambda: player.status()["playing"] and player.status()["title"] == "ton0.ogg")
        assert player.next()["track"] == 2 or wait_for(lambda: player.status()["track"] == 2)
        assert player.toggle()["paused"] and not player.toggle()["paused"]
        assert player.set_volume(150)["volume"] == 100
        assert player.loop_track(True)["loop_track"] and not player.loop_track(False)["loop_track"]
        player.loop_track(True)
        second = music.create("Zakon", "Walka")
        second = music.save("Zakon", second.id, second.version, tracks=[("", tones[1].name)])
        player.play("Zakon", second, str(tones[0].parent))
        assert wait_for(lambda: player.status()["playlist"]["name"] == "Walka" and player.status()["tracks"] == 1)
        assert not player.status()["loop_track"]   # nowa playlista nie dziedziczy zapętlonego utworu
        empty = music.create("Zakon", "Pusta")
        with pytest.raises(music.MusicError, match="pusta"):
            player.play("Zakon", empty, str(tones[0].parent))
        assert player.stop()["playlist"] is None
    finally:
        player.shutdown()
    assert not player.running and not player.status()["running"]


def test_search_url_and_files(tmp_path):
    assert music.search_url("https://szukaj.example/?q={}&typ=muzyka", "bitwa w deszczu") == \
        "https://szukaj.example/?q=bitwa+w+deszczu&typ=muzyka"
    assert music.search_url("", "las").startswith("https://") and music.search_url("https://a.example/s/", "x") == "https://a.example/s/x"
    with pytest.raises(music.MusicError):
        music.search_url("file:///etc/passwd?{}", "x")
    (tmp_path / "Sesje" / "Karczma").mkdir(parents=True)
    for name in ("Sesje/Karczma/Tawerna Nocą.ogg", "Sesje/bitwa.mp3", "Sesje/okładka.jpg", ".ukryte/tawerna.ogg"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_bytes(b"x")
    assert music.find_files(str(tmp_path), "karczma tawerna") == ["Sesje/Karczma/Tawerna Nocą.ogg"]
    assert music.find_files(str(tmp_path), "") == ["Sesje/bitwa.mp3", "Sesje/Karczma/Tawerna Nocą.ogg"]
    with pytest.raises(music.MusicError):
        music.find_files(str(tmp_path / "brak"), "x")


def test_search_phrase_default_tags():
    assert music.parse_tags(" rpg  music, ambient,, RPG ") == ["rpg", "music", "ambient"]
    assert music.search_phrase("karczma noc", ["rpg music"]) == "karczma noc rpg music"
    assert music.search_phrase("RPG bitwa", ["rpg music", "music"]) == "RPG bitwa music"
    assert music.search_phrase(" las ", []) == "las" and music.search_phrase("", ["ambient"]) == "ambient"
