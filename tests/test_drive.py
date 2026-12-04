import os
import shutil
import subprocess

import pytest

from rpg_chronicler.storage import drive

KEYS = {"Warhammer", "Gra-Leśna"}


def test_campaign_folder_for_session_and_campaign_files():
    assert drive.campaign_folder("Warhammer_261015.txt", KEYS) == "Warhammer"
    assert drive.campaign_folder("Warhammer_261015_podsumowanie.txt", KEYS) == "Warhammer"
    assert drive.campaign_folder("Nieznana_261015.txt", KEYS) is None         # nie kampania - główny folder
    assert drive.campaign_folder("kampanie.toml", KEYS) is None
    assert drive.campaign_folder("BEZ_Warhammer_261015.txt", KEYS) == "Warhammer"      # stara kopia w archiwum
    assert drive.campaign_folder("Warhammer.txt", KEYS) is None
    assert drive.campaign_folder("stan-kampanii-Warhammer.md", KEYS) == "Warhammer"
    assert drive.campaign_folder("encyklopedia-Gra-Leśna.pdf", KEYS) == "Gra-Leśna"
    assert drive.campaign_folder("dziennik-Warhammer-Jan_Kowalski.md", KEYS) == "Warhammer"
    assert drive.campaign_folder("dziennik-Gra-Leśna-Jan.md", KEYS) == "Gra-Leśna"   # najdłuższy pasujący klucz
    assert drive.campaign_folder("notatki-mg-Inna.md", KEYS) is None


def test_paths_between_drive_and_local():
    assert drive.remote_path("Warhammer_1.txt", KEYS) == "Warhammer/Warhammer_1.txt"
    assert drive.remote_path("archiwum/Warhammer_1.txt", KEYS) == "Warhammer/archiwum/Warhammer_1.txt"
    assert drive.remote_path("Inna_Gra_1.txt", KEYS) == "Inna_Gra_1.txt"
    assert drive.local_path("Warhammer/Warhammer_1.txt") == "Warhammer_1.txt"
    assert drive.local_path("Warhammer/archiwum/Warhammer_1.txt") == "archiwum/Warhammer_1.txt"
    assert drive.local_path("archiwum/X.txt") == "archiwum/X.txt"
    assert drive.local_path("kampanie.toml") is None and drive.local_path("kampanie/W/plan.md") is None
    assert drive.local_path("obrazy/W/a.jpg") is None
    listing = ["Warhammer_1.txt", "Warhammer/Warhammer_2.txt", "archiwum/Warhammer_0.txt", "kampanie.toml",
               "X.txt", "obrazy/Warhammer/a.jpg"]
    assert drive.misplaced(listing, KEYS, ended={"Warhammer"}) == [
        ("Warhammer_1.txt", "Warhammer/archiwum/Warhammer_1.txt"), ("Warhammer/Warhammer_2.txt", "Warhammer/archiwum/Warhammer_2.txt"),
        ("archiwum/Warhammer_0.txt", "Warhammer/archiwum/Warhammer_0.txt")]
    assert drive.misplaced(listing, KEYS) == [("Warhammer_1.txt", "Warhammer/Warhammer_1.txt"),
                                              ("archiwum/Warhammer_0.txt", "Warhammer/archiwum/Warhammer_0.txt")]


def _files(root):
    return sorted(os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/")
                  for d, _, names in os.walk(root) for f in names)


@pytest.mark.skipif(not shutil.which("rclone"), reason="brak rclone")
def test_sync_and_upload_with_campaign_folders(monkeypatch, workspace, tmp_path):
    """Prawdziwy rclone na lokalnych folderach zamiast Drive."""
    remotes = {kind: tmp_path / f"drive-{kind}" for kind in ("audio", "txt", "summary")}
    for kind, remote in remotes.items():
        remote.mkdir()
        monkeypatch.setattr(drive, {"audio": "RCLONE_AUDIO_REMOTE", "txt": "RCLONE_TXT_REMOTE",
                                    "summary": "RCLONE_SUMMARY_REMOTE"}[kind], str(remote))
        monkeypatch.setattr(drive, {"audio": "AUDIO_DIR", "txt": "TXT_DIR", "summary": "SUMMARY_DIR"}[kind],
                            str(workspace.dirs[kind]))
    monkeypatch.setattr(drive.campaign_sync, "run_and_print", lambda **kwargs: None)
    monkeypatch.setattr(drive, "known_campaigns", lambda: {"Warhammer", "Fallout"})
    txt, summary = remotes["txt"], remotes["summary"]
    # stary układ na Drive (płasko) + już uporządkowany plik + dane kampanii
    (txt / "Warhammer_261015.txt").write_text("[0.00s -> 1.00s] a", encoding="utf-8")
    (txt / "Fallout").mkdir()
    (txt / "Fallout" / "Fallout_261020.txt").write_text("[0.00s -> 1.00s] b", encoding="utf-8")
    (txt / "kampanie.toml").write_text("", encoding="utf-8")
    (txt / "archiwum").mkdir()
    (txt / "archiwum" / "Warhammer_250101.txt").write_text("stara", encoding="utf-8")
    (summary / "encyklopedia-Warhammer.md").write_text("e", encoding="utf-8")
    (remotes["audio"] / "Fallout_261020.flac").write_bytes(b"x")

    drive.sync_from_gdrive()
    assert _files(txt) == ["Fallout/Fallout_261020.txt", "Warhammer/Warhammer_261015.txt",
                           "Warhammer/archiwum/Warhammer_250101.txt", "kampanie.toml"]
    assert _files(summary) == ["Warhammer/encyklopedia-Warhammer.md"]
    assert _files(remotes["audio"]) == ["Fallout/Fallout_261020.flac"]
    # lokalnie płasko, bez danych kampanii (te synchronizuje campaign_sync)
    assert _files(workspace.dirs["txt"]) == ["Fallout_261020.txt", "Warhammer_261015.txt",
                                             "archiwum/Warhammer_250101.txt"]
    assert _files(workspace.dirs["audio"]) == ["Fallout_261020.flac"]

    (workspace.dirs["txt"] / "Warhammer_261015.mowcy.json").write_text("{}", encoding="utf-8")
    (workspace.dirs["txt"] / ".ukryty").write_text("", encoding="utf-8")
    (workspace.dirs["summary"] / "Warhammer_261015_podsumowanie.txt").write_text("k", encoding="utf-8")
    (workspace.dirs["audio"] / "Warhammer_261201.flac").write_bytes(b"y")     # bez transkrypcji - wysyłane
    drive.upload_to_gdrive()
    assert "Warhammer/Warhammer_261015.mowcy.json" in _files(txt) and ".ukryty" not in _files(txt)
    assert "Warhammer/Warhammer_261015_podsumowanie.txt" in _files(summary)
    assert _files(remotes["audio"]) == ["Fallout/Fallout_261020.flac", "Warhammer/Warhammer_261201.flac"]

    assert drive.archive_on_gdrive("Fallout_261020") == 2
    assert "Fallout/archiwum/Fallout_261020.txt" in _files(txt)
    assert _files(remotes["audio"])[0] == "Fallout/archiwum/Fallout_261020.flac"

    drive.upload_recording(str(workspace.dirs["audio"] / "Warhammer_261201.flac"))


def test_upload_continues_after_failure(monkeypatch, capsys):
    calls = []

    def fake_upload(local, remote, extra=()):
        calls.append(remote)
        if remote == drive.RCLONE_TXT_REMOTE:
            raise subprocess.CalledProcessError(1, "rclone")

    monkeypatch.setattr(drive, "upload", fake_upload)
    monkeypatch.setattr(drive.campaign_sync, "run_and_print", lambda **kwargs: calls.append("kampanie"))
    monkeypatch.setattr(drive, "pending_recordings", lambda: [])
    drive.upload_to_gdrive()
    # dane kampanii najpierw (zakończona kampania z innego komputera - patrz test_campaign_end.py)
    assert calls == ["kampanie", drive.RCLONE_TXT_REMOTE, drive.RCLONE_SUMMARY_REMOTE]
    out = capsys.readouterr().out
    assert "Nie udało się wysłać transkrypcji" in out and "Podsumowania wysłane" in out


def test_pending_recordings_without_transcript(workspace):
    audio, txt = workspace.dirs["audio"], workspace.dirs["txt"]
    (audio / "Sesja_261201.flac").write_bytes(b"x")                 # samo nagranie - idzie na Drive
    (audio / "Sesja_261124.flac").write_bytes(b"x")                 # z transkrypcją - nie
    (txt / "Sesja_261124.txt").write_text("[0.00s -> 1.00s] tekst", encoding="utf-8")
    (audio / "Sesja_261117.m4a").write_bytes(b"x")                  # sesja z notatkami MG - nie
    (txt / "Sesja_261117.notatki.md").write_text("notatki", encoding="utf-8")
    assert drive.pending_recordings() == ["Sesja_261201.flac"]


def test_upload_without_pending_recordings_runs_nothing(monkeypatch):
    monkeypatch.setattr(drive, "pending_recordings", lambda: [])
    monkeypatch.setattr(drive.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("rclone")))
    drive.upload_pending_recordings()
