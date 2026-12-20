"""Kopie zapasowe danych kampanii w repozytorium git: historia, kopia dzienna, przywracanie całości i jednej kampanii."""
import datetime
import shutil
import subprocess

import pytest

from rpg_chronicler import campaigns, cli, config, settings
from rpg_chronicler.campaigns import Campaign
from rpg_chronicler.maintenance import backup
from rpg_chronicler.storage import campaign_sync
from rpg_chronicler.web import backup_api, sync_api

pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="brak gita")
LOAD_CAMPAIGNS = campaigns.load_campaigns   # fixture workspace podmienia ją na pustą


def write(root, rel, text):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


@pytest.fixture
def data(workspace, monkeypatch, tmp_path):
    monkeypatch.setattr(campaigns, "load_campaigns", LOAD_CAMPAIGNS)
    monkeypatch.setenv(settings.ENV_VAR, str(tmp_path / "ustawienia.toml"))
    root = workspace.dirs["txt"]
    monkeypatch.setattr(config, "TXT_DIR", str(root))
    campaigns.update_campaign(Campaign("Zakon", "System", context="Stary opis"))
    campaigns.update_campaign(Campaign("Lublin", "System", context="Opis Lublina"))
    write(root, "kampanie/Zakon/karty/pan_żółw.md", "PŻ 10\r\n")   # polskie znaki, końce linii bez zmian
    write(root, "kampanie/Lublin/karty/kupiec.md", "PŻ 5\n")
    write(root, "obrazy/Zakon/jan.jpg", "zdjęcie")
    write(root, "Zakon_261201.txt", "transkrypcja")
    return root


def move_back(monkeypatch, days):
    """Kolejne kopie powstają „days” dni temu."""
    real = backup._git
    stamp = int((datetime.datetime.now() - datetime.timedelta(days=days)).timestamp())

    def git(*args, **kwargs):
        if args[0] != "log":
            return real(*args, **kwargs)
        lines = real(*args, **kwargs).decode().splitlines()
        return "".join("\t".join([c, str(stamp), s]) + "\n" for c, _, s in (x.split("\t") for x in lines)).encode()
    monkeypatch.setattr(backup, "_git", git)


def test_history_only_with_campaign_data_and_changes(data):
    write(data, "kampanie/Zakon/.ukryty.md.part", "x")
    write(data, "kampanie/Zakon/.gitignore", "*.md")     # nie może wyłączyć plików z kopii
    first = backup.create()
    assert backup._files(first) == ["kampanie.toml", "kampanie/Lublin/karty/kupiec.md",
                                    "kampanie/Zakon/karty/pan_żółw.md", "obrazy/Zakon/jan.jpg"]
    assert backup.create() is None                       # bez zmian
    write(data, "kampanie/Zakon/karty/pan_żółw.md", "PŻ 7")
    (data / "obrazy/Zakon/jan.jpg").unlink()
    second = backup.create("Druga")
    assert [b.commit for b in backup.list_backups()] == [second.commit, first.commit]
    assert "obrazy/Zakon/jan.jpg" not in backup._files(second)
    assert backup.newest().label == "Druga"
    assert not list(data.rglob(".git"))                  # .git w folderze transkrypcji trafiłby na Drive


def test_missing_data_does_not_make_a_backup(data):
    backup.create()
    for name in ("kampanie", "obrazy"):
        shutil.rmtree(data / name)
    (data / "kampanie.toml").unlink()
    assert backup.create() is None and len(backup.list_backups()) == 1


def test_daily_once_a_day(data, monkeypatch):
    assert backup.daily().label == "Kopia dzienna"
    write(data, "kampanie/Zakon/karty/pan_żółw.md", "PŻ 7")
    assert backup.daily() is None
    move_back(monkeypatch, 1)
    assert backup.daily() is not None
    settings.save({"kopie.wlaczone": False})
    write(data, "kampanie/Zakon/karty/pan_żółw.md", "PŻ 1")
    move_back(monkeypatch, 3)
    assert backup.daily() is None


def test_user_git_config_is_ignored(data, tmp_path, monkeypatch):
    """Podpisywanie commitów, hooki i autocrlf użytkownika nie mogą zepsuć kopii."""
    bad = tmp_path / "gitconfig"
    bad.write_text("[commit]\n gpgsign = true\n[core]\n autocrlf = true\n[gpg]\n program = nie-ma\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(bad))
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "inne"))
    made = backup.create()
    assert backup._read(made, "kampanie/Zakon/karty/pan_żółw.md") == "PŻ 10\r\n".encode()
    assert not (tmp_path / "inne").exists()


def test_restore_everything_and_undo(data):
    old = backup.create()
    write(data, "kampanie/Zakon/karty/pan_żółw.md", "zepsute")
    (data / "kampanie/Lublin/karty/kupiec.md").unlink()
    write(data, "kampanie/Zakon/karty/nowa.md", "dodana później")
    files, before = backup.restore(old)
    assert files == ["kampanie/Lublin/karty/kupiec.md", "kampanie/Zakon/karty/pan_żółw.md"]
    assert (data / "kampanie/Zakon/karty/pan_żółw.md").read_bytes() == "PŻ 10\r\n".encode()
    assert (data / "kampanie/Lublin/karty/kupiec.md").exists()
    assert (data / "kampanie/Zakon/karty/nowa.md").exists()     # nowsze pliki zostają
    assert backup.restore(old) == ([], None)
    backup.restore(before)
    assert (data / "kampanie/Zakon/karty/pan_żółw.md").read_bytes() == b"zepsute"


def test_restore_one_campaign(data):
    old = backup.create()
    campaigns.update_campaign(Campaign("Zakon", "System", context="Nowy opis"))
    campaigns.update_campaign(Campaign("Lublin", "System", context="Nowy opis Lublina"))
    write(data, "kampanie/Zakon/karty/pan_żółw.md", "zepsute")
    write(data, "kampanie/Lublin/karty/kupiec.md", "PŻ 6")
    files, _ = backup.restore(old, "Zakon")
    assert files == ["kampanie.toml [Zakon]", "kampanie/Zakon/karty/pan_żółw.md"]
    now = campaigns.load_campaigns()
    assert (now["Zakon"].context, now["Lublin"].context) == ("Stary opis", "Nowy opis Lublina")
    assert (data / "kampanie/Lublin/karty/kupiec.md").read_bytes() == "PŻ 6".encode()
    with pytest.raises(backup.BackupError, match="nie ma kampanii"):
        backup.restore(old, "Inna")


def test_broken_campaigns_file(data):
    """Zepsuty kampanie.toml: całość da się przywrócić, a zapis jednej kampanii nie kasuje pozostałych."""
    old = backup.create()
    write(data, "kampanie.toml", "[Zakon\n")
    write(data, "kampanie/Zakon/karty/pan_żółw.md", "zepsute")
    assert backup.restore(old, "Zakon")[0] == ["kampanie/Zakon/karty/pan_żółw.md"]
    assert (data / "kampanie.toml").read_bytes() == b"[Zakon\n"
    assert backup.restore(old)[0] == ["kampanie.toml"]
    assert set(campaigns.load_campaigns()) == {"Zakon", "Lublin"}


def test_restore_after_losing_the_whole_folder(data):
    old = backup.create()
    shutil.rmtree(data)
    files, before = backup.restore(old)
    assert len(files) == 4 and before.commit == old.commit
    assert (data / "obrazy/Zakon/jan.jpg").exists()


def test_folder_inside_campaign_data_is_refused(data):
    settings.save({"kopie.folder": str(data / "kampanie" / "kopie")})
    with pytest.raises(backup.BackupError, match="leży w danych kampanii"):
        backup.create()


def test_without_git(data, monkeypatch, capsys):
    monkeypatch.setattr(backup.shutil, "which", lambda name: None)
    monkeypatch.setattr(backup.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError("git")))
    backup.daily_and_print()
    assert "wymagają programu git" in capsys.readouterr().out
    status = backup_api.status()
    assert status["git"] is False and status["backups"] == []


def test_backup_is_made_before_synchronization(data, tmp_path, monkeypatch):
    """Usunięcie z drugiego komputera przychodzi z Drive, ale plik zostaje w kopii."""
    drive = tmp_path / "drive"
    drive.mkdir()
    make = campaign_sync.CampaignSync
    monkeypatch.setattr(campaign_sync, "CampaignSync", lambda **k: make(data, campaign_sync.FolderRemote(drive)))
    assert campaign_sync.CampaignSync().run().uploaded
    assert backup.newest() is None
    (drive / "obrazy/Zakon/jan.jpg").unlink()
    assert campaign_sync.run_and_print(dry_run=True) and backup.newest() is None
    assert campaign_sync.run_and_print().deleted_local == ["obrazy/Zakon/jan.jpg"]
    assert backup.restore(backup.newest(), "Zakon")[0] == ["obrazy/Zakon/jan.jpg"]
    assert campaign_sync.CampaignSync().run().uploaded == ["obrazy/Zakon/jan.jpg"]   # wraca też na Drive


def test_window_restore_waits_for_synchronization(data):
    made = backup_api.create()["created"]
    assert backup_api.create()["created"] is None
    write(data, "kampanie/Zakon/karty/pan_żółw.md", "zepsute")
    assert backup_api.preview(made)["all"] == ["kampanie/Zakon/karty/pan_żółw.md"]
    with sync_api.engine().locked(), pytest.raises(campaign_sync.SyncError, match="już trwa"):
        backup_api.restore(made, None)
    assert backup_api.restore(made, "Zakon")["files"] == ["kampanie/Zakon/karty/pan_żółw.md"]


def test_window_reports_failed_daily_backup(data, monkeypatch):
    settings.save({"kopie.folder": str(data / "kampanie")})
    backup_api.daily()
    assert "leży w danych kampanii" in backup_api.status()["error"]
    settings.save({})
    backup_api.daily()
    assert backup_api.status()["error"] == ""


def test_cli(data, capsys):
    assert cli.main(["backup"]) == 0
    name = backup.newest().name
    assert cli.main(["backup"]) == 0 and "Bez zmian" in capsys.readouterr().out
    write(data, "kampanie/Zakon/karty/pan_żółw.md", "zepsute")
    assert cli.main(["backup", "--przywroc", name, "--kampania", "Zakon", "--dry-run"]) == 0
    assert (data / "kampanie/Zakon/karty/pan_żółw.md").read_bytes() == b"zepsute"
    assert cli.main(["backup", "--przywroc", "ostatnia"]) == 0
    assert (data / "kampanie/Zakon/karty/pan_żółw.md").read_bytes() == "PŻ 10\r\n".encode()
    assert cli.main(["backup", "--lista"]) == 0
    assert "Przed przywróceniem" in capsys.readouterr().out
    assert cli.main(["backup", "--przywroc", "ffff"]) == 1
    assert cli.main(["backup", "--kampania", "Zakon"]) == 1


def test_repository_is_healthy(data):
    backup.create()
    subprocess.run(["git", "--git-dir", str(backup.repo()), "fsck", "--strict"], check=True, capture_output=True)
