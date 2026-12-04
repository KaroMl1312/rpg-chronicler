import os
import shutil

import pytest

from rpg_chronicler import campaigns, cli
from rpg_chronicler.maintenance import campaign_end
from rpg_chronicler.session import list_sessions
from rpg_chronicler.storage import drive


def _files(root):
    return sorted(os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/")
                  for d, _, names in os.walk(root) for f in names)


@pytest.fixture
def setup(workspace, monkeypatch, tmp_path):
    store = {"Warhammer": campaigns.Campaign("Warhammer", "Warhammer", context="opis")}
    monkeypatch.setattr(campaigns, "load_campaigns", lambda path=None: store)
    monkeypatch.setattr(campaigns, "update_campaign", lambda c, path=None: store.__setitem__(c.key, c))
    monkeypatch.setattr(drive.campaign_sync, "run_and_print", lambda **kwargs: None)
    remotes = {}
    for kind, attr in (("audio", "RCLONE_AUDIO_REMOTE"), ("txt", "RCLONE_TXT_REMOTE"), ("summary", "RCLONE_SUMMARY_REMOTE")):
        remotes[kind] = tmp_path / f"drive-{kind}"
        remotes[kind].mkdir()
        monkeypatch.setattr(drive, attr, str(remotes[kind]))
    for kind, attr in (("audio", "AUDIO_DIR"), ("txt", "TXT_DIR"), ("summary", "SUMMARY_DIR")):
        monkeypatch.setattr(drive, attr, str(workspace.dirs[kind]))
    audio, txt, summary = (workspace.dirs[k] for k in ("audio", "txt", "summary"))
    for name in ("Warhammer_261015", "Fallout_261020"):
        (audio / f"{name}.flac").write_bytes(b"x")
        (txt / f"{name}.txt").write_text("[0.00s -> 1.00s] tekst", encoding="utf-8")
        (summary / f"{name}_podsumowanie.txt").write_text("kronika", encoding="utf-8")
    (summary / "encyklopedia-Warhammer.md").write_text("e", encoding="utf-8")
    (summary / "dziennik-Warhammer-Jan_Kowalski.md").write_text("d", encoding="utf-8")
    (txt / "stan-kampanii-Warhammer.md").write_text("s", encoding="utf-8")
    (txt / "archiwum").mkdir()
    (txt / "archiwum" / "BEZ_Warhammer_250101.txt").write_text("stara kopia", encoding="utf-8")
    return store, remotes


def test_end_moves_campaign_files_only(setup, workspace):
    moves = campaign_end.end_moves("Warhammer")
    names = sorted(os.path.basename(m.src) for m in moves)
    assert names == ["Warhammer_261015.flac", "Warhammer_261015.txt", "Warhammer_261015_podsumowanie.txt",
                     "dziennik-Warhammer-Jan_Kowalski.md", "encyklopedia-Warhammer.md", "stan-kampanii-Warhammer.md"]
    assert all(os.path.dirname(m.dst).endswith("archiwum") for m in moves)


@pytest.mark.skipif(not shutil.which("rclone"), reason="brak rclone")
def test_end_and_resume_campaign_locally_and_on_drive(setup, workspace, capsys):
    store, remotes = setup
    drive.upload_to_gdrive()
    assert "Warhammer/Warhammer_261015.txt" in _files(remotes["txt"])
    (remotes["audio"] / "Warhammer_261015.flac").write_bytes(b"x")        # nagranie wysłane jeszcze po staremu

    assert cli.main(["end-campaign", "Warhammer", "--dry-run"]) == 0
    assert store["Warhammer"].ended == "" and len(list_sessions()) == 2

    assert cli.main(["end-campaign", "Warhammer"]) == 0
    assert store["Warhammer"].ended and store["Warhammer"].context == "opis"
    assert [s.name for s in list_sessions()] == ["Fallout_261020"]
    assert (workspace.dirs["summary"] / "archiwum" / "encyklopedia-Warhammer.md").exists()
    assert _files(remotes["txt"]) == ["Fallout/Fallout_261020.txt", "Warhammer/archiwum/BEZ_Warhammer_250101.txt",
                                      "Warhammer/archiwum/Warhammer_261015.txt",
                                      "Warhammer/archiwum/stan-kampanii-Warhammer.md"]
    assert "Warhammer/archiwum/Warhammer_261015.flac" in _files(remotes["audio"])

    # wysyłka nie odkłada plików z powrotem do folderu kampanii
    drive.upload_to_gdrive()
    assert not [f for f in _files(remotes["summary"]) if f.startswith("Warhammer/") and "/archiwum/" not in f]

    assert cli.main(["end-campaign", "Warhammer", "--wznow"]) == 0
    assert store["Warhammer"].ended == ""
    assert sorted(s.name for s in list_sessions()) == ["Fallout_261020", "Warhammer_261015"]
    # stara kopia „BEZ_…” zostaje w archiwum
    assert (workspace.dirs["txt"] / "archiwum" / "BEZ_Warhammer_250101.txt").exists()
    assert "Warhammer/archiwum/BEZ_Warhammer_250101.txt" in _files(remotes["txt"])
    assert "Warhammer/Warhammer_261015.txt" in _files(remotes["txt"])
    assert cli.main(["end-campaign", "Warhammer", "--wznow"]) == 1      # nie jest zakończona


def test_other_computer_archives_local_copies(setup, workspace):
    """Kampania zakończona na innym komputerze: kampanie.toml ma datę, lokalne kopie idą do archiwum."""
    store, _ = setup
    store["Warhammer"] = campaigns.Campaign("Warhammer", "Warhammer", ended="2026-12-04")
    archived = workspace.dirs["txt"] / "archiwum" / "Warhammer_261015.txt"
    archived.write_text("nowsza z Drive", encoding="utf-8")
    os.utime(archived, (2_000_000_000, 2_000_000_000))
    moves = campaign_end.archive_ended_locally()
    assert len(moves) == 6
    assert archived.read_text(encoding="utf-8") == "nowsza z Drive"           # nowsza wersja wygrywa
    assert [s.name for s in list_sessions()] == ["Fallout_261020"]


def test_unknown_campaign(setup):
    assert cli.main(["end-campaign", "Nieznana", "--offline"]) == 1


def test_campaign_end_date_roundtrip(tmp_path):
    path = str(tmp_path / "kampanie.toml")
    campaigns.save_campaigns({"Warhammer": campaigns.Campaign("Warhammer", "Warhammer", ended="2026-12-04")}, path)
    assert 'zakonczona = "2026-12-04"' in open(path, encoding="utf-8").read()
    assert campaigns.load_campaigns(path)["Warhammer"].ended == "2026-12-04"
