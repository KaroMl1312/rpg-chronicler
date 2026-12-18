"""Zakładki PDF: strony podręcznika albo przygody przy scenach planu i w kampanii, otwierane w przeglądarce PDF.

Program nie kopiuje PDF-ów (podręczniki mają setki MB, a dane kampanii idą na Drive) - zakładka to
(etykieta, plik, strona). Plik to ścieżka względna od folderu PDF-ów kampanii (lokalne ustawienie
`pdf_foldery.<Kampania>` - ścieżki różnią się między komputerami), a bez niego od ogólnego `pdf.folder` (domyślnie
XDG_DOCUMENTS_DIR → ~/Dokumenty), albo bezwzględna.
    scena planu:  `pdf = [[etykieta, plik, strona], …]` w pliku sceny (session_plans)
    kampania:     kampanie/<Kampania>/pdf.toml  `zakladki = [[etykieta, plik, strona], …]`
Otwieranie: Okular (`--unique`: jedno okno na wszystkie PDF-y - mniej pamięci na Surface), Evince, SumatraPDF
(Windows), a bez nich program systemowy - wtedy bez przejścia na stronę. Tylko stdlib.
"""
import os
import shutil
import subprocess
import tomllib
from dataclasses import dataclass
from pathlib import Path

from . import music
from . import session as _session
from .config import IS_WINDOWS
from .session_plans import VersionConflict, version_of
from .session_plans import _write as write_checked

EXTENSIONS = {".pdf"}
MAX_PAGE = 100000

# program, argumenty ({page} = numer strony od 1, {file} = ścieżka)
VIEWERS = (
    ("okular", ["--unique", "-p", "{page}", "{file}"]),
    ("evince", ["-i", "{page}", "{file}"]),
    ("SumatraPDF", ["-reuse-instance", "-page", "{page}", "{file}"]),
)

class PdfError(ValueError):
    pass


@dataclass
class Bookmark:
    label: str
    file: str
    page: int = 1

    def to_dict(self) -> dict:
        return {"label": self.label, "file": self.file, "page": self.page}

    def as_toml(self) -> list:
        return [self.label, self.file, self.page]


def _page(value) -> int:
    try:
        page = int(str(value).strip() or 1)
    except ValueError:
        return 1
    return min(max(page, 1), MAX_PAGE)


def bookmark_list(items) -> list[Bookmark]:
    """Zakładki z pliku ([etykieta, plik, strona]) albo z okna ({label, file, page}); bez pliku odpadają."""
    result = []
    for item in items if isinstance(items, list) else []:
        if isinstance(item, Bookmark):
            label, file, page = item.label, item.file, item.page
        elif isinstance(item, dict):
            label, file, page = item.get("label", ""), item.get("file", ""), item.get("page", 1)
        elif isinstance(item, (list, tuple)) and len(item) in (2, 3):
            label, file, page = (*item, 1) if len(item) == 2 else item
        else:
            continue
        file = str(file).strip()
        if file:
            result.append(Bookmark(str(label).strip(), file, _page(page)))
    return result


def label_of(bookmark: Bookmark) -> str:
    """Napis zakładki: etykieta albo nazwa pliku bez rozszerzenia, z numerem strony."""
    name = bookmark.label or os.path.splitext(os.path.basename(bookmark.file))[0]
    return f"{name}, s. {bookmark.page}"


# --- pliki ---

def default_folder() -> str:
    return music.xdg_user_dir("XDG_DOCUMENTS_DIR", "Documents")


def resolve(file: str, folder: str) -> Path | None:
    """Ścieżka PDF-a (bezwzględna albo względem folderu PDF-ów); None = pliku nie ma na tym komputerze."""
    path = Path(os.path.expanduser(str(file).strip()))
    if not path.is_absolute():
        path = Path(os.path.expanduser(folder)) / path
    return path if path.is_file() else None


def find_files(folder: str, query: str, limit: int = 60) -> list[str]:
    """PDF-y z folderu PDF-ów, których ścieżka zawiera wszystkie słowa frazy (ścieżki względne)."""
    root = Path(os.path.expanduser(folder))
    if not root.is_dir():
        raise PdfError(f"Nie ma folderu {root} - ustaw folder PDF-ów w ustawieniach.")
    return music.scan_files(root, query, EXTENSIONS, limit)


def browse(path: str) -> dict:
    """Podfoldery do okienka wyboru folderu PDF-ów (bez ukrytych) i liczba PDF-ów w samym folderze.
    Folderu nie ma (np. domyślne Dokumenty na nowym komputerze) - najbliższy istniejący folder nadrzędny."""
    folder = Path(os.path.expanduser(path or "~")).absolute()
    while not folder.is_dir() and folder.parent != folder:
        folder = folder.parent
    dirs, pdfs = [], 0
    try:
        for entry in os.scandir(folder):
            if entry.name.startswith("."):
                continue
            try:
                if entry.is_dir():
                    dirs.append(entry.name)
                elif os.path.splitext(entry.name)[1].lower() in EXTENSIONS:
                    pdfs += 1
            except OSError:
                continue
    except OSError as e:
        raise PdfError(f"Nie można odczytać folderu {folder}: {e.strerror or e}") from None
    return {"path": str(folder), "parent": str(folder.parent) if folder.parent != folder else "",
            "dirs": sorted(dirs, key=str.casefold), "pdfs": pdfs}


def relative_to_folder(path: str, folder: str) -> str:
    """Ścieżka wpisana ręcznie: wewnątrz folderu PDF-ów zapisywana względnie (działa na innych komputerach)."""
    try:
        return Path(os.path.expanduser(path)).resolve().relative_to(Path(os.path.expanduser(folder)).resolve()).as_posix()
    except (ValueError, OSError):
        return path


# --- otwieranie ---

def _windows_candidates(program: str) -> list[str]:
    if not IS_WINDOWS:
        return []
    bases = [os.environ.get("LOCALAPPDATA", ""), os.environ.get("ProgramFiles", ""), os.environ.get("ProgramFiles(x86)", "")]
    return [os.path.join(b, program, f"{program}.exe") for b in bases if b]


def viewer(available=shutil.which) -> tuple[str, list[str]] | None:
    """Pierwsza zainstalowana przeglądarka PDF, która umie otworzyć stronę: (ścieżka programu, szablon argumentów)."""
    for program, args in VIEWERS:
        found = available(program) or next((c for c in _windows_candidates(program) if os.path.isfile(c)), None)
        if found:
            return found, args
    return None


def command(program: str, args: list[str], path: Path, page: int) -> list[str]:
    return [program, *(a.format(page=page, file=str(path)) for a in args)]


def open_bookmark(file: str, page: int, folder: str, *, available=shutil.which, popen=subprocess.Popen,
                  fallback=None) -> dict:
    """Otwiera PDF na stronie. `fallback(path)` - program systemowy, gdy żadna znana przeglądarka nie jest
    zainstalowana (wtedy bez przejścia na stronę)."""
    path = resolve(file, folder)
    if path is None:
        raise PdfError(f"Nie ma pliku {file} na tym komputerze (folder PDF-ów: {folder}).")
    found = viewer(available)
    if found is None:
        if fallback is None:
            raise PdfError("Nie znaleziono przeglądarki PDF (Okular, Evince, SumatraPDF).")
        fallback(str(path))
        return {"program": "", "page": False}
    program, args = found
    options = {"stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if not IS_WINDOWS:
        options["start_new_session"] = True     # przeglądarka zostaje po zamknięciu okna programu
    popen(command(program, args, path, _page(page)), **options)
    return {"program": os.path.splitext(os.path.basename(program))[0], "page": True}


# --- zakładki kampanii ---

def campaign_path(key: str) -> Path:
    return Path(_session.TXT_DIR) / "kampanie" / key / "pdf.toml"


def load_campaign(key: str) -> tuple[list[Bookmark], str]:
    """Zakładki kampanii i wersja pliku (uszkodzony plik = brak zakładek)."""
    path = campaign_path(key)
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, tomllib.TOMLDecodeError):
        return [], version_of(path)
    return bookmark_list(data.get("zakladki", [])), version_of(path)


def _q(text) -> str:
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def save_campaign(key: str, bookmarks: list[Bookmark], expected: str) -> str:
    """Zapis z wersją (synchronizacja mogła podmienić plik); pusta lista = plik usunięty."""
    path = campaign_path(key)
    if not bookmarks:
        if version_of(path) != expected:
            raise VersionConflict("Zakładki PDF kampanii zmieniły się w międzyczasie (np. na innym komputerze).")
        path.unlink(missing_ok=True)
        return ""
    lines = ["zakladki = ["] + [f"    [{_q(b.label)}, {_q(b.file)}, {b.page}]," for b in bookmarks] + ["]", ""]
    return write_checked(path, "\n".join(lines), expected)
