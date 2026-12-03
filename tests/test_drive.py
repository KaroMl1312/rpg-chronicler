import subprocess

from rpg_chronicler.storage import drive


def record_rclone(monkeypatch, fail_on=None):
    calls = []

    def run(cmd, check):
        calls.append(cmd)
        if fail_on and fail_on in cmd:
            raise subprocess.CalledProcessError(1, cmd)

    monkeypatch.setattr(drive.subprocess, "run", run)
    # dane kampanii synchronizuje osobny mechanizm (tests/test_campaign_sync.py)
    monkeypatch.setattr(drive.campaign_sync, "run_and_print", lambda **kwargs: calls.append(["kampanie"]))
    return calls


def test_sync_pulls_transcripts_summaries_and_audio(monkeypatch, tmp_path):
    for name in ("AUDIO_DIR", "TXT_DIR", "SUMMARY_DIR"):
        monkeypatch.setattr(drive, name, str(tmp_path / name))
    calls = record_rclone(monkeypatch)
    drive.sync_from_gdrive()
    assert calls[2] == ["kampanie"]
    calls.remove(["kampanie"])
    sources = [cmd[2] for cmd in calls]
    assert sources == [drive.RCLONE_TXT_REMOTE, drive.RCLONE_SUMMARY_REMOTE, drive.RCLONE_AUDIO_REMOTE]
    assert "/kampanie.toml" in calls[0] and "/obrazy/**" in calls[0] and "/kampanie.toml" not in calls[1]
    # lokalnych (np. przyciętych) nagrań nie nadpisujemy wersją z Drive
    assert "--ignore-existing" in calls[2] and "--ignore-existing" not in calls[0]
    assert "--update" in calls[0] and "--update" in calls[1]  # nie nadpisujemy nowszych lokalnych zmian


def test_upload_continues_after_failure(monkeypatch, capsys):
    calls = record_rclone(monkeypatch, fail_on=drive.RCLONE_TXT_REMOTE)
    monkeypatch.setattr(drive, "pending_recordings", lambda: [])
    drive.upload_to_gdrive()
    assert calls[1] == ["kampanie"]   # dane kampanii mimo błędu wysyłki transkrypcji
    calls.remove(["kampanie"])
    assert [cmd[3] for cmd in calls] == [drive.RCLONE_TXT_REMOTE, drive.RCLONE_SUMMARY_REMOTE]
    out = capsys.readouterr().out
    assert "Nie udało się wysłać transkrypcji" in out and "Podsumowania wysłane" in out


def test_upload_sends_recordings_without_transcript(monkeypatch, workspace):
    audio, txt = workspace.dirs["audio"], workspace.dirs["txt"]
    (audio / "Sesja_261201.flac").write_bytes(b"x")                 # samo nagranie - idzie na Drive
    (audio / "Sesja_261124.flac").write_bytes(b"x")                 # z transkrypcją - nie
    (txt / "Sesja_261124.txt").write_text("[0.00s -> 1.00s] tekst", encoding="utf-8")
    (audio / "Sesja_261117.m4a").write_bytes(b"x")                  # sesja z notatkami MG - nie
    (txt / "Sesja_261117.notatki.md").write_text("notatki", encoding="utf-8")
    assert drive.pending_recordings() == ["Sesja_261201.flac"]

    monkeypatch.setattr(drive, "AUDIO_DIR", str(audio))
    sent = []

    def run(cmd, check):
        sent.append((cmd, open(cmd[cmd.index("--files-from-raw") + 1], encoding="utf-8").read()))

    monkeypatch.setattr(drive.subprocess, "run", run)
    drive.upload_pending_recordings()
    (cmd, listing), = sent
    assert cmd[2:4] == [str(audio), drive.RCLONE_AUDIO_REMOTE]
    assert "--ignore-existing" in cmd and listing == "Sesja_261201.flac\n"


def test_upload_without_pending_recordings_runs_nothing(monkeypatch):
    monkeypatch.setattr(drive, "pending_recordings", lambda: [])
    monkeypatch.setattr(drive.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(AssertionError("rclone")))
    drive.upload_pending_recordings()
