"""Mapy kampanii: obraz mapy, pozycja drużyny (z przebytą trasą) i punkty z opisem i przypiętymi hasłami słownika.

Pliki w `kampanie/<Kampania>/mapy/<id>/` (dane kampanii - synchronizacja w storage/campaign_sync):
- `mapa.md` - nagłówek TOML między `+++` (nazwa, obraz, drużyna, trasa), bez treści,
- `punkty/<id>.md` - punkt: nazwa, x, y, przypięte hasła; treść = opis w Markdownie,
- `<6 hex>-<nazwa>.<rozszerzenie>` - obraz mapy (losowy przedrostek: dwa komputery nie nadpiszą sobie pliku).
Każdy punkt to osobny plik, więc dodawanie punktów na dwóch komputerach nie daje konfliktów. Zapisy sprawdzają
wersję (MD5) wczytaną przez edytor - jak plany sesji. Współrzędne to ułamki szerokości i wysokości obrazu (0–1).
Mapę z PDF-a zamienia na PNG `pdftoppm` (poppler) - wybrana strona, do `PDF_DPI`, dłuższy bok najwyżej `PDF_MAX_SIDE`.
Tylko stdlib.
"""
import os
import re
import secrets
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from .session_plans import (IMAGE_EXTENSIONS, IMAGE_NAME_RE, PlanError, VersionConflict, _write, read_document,
                            version_of, write_document)

MAPS_DIR = "mapy"
MAP_FILE = "mapa.md"
PINS_DIR = "punkty"
ID_RE = re.compile(r"^[0-9a-f]{6,16}$")
KEY_RE = re.compile(r"^[^\\/:*?\"<>|\s.][^\\/:*?\"<>|\s]*$")
TRAIL_LIMIT = 300            # tyle ostatnich pozycji drużyny pamięta trasa
NAME_LIMIT = 120


PDF_DPI = 200                # rozdzielczość mapy z PDF-a (wystarczy do powiększania)
PDF_MAX_SIDE = 6000          # px dłuższego boku - plakat A0 przy 200 dpi miałby ~9400 px i setki MB w pamięci okna
PDF_TIMEOUT = 180
POPPLER_HINT = ("Mapy z PDF-a zamienia na obraz program pdftoppm z pakietu poppler-utils - zainstaluj go "
                "(Fedora: sudo dnf install poppler-utils) albo wgraj mapę jako JPG lub PNG.")


class MapError(PlanError):
    pass


class PdfPageNeeded(MapError):
    """PDF ma kilka stron - okno pyta, której użyć."""

    def __init__(self, pages: int):
        super().__init__(f"PDF ma {pages} stron(y) - wybierz stronę z mapą.")
        self.pages = pages


@dataclass
class Pin:
    id: str
    name: str
    x: float
    y: float
    entries: list[str] = field(default_factory=list)
    body: str = ""
    version: str = ""

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "x": self.x, "y": self.y, "entries": list(self.entries),
                "body": self.body, "version": self.version}


@dataclass
class CampaignMap:
    key: str
    id: str
    name: str
    image: str = ""
    party: tuple[float, float] | None = None
    trail: list[tuple[float, float]] = field(default_factory=list)
    version: str = ""
    pins: list[Pin] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {"key": self.key, "id": self.id, "name": self.name, "image": self.image,
                "party": list(self.party) if self.party else None, "trail": [list(p) for p in self.trail],
                "version": self.version, "pins": [p.to_dict() for p in self.pins]}


# --- ścieżki ---

def _check(key: str, map_id: str | None = None, pin_id: str | None = None) -> None:
    if not KEY_RE.match(key or ""):
        raise MapError(f"Zła nazwa kampanii: {key}")
    for value in (map_id, pin_id):
        if value is not None and not ID_RE.match(value or ""):
            raise MapError(f"Zły identyfikator: {value}")


def maps_root(key: str) -> Path:
    from . import session as _session
    _check(key)
    return Path(_session.TXT_DIR) / "kampanie" / key / MAPS_DIR


def map_dir(key: str, map_id: str) -> Path:
    _check(key, map_id)
    return maps_root(key) / map_id


def _map_path(key: str, map_id: str) -> Path:
    return map_dir(key, map_id) / MAP_FILE


def _pin_path(key: str, map_id: str, pin_id: str) -> Path:
    _check(key, map_id, pin_id)
    return map_dir(key, map_id) / PINS_DIR / f"{pin_id}.md"


# --- odczyt ---

def _coord(value) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.5
    return min(1.0, max(0.0, round(number, 5)))


def _point(value) -> tuple[float, float] | None:
    if isinstance(value, (list, tuple)) and len(value) == 2:
        return _coord(value[0]), _coord(value[1])
    return None


def _clean_name(name, default: str) -> str:
    text = " ".join(str(name or "").split())[:NAME_LIMIT]
    return text or default


def _clean_entries(entries) -> list[str]:
    seen, result = set(), []
    for entry in entries or []:
        text = " ".join(str(entry).split())
        if text and text.casefold() not in seen:
            seen.add(text.casefold())
            result.append(text)
    return result


def _read_pin(path: Path) -> Pin:
    meta, body = read_document(path.read_text(encoding="utf-8"))
    return Pin(id=path.stem, name=_clean_name(meta.get("nazwa"), "Punkt"), x=_coord(meta.get("x")),
               y=_coord(meta.get("y")), entries=_clean_entries(meta.get("hasla")), body=body,
               version=version_of(path))


def exists(key: str, map_id: str) -> bool:
    try:
        return _map_path(key, map_id).is_file()
    except MapError:
        return False


def load(key: str, map_id: str) -> CampaignMap:
    path = _map_path(key, map_id)
    if not path.is_file():
        raise MapError(f"Nie ma mapy {map_id} w kampanii {key}.")
    meta, _body = read_document(path.read_text(encoding="utf-8"))
    image = str(meta.get("obraz", ""))
    trail = [p for p in (_point(v) for v in meta.get("trasa", []) if isinstance(meta.get("trasa"), list)) if p]
    pins_dir = path.parent / PINS_DIR
    pins = sorted((_read_pin(p) for p in pins_dir.glob("*.md") if ID_RE.match(p.stem)),
                  key=lambda p: p.name.casefold()) if pins_dir.is_dir() else []
    return CampaignMap(key=key, id=map_id, name=_clean_name(meta.get("nazwa"), "Mapa"),
                       image=image if IMAGE_NAME_RE.match(image) else "", party=_point(meta.get("druzyna")),
                       trail=trail, version=version_of(path), pins=pins)


def list_maps(key: str) -> list[CampaignMap]:
    """Mapy kampanii (bez punktów - te wczytuje `load`), alfabetycznie."""
    root = maps_root(key)
    if not root.is_dir():
        return []
    result = []
    for folder in root.iterdir():
        if folder.is_dir() and ID_RE.match(folder.name) and (folder / MAP_FILE).is_file():
            meta, _ = read_document((folder / MAP_FILE).read_text(encoding="utf-8"))
            result.append(CampaignMap(key=key, id=folder.name, name=_clean_name(meta.get("nazwa"), "Mapa")))
    return sorted(result, key=lambda m: m.name.casefold())


# --- zapis ---

def _map_text(m: CampaignMap) -> str:
    meta = {"nazwa": m.name}
    if m.image:
        meta["obraz"] = m.image
    if m.party:
        meta["druzyna"] = [str(m.party[0]), str(m.party[1])]
    if m.trail:
        meta["trasa"] = [[str(x), str(y)] for x, y in m.trail]
    return write_document(meta, "")


def create(key: str, name: str) -> CampaignMap:
    map_id = secrets.token_hex(4)
    m = CampaignMap(key=key, id=map_id, name=_clean_name(name, "Mapa"))
    m.version = _write(_map_path(key, map_id), _map_text(m), None)
    return m


_UNSET = object()


def save(key: str, map_id: str, expected: str, *, name=None, party=_UNSET, trail=None) -> CampaignMap:
    """Zmienia nazwę, pozycję drużyny (None = usuń znacznik) albo trasę; zwraca mapę po zapisie."""
    m = load(key, map_id)
    if name is not None:
        m.name = _clean_name(name, m.name)
    if party is not _UNSET:
        m.party = _point(party)
    if trail is not None:
        m.trail = [p for p in (_point(v) for v in trail) if p][-TRAIL_LIMIT:]
    m.version = _write(_map_path(key, map_id), _map_text(m), expected)
    return m


def image_file(key: str, map_id: str, filename: str) -> Path:
    if not IMAGE_NAME_RE.match(filename or ""):
        raise MapError(f"Zła nazwa obrazu: {filename}")
    return map_dir(key, map_id) / filename


def _poppler(args: list[str], what: str) -> subprocess.CompletedProcess:
    try:
        proc = subprocess.run(args, capture_output=True, timeout=PDF_TIMEOUT)
    except FileNotFoundError:
        raise MapError(POPPLER_HINT) from None
    except subprocess.TimeoutExpired:
        raise MapError(f"{what}: trwało to zbyt długo.") from None
    if proc.returncode != 0:
        lines = [line for line in proc.stderr.decode("utf-8", "replace").splitlines() if line.strip()]
        raise MapError(f"{what}: {lines[-1] if lines else f'kod {proc.returncode}'}")
    return proc


def pdf_page_sizes(path: str) -> list[tuple[float, float]]:
    """Rozmiary stron PDF-a w punktach (1/72 cala), z `pdfinfo`."""
    out = _poppler(["pdfinfo", "-f", "1", "-l", "100000", path], "Nie można odczytać PDF-a").stdout.decode("utf-8", "replace")
    sizes = [(float(w), float(h)) for w, h in re.findall(r"^Page\s+\d+\s+size:\s+([\d.]+)\s+x\s+([\d.]+)", out, re.M)]
    if not sizes:
        raise MapError("Nie można odczytać PDF-a: brak stron.")
    return sizes


def pdf_to_png(content: bytes, page: int | None = None) -> tuple[bytes, int]:
    """Strona PDF-a jako PNG; zwraca (obraz, liczba stron). Kilka stron bez `page` = PdfPageNeeded."""
    with tempfile.TemporaryDirectory(prefix="rpg-mapa-") as folder:
        source = os.path.join(folder, "mapa.pdf")
        with open(source, "wb") as f:
            f.write(content)
        sizes = pdf_page_sizes(source)
        if page is None:
            if len(sizes) > 1:
                raise PdfPageNeeded(len(sizes))
            page = 1
        if not 1 <= page <= len(sizes):
            raise MapError(f"Nie ma strony {page} - PDF ma ich {len(sizes)}.")
        longest = max(sizes[page - 1]) / 72                       # cale
        dpi = max(36, min(PDF_DPI, int(PDF_MAX_SIDE / longest))) if longest else PDF_DPI
        _poppler(["pdftoppm", "-png", "-r", str(dpi), "-f", str(page), "-l", str(page), "-singlefile", source,
                  os.path.join(folder, "strona")], "Nie udało się zamienić PDF-a na obraz")
        with open(os.path.join(folder, "strona.png"), "rb") as f:
            return f.read(), len(sizes)


def set_image(key: str, map_id: str, original: str, content: bytes, page: int | None = None) -> CampaignMap:
    """Nowy obraz mapy (PDF: wybrana strona jako PNG); poprzedni plik jest usuwany. Punkty zostają."""
    m = load(key, map_id)
    stem, ext = os.path.splitext(os.path.basename(str(original)))
    ext = ext.lower()
    if ext == ".pdf":
        content, pages = pdf_to_png(content, page)
        stem, ext = (f"{stem}_strona_{page}" if pages > 1 else stem), ".png"
    if ext not in IMAGE_EXTENSIONS:
        raise MapError(f"Nieobsługiwany format mapy ({ext or 'brak rozszerzenia'}) - użyj JPG, PNG, WebP, GIF albo PDF.")
    clean = re.sub(r"[^\w-]+", "_", stem.casefold()).strip("_")[:60]
    filename = f"{secrets.token_hex(3)}-{clean}{ext}"
    path = image_file(key, map_id, filename)
    tmp = path.with_name(f".{filename}.part")
    tmp.write_bytes(content)
    os.replace(tmp, path)
    old, m.image = m.image, filename
    m.version = _write(_map_path(key, map_id), _map_text(m), None)
    if old and old != filename:
        image_file(key, map_id, old).unlink(missing_ok=True)
    return m


def delete(key: str, map_id: str) -> None:
    folder = map_dir(key, map_id)
    if not (folder / MAP_FILE).is_file():
        raise MapError(f"Nie ma mapy {map_id} w kampanii {key}.")
    shutil.rmtree(folder)


# --- punkty ---

def _pin_text(pin: Pin) -> str:
    meta = {"nazwa": pin.name, "x": str(pin.x), "y": str(pin.y)}
    if pin.entries:
        meta["hasla"] = pin.entries
    return write_document(meta, pin.body)


def add_pin(key: str, map_id: str, name: str, x, y, entries=None, body: str = "") -> Pin:
    if not exists(key, map_id):
        raise MapError(f"Nie ma mapy {map_id} w kampanii {key}.")
    pin = Pin(id=secrets.token_hex(4), name=_clean_name(name, "Punkt"), x=_coord(x), y=_coord(y),
              entries=_clean_entries(entries), body=str(body or "").strip())
    pin.version = _write(_pin_path(key, map_id, pin.id), _pin_text(pin), None)
    return pin


def save_pin(key: str, map_id: str, pin_id: str, expected: str, *, name=None, x=None, y=None, entries=None,
             body=None) -> Pin:
    path = _pin_path(key, map_id, pin_id)
    if not path.is_file():
        raise MapError("Tego punktu już nie ma (usunięty na innym komputerze?).")
    pin = _read_pin(path)
    if name is not None:
        pin.name = _clean_name(name, pin.name)
    if x is not None:
        pin.x = _coord(x)
    if y is not None:
        pin.y = _coord(y)
    if entries is not None:
        pin.entries = _clean_entries(entries)
    if body is not None:
        pin.body = str(body).strip()
    pin.version = _write(path, _pin_text(pin), expected)
    return pin


def delete_pin(key: str, map_id: str, pin_id: str) -> None:
    _pin_path(key, map_id, pin_id).unlink(missing_ok=True)


def pins_with_entry(key: str, entry: str) -> list[tuple[CampaignMap, Pin]]:
    """Punkty wszystkich map kampanii z przypiętym hasłem (np. „na mapie” na stronie hasła)."""
    wanted = entry.strip().casefold()
    found = []
    for summary in list_maps(key):
        m = load(key, summary.id)
        found += [(m, p) for p in m.pins if any(e.casefold() == wanted for e in p.entries)]
    return found
