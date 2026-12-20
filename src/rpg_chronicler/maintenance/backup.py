"""Kopie zapasowe danych kampanii: lokalne repozytorium git z historią plików.

Synchronizacja z Drive przenosi na drugi komputer także pomyłki (skasowaną mapę, nadpisaną kartę), więc nie zastępuje
kopii. Raz dziennie - przed pierwszą synchronizacją dnia - kampanie.toml, kampanie/ i obrazy/ są zapisywane jako commit;
gdy nic się nie zmieniło, nowy nie powstaje. Git przechowuje niezmienione pliki (mapy, zdjęcia) tylko raz.

Repozytorium (bez drzewa roboczego) leży poza folderem transkrypcji - inaczej .git trafiłby na Drive. Program nigdzie
go nie wysyła. Polecenia działają na tymczasowym indeksie i bez konfiguracji użytkownika (podpisy, hooki, końce linii).

Przywracanie (całość albo jedna kampania) najpierw zapisuje obecny stan, potem odtwarza pliki z kopii. Plików dodanych
po zrobieniu kopii nie usuwa. Tylko stdlib + git.
"""
import datetime
import os
import shutil
import subprocess
import tempfile
import threading
import tomllib
from dataclasses import dataclass
from pathlib import Path

from .. import campaigns, settings
from .. import session as _session
from ..config import CAMPAIGNS_FILENAME, IS_WINDOWS
from ..storage.campaign_sync import SYNCED_DIRS, data_dir, is_synced, local_files

REPO_NAME = "kampanie.git"
REF = "refs/heads/master"
OPTIONS = {"core.autocrlf": "false", "core.fileMode": "false", "core.longpaths": "true", "core.quotePath": "false",
           "gc.autoDetach": "false"}
_lock = threading.RLock()      # okno: wątek kopii, synchronizacja i przywracanie


class BackupError(RuntimeError):
    pass


@dataclass(frozen=True)
class Backup:
    commit: str
    created: datetime.datetime
    label: str

    @property
    def name(self) -> str:
        return self.commit[:8]


# --- ustawienia ---

def enabled() -> bool:
    return bool(settings.load().get("kopie.wlaczone", True))


def available() -> bool:
    return shutil.which("git") is not None


def default_folder() -> str:
    return str(data_dir() / "kopie-kampanii")


def repo() -> Path:
    return Path(os.path.expanduser(settings.load().get("kopie.folder") or default_folder())) / REPO_NAME


def _root() -> Path:
    return Path(_session.TXT_DIR)


# --- git ---

def _git(*args: str, data: bytes = b"", index: str | None = None) -> bytes:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env |= {"GIT_DIR": str(repo()), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "LC_ALL": "C"}
    for role in ("AUTHOR", "COMMITTER"):
        env |= {f"GIT_{role}_NAME": "rpg-chronicler", f"GIT_{role}_EMAIL": "kopie@localhost"}
    if index:
        env |= {"GIT_INDEX_FILE": index, "GIT_WORK_TREE": str(_root())}
    options = [arg for key, value in OPTIONS.items() for arg in ("-c", f"{key}={value}")]
    try:
        proc = subprocess.run(["git", *options, *args], input=data, capture_output=True, env=env,
                              cwd=_root() if _root().is_dir() else None,   # usunięty folder też da się odtworzyć
                              creationflags=subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0)
    except OSError as e:
        raise BackupError("Kopie zapasowe wymagają programu git - zainstaluj go." if not available()
                          else f"Nie udało się uruchomić gita: {e}") from e
    if proc.returncode != 0:
        lines = proc.stderr.decode("utf-8", "replace").strip().splitlines()
        raise BackupError(f"Błąd gita ({args[0]}) w {repo()}: {lines[-1] if lines else proc.returncode}")
    return proc.stdout


def _exists() -> bool:
    return (repo() / "HEAD").is_file()


def _prepare() -> None:
    target = repo()
    for name in SYNCED_DIRS:
        if target.resolve().is_relative_to((_root() / name).resolve()):
            raise BackupError(f"Folder kopii {target.parent} leży w danych kampanii ({name}/) - wybierz inny "
                              "w ustawieniach.")
    if _exists():
        return
    try:
        target.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise BackupError(f"Nie można utworzyć folderu kopii {target}: {e}") from e
    _git("init", "--quiet", "--bare")
    _git("symbolic-ref", "HEAD", REF)


def _snapshot() -> str | None:
    """Zapisuje obecne pliki w repozytorium i zwraca ich drzewo (jeszcze bez commita); None = nie ma danych."""
    files = local_files(_root())
    if not files:
        return None
    _prepare()
    with tempfile.TemporaryDirectory(prefix="rpg-chronicler-kopia-") as tmp:
        index = os.path.join(tmp, "index")
        # --remove: plik usunięty w trakcie (okno, synchronizacja) jest po prostu pomijany
        _git("update-index", "--add", "--remove", "-z", "--stdin", index=index,
             data="".join(f"{rel}\0" for rel in sorted(files)).encode())
        return _git("write-tree", index=index).decode().strip()


# --- tworzenie ---

def list_backups(limit: int | None = None) -> list[Backup]:
    """Kopie od najnowszej."""
    if not _exists() or not _git("for-each-ref", REF):
        return []
    args = [f"--max-count={limit}"] if limit else []
    found = []
    for line in _git("log", "--format=%H%x09%ct%x09%s", *args, REF).decode("utf-8", "replace").splitlines():
        commit, seconds, label = line.split("\t", 2)
        found.append(Backup(commit, datetime.datetime.fromtimestamp(int(seconds)), label))
    return found


def newest() -> Backup | None:
    return next(iter(list_backups(1)), None)


def create(label: str = "Kopia ręczna") -> Backup | None:
    """Nowa kopia; None, gdy nie ma czego kopiować albo nic się nie zmieniło od ostatniej."""
    with _lock:
        tree, last = _snapshot(), newest()
        if tree is None or (last and _git("rev-parse", f"{last.commit}^{{tree}}").decode().strip() == tree):
            return None
        parent = ["-p", last.commit] if last else []
        commit = _git("commit-tree", tree, *parent, data=label.encode()).decode().strip()
        # ze starą wartością: gdy kopię zrobił w tej chwili drugi proces (okno i CLI), git odmówi zamiast ją zgubić
        _git("update-ref", REF, commit, last.commit if last else "0" * len(commit))
        _git("gc", "--auto", "--quiet")
        return newest()


def daily() -> Backup | None:
    """Kopia, jeśli dzisiaj jeszcze żadnej nie było (i są włączone)."""
    with _lock:
        if not enabled():
            return None
        last = newest()
        if last and last.created.date() == datetime.date.today():
            return None
        return create("Kopia dzienna")


def daily_and_print() -> None:
    """Dla CLI przed synchronizacją: nieudana kopia nie przerywa reszty."""
    try:
        created = daily()
    except BackupError as e:
        print(f"[OSTRZEŻENIE] Kopia zapasowa kampanii: {e}")
        return
    if created:
        print(f"[INFO] Kopia zapasowa kampanii: {created.name} w {repo()}")


# --- przywracanie ---

def find(name: str) -> Backup:
    """Kopia po identyfikatorze (z listy, co najmniej 4 znaki) albo „ostatnia”."""
    found = [b for b in list_backups() if name == "ostatnia" or (len(name) >= 4 and b.commit.startswith(name))]
    if not found or (len(found) > 1 and name != "ostatnia"):
        raise BackupError(f"Nie ma kopii „{name}” w {repo()}.")
    return found[0]


def _read(backup: Backup, rel: str) -> bytes:
    return _git("cat-file", "blob", f"{backup.commit}:{rel}")


def _files(backup: Backup) -> list[str]:
    names = _git("ls-tree", "-r", "-z", "--name-only", "--full-tree", backup.commit).decode("utf-8").split("\0")
    return [rel for rel in names if is_synced(rel)]


def _parse(data: bytes, where: str) -> dict[str, campaigns.Campaign]:
    try:
        return campaigns.parse_campaigns(tomllib.loads(data.decode("utf-8")))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as e:
        raise BackupError(f"Plik {CAMPAIGNS_FILENAME} {where} ma błąd: {e}") from e


def _current_campaigns() -> dict[str, campaigns.Campaign]:
    try:
        return _parse((_root() / CAMPAIGNS_FILENAME).read_bytes(), "na dysku")
    except FileNotFoundError:
        return {}


def _campaign_of(rel: str) -> str | None:
    parts = rel.split("/")
    return parts[1] if len(parts) > 2 else None


def differences(backup: Backup) -> dict:
    """Co zmieniłoby przywrócenie: wszystkie pliki i podział na kampanie (z wpisem w kampanie.toml)."""
    with _lock:
        archived, tree = _files(backup), _snapshot()
        if tree is None:
            changed = archived
        else:
            raw = _git("diff-tree", "-r", "-z", "--name-only", "--no-renames", backup.commit, tree)
            different = set(raw.decode("utf-8").split("\0"))
            changed = [rel for rel in archived if rel in different]   # bez plików dodanych po zrobieniu kopii
        per_campaign = {key: [] for rel in archived if (key := _campaign_of(rel))}
        for rel in changed:
            if key := _campaign_of(rel):
                per_campaign[key].append(rel)
        if CAMPAIGNS_FILENAME in archived:
            try:
                old, now = _parse(_read(backup, CAMPAIGNS_FILENAME), "w kopii"), _current_campaigns()
            except BackupError:
                old, now = {}, {}   # zepsuty plik: zostaje przywrócenie całości
            for key, campaign in old.items():
                items = per_campaign.setdefault(key, [])
                if now.get(key) != campaign:
                    items.insert(0, f"{CAMPAIGNS_FILENAME} [{key}]")
    return {"all": changed, "campaigns": dict(sorted(per_campaign.items(), key=lambda kv: kv[0].casefold()))}


def restore(backup: Backup, campaign: str | None = None) -> tuple[list[str], Backup | None]:
    """Odtwarza pliki różniące się od kopii (całość albo jedną kampanię); zwraca je i kopię ze stanem sprzed zmiany.

    Wołać z zatrzymaną synchronizacją (CampaignSync.locked) - inaczej mogłaby wysyłać pliki w trakcie podmiany.
    """
    with _lock:
        changes = differences(backup)
        if campaign is not None and campaign not in changes["campaigns"]:
            raise BackupError(f"Kopia {backup.name} nie ma kampanii {campaign}.")
        todo = changes["all"] if campaign is None else changes["campaigns"][campaign]
        if not todo:
            return [], None
        entry = None
        if campaign is not None and todo[0].startswith(CAMPAIGNS_FILENAME):
            _current_campaigns()   # plik z błędem: zapis jednej kampanii skasowałby pozostałe
            entry = _parse(_read(backup, CAMPAIGNS_FILENAME), "w kopii")[campaign]
        create(f"Przed przywróceniem kopii z {backup.created:%d.%m.%Y %H:%M}")
        before = newest()   # gdy nic się nie zmieniło od ostatniej kopii, to ona jest stanem sprzed zmiany
        try:
            for rel in todo:
                if entry is not None and rel == todo[0]:
                    campaigns.update_campaign(entry, str(_root() / CAMPAIGNS_FILENAME))
                else:
                    _write_file(_root() / rel, _read(backup, rel))
        except (OSError, BackupError) as e:
            raise BackupError(f"Przywracanie przerwane: {e}. Stan sprzed przywracania jest w kopii "
                              f"{before.name if before else '-'}.") from e
        return todo, before


def _write_file(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.part")
    tmp.write_bytes(data)
    os.replace(tmp, path)
