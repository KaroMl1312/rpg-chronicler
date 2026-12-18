"""Zakładki PDF w oknie: folder PDF-ów kampanii, szukanie PDF-ów, otwieranie na stronie, zakładki kampanii."""
import os

from .. import pdf_bookmarks, session_plans, settings
from ..pdf_bookmarks import bookmark_list

SECTION = "pdf_foldery"   # lokalne ustawienia: [pdf_foldery] Kampania = "/ścieżka"


def default_folder() -> str:
    return settings.load().get("pdf.folder") or pdf_bookmarks.default_folder()


def campaign_folder(key: str) -> str:
    """Folder PDF-ów kampanii na tym komputerze (pusty = ogólny z ustawień)."""
    return settings.load().get(f"{SECTION}.{key}", "") if key else ""


def folder(key: str = "") -> str:
    return campaign_folder(key) or default_folder()


def set_folder(key: str, path: str) -> dict:
    """Folder PDF-ów kampanii; pusty = ogólny folder z ustawień."""
    if not key:
        raise ValueError("Brak kampanii")
    path = str(path).strip()
    if path and not os.path.isdir(os.path.expanduser(path)):
        raise ValueError(f"Nie ma folderu {path}")
    settings.update({f"{SECTION}.{key}": path or None})
    return campaign(key)


def view(bookmarks, key: str = "") -> list[dict]:
    """Zakładki dla okna: z napisem i znacznikiem, czy plik jest na tym komputerze."""
    where = folder(key)
    return [{**b.to_dict(), "text": pdf_bookmarks.label_of(b), "missing": pdf_bookmarks.resolve(b.file, where) is None}
            for b in bookmarks]


def clean(items, key: str = "") -> list:
    """Zakładki z okna: ścieżki z folderu PDF-ów kampanii zapisane względnie."""
    where = folder(key)
    bookmarks = bookmark_list(items)
    for b in bookmarks:
        b.file = pdf_bookmarks.relative_to_folder(b.file, where)
    return bookmarks


def search_files(query: str, key: str = "") -> dict:
    return {"files": pdf_bookmarks.find_files(folder(key), query), "folder": folder(key)}


def browse(path: str, key: str = "") -> dict:
    return pdf_bookmarks.browse(path or folder(key))


def open_pdf(file: str, page, key: str = "") -> dict:
    from .server import open_with_system   # program systemowy, gdy nie ma Okulara ani innej znanej przeglądarki
    return pdf_bookmarks.open_bookmark(file, page, folder(key), fallback=open_with_system)


def campaign(key: str) -> dict:
    bookmarks, version = pdf_bookmarks.load_campaign(key)
    return {"bookmarks": view(bookmarks, key), "version": version, "folder": folder(key),
            "own_folder": campaign_folder(key), "default_folder": default_folder()}


def save_campaign(key: str, items, version: str) -> dict:
    try:
        new_version = pdf_bookmarks.save_campaign(key, clean(items, key), version)
    except session_plans.VersionConflict as e:
        return {"conflict": True, "message": str(e), **campaign(key)}
    return {**campaign(key), "version": new_version}


def plan_bookmarks(name: str) -> list[dict]:
    """Zakładki kampanii planu (tryb sesji: przycisk „📖 PDF”)."""
    key = session_plans.campaign_key(name) or ""
    return view(pdf_bookmarks.load_campaign(key)[0], key) if key else []
