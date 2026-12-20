"""Kopie zapasowe danych kampanii w oknie: kopia dzienna w tle, lista i przywracanie."""
import threading

from ..maintenance import backup
from . import sync_api

LIST_LIMIT = 60         # tyle ostatnich kopii na liście (starsze: rpg-chronicler backup --lista)
CHECK_SECONDS = 3600   # okno bywa otwarte kilka dni - kopia ma powstać także następnego dnia
_state = {"error": ""}


def daily() -> None:
    """Kopia, jeśli dziś jej nie było. Błąd pokazuje okno (cicho niedziałające kopie są gorsze niż ich brak)."""
    try:
        backup.daily()
        _state["error"] = ""
    except backup.BackupError as e:
        _state["error"] = str(e)
    except Exception as e:   # nie może zatrzymać wątku kopii ani synchronizacji
        _state["error"] = f"{type(e).__name__}: {e}"


def start() -> None:
    def loop() -> None:
        while True:
            daily()
            threading.Event().wait(CHECK_SECONDS)
    threading.Thread(target=loop, daemon=True).start()


def status() -> dict:
    git = backup.available()
    return {"error": _state["error"], "enabled": backup.enabled(), "git": git, "folder": str(backup.repo()),
            "backups": [{"name": b.commit, "created": b.created.isoformat(timespec="minutes"), "label": b.label}
                        for b in (backup.list_backups(LIST_LIMIT) if git else [])]}


def create() -> dict:
    created = backup.create()
    _state["error"] = ""
    return {**status(), "created": created.name if created else None}


def preview(name: str) -> dict:
    """Co zmieni przywrócenie: całość i każda kampania osobno."""
    changes = backup.differences(backup.find(name))
    return {"name": name, "all": changes["all"],
            "campaigns": [{"key": key, "files": files} for key, files in changes["campaigns"].items()]}


def restore(name: str, campaign: str | None) -> dict:
    found = backup.find(name)
    with sync_api.engine().locked():
        files, before = backup.restore(found, campaign)
    return {"files": files, "before": before.name if before else None}
