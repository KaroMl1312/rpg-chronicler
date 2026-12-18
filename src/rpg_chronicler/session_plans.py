"""Plany sesji: przygotowanie MG przed sesją (cel, notatki, sceny z przypiętymi hasłami kampanii).

Pliki w folderze transkrypcji (synchronizowane dwukierunkowo, storage/campaign_sync):
    kampanie/<Kampania>/sesje/<Kampania_RRMMDD>/plan.md         tytuł, kolejność scen, notatki ogólne
    kampanie/<Kampania>/sesje/<Kampania_RRMMDD>/sceny/<id>.md   jedna scena: tytuł, przypięte hasła, muzyka, PDF-y, treść
    kampanie/<Kampania>/sesje/<Kampania_RRMMDD>/obrazy/<plik>   obrazki scen (mapy, listy, ilustracje dla graczy)
    kampanie/<Kampania>/sesje/<Kampania_RRMMDD>/notatki.md      notatki robocze MG pisane w trakcie sesji
    kampanie/<Kampania>/sesje/<Kampania_RRMMDD>/walka.json      stan okna walki (combat.py)
Każda scena w osobnym pliku, a nowa scena nie zmienia plan.md (kolejność = lista z plan.md, potem sceny spoza niej
wg daty utworzenia) - dodanie sceny na jednym komputerze i edycja innej na drugim nie dają konfliktu.
Nagłówek pliku to TOML między liniami `+++`. Zapis sprawdza wersję (MD5) pliku, który edytor wczytał - synchronizacja
w tle mogła go w międzyczasie podmienić. Nazwa planu = nazwa przyszłej sesji, więc plan łączy się z nagraniem
i trafia do AI przy kronice (`prompt_text`). Tylko stdlib.
"""
import datetime
import hashlib
import os
import re
import secrets
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from . import session as _session
from .campaigns import campaign_key, session_date

FRONT = "+++"
PROMPT_LIMIT = 8000          # znaków planu w prompcie kroniki
NOTES_LIMIT = 6000           # znaków notatek z sesji w prompcie kroniki
PRIVATE_MARK = "!"           # linia notatek zaczynająca się od „!” zostaje tylko dla MG (nie idzie do AI)
SCENE_ID_RE = re.compile(r"^[a-z0-9-]{3,40}$")
IMAGE_EXTENSIONS = (".jpg", ".jpeg", ".png", ".webp", ".gif")
IMAGE_NAME_RE = re.compile(r"^[0-9a-f]{6}-[\w-]{0,60}\.(jpg|jpeg|png|webp|gif)$")


class PlanError(ValueError):
    pass


class VersionConflict(PlanError):
    """Plik zmienił się od wczytania (np. synchronizacja z innego komputera)."""


# --- format pliku ---

def _toml_value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, (list, tuple)):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    text = str(value).replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n").replace("\t", "\\t")
    return f'"{text}"'


def write_document(meta: dict, body: str) -> str:
    lines = [FRONT] + [f"{key} = {_toml_value(value)}" for key, value in meta.items()] + [FRONT]
    return "\n".join(lines) + "\n" + body.strip("\n") + ("\n" if body.strip() else "")


def read_document(text: str) -> tuple[dict, str]:
    if text.startswith(FRONT + "\n"):
        end = text.find("\n" + FRONT, len(FRONT))
        if end != -1:
            try:
                meta = tomllib.loads(text[len(FRONT) + 1:end])
            except tomllib.TOMLDecodeError:
                meta = {}
            return meta, text[end + len(FRONT) + 2:].strip("\n")
    return {}, text


def version_of(path: Path) -> str:
    try:
        return hashlib.md5(path.read_bytes()).hexdigest()
    except FileNotFoundError:
        return ""


def _write(path: Path, text: str, expected: str | None) -> str:
    """Zapis atomowy; `expected` = wersja wczytana przez edytor (None = bez sprawdzania)."""
    if expected is not None and version_of(path) != expected:
        raise VersionConflict(f"Plik {path.name} zmienił się w międzyczasie (np. synchronizacja z innego komputera).")
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.part")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    os.replace(tmp, path)
    return version_of(path)


# --- model ---

@dataclass
class Scene:
    id: str
    title: str = ""
    body: str = ""
    entries: list[str] = field(default_factory=list)   # przypięte hasła kampanii (BN-i, miejsca, przeciwnicy…)
    played: bool = False
    created: str = ""
    music: str = ""            # identyfikator playlisty kampanii (music.py) włączanej w tej scenie
    tracks: list[tuple[str, str]] = field(default_factory=list)   # własne utwory sceny (tytuł, link/plik) - przed playlistą
    images: list[str] = field(default_factory=list)   # pliki w obrazy/ planu
    pdfs: list = field(default_factory=list)          # zakładki PDF (pdf_bookmarks.Bookmark): podręcznik, przygoda
    version: str = ""

    def to_dict(self) -> dict:
        return {"id": self.id, "title": self.title, "body": self.body, "entries": self.entries,
                "played": self.played, "music": self.music, "images": self.images,
                "tracks": [{"title": t, "source": s} for t, s in self.tracks],
                "pdfs": [b.to_dict() for b in self.pdfs], "version": self.version}


@dataclass
class Plan:
    name: str
    title: str = ""
    body: str = ""
    order: list[str] = field(default_factory=list)
    scenes: list[Scene] = field(default_factory=list)
    version: str = ""
    notes: str = ""              # notatki robocze z trybu sesji (osobny plik)
    notes_version: str = ""

    @property
    def campaign(self) -> str:
        return campaign_key(self.name) or ""

    def to_dict(self) -> dict:
        return {"name": self.name, "campaign": self.campaign, "title": self.title, "body": self.body,
                "version": self.version, "scenes": [s.to_dict() for s in self.scenes],
                "notes": self.notes, "notes_version": self.notes_version}


def plans_root() -> Path:
    return Path(_session.TXT_DIR) / "kampanie"


def plan_dir(name: str) -> Path:
    key = campaign_key(name)
    if not key:
        raise PlanError(f"Nazwa {name} nie ma kampanii (Kampania_RRMMDD).")
    return plans_root() / key / "sesje" / name


def _check_name(name: str) -> None:
    if not re.match(r"^[^\\/:*?\"<>|\s.][^\\/:*?\"<>|\s]*$", name or "") or session_date(name) is None:
        raise PlanError(f"Nazwa planu {name} musi wyglądać jak nazwa sesji: Kampania_RRMMDD.")


def exists(name: str) -> bool:
    try:
        return (plan_dir(name) / "plan.md").is_file()
    except PlanError:
        return False


def list_plans(campaign: str | None = None) -> list[str]:
    """Nazwy sesji z planem (od najnowszej daty)."""
    root = plans_root()
    keys = [campaign] if campaign else ([p.name for p in root.iterdir() if p.is_dir()] if root.is_dir() else [])
    names = [d.name for key in keys for d in (root / key / "sesje").glob("*") if (d / "plan.md").is_file()]
    return sorted(names, key=lambda n: (session_date(n) or datetime.date.min, n), reverse=True)


def track_list(items) -> list[tuple[str, str]]:
    """Utwory sceny z pliku albo z okna: "źródło", ["tytuł", "źródło"] lub {"title", "source"} → (tytuł, źródło)."""
    result = []
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict):
            title, source = item.get("title", ""), item.get("source", "")
        elif isinstance(item, (list, tuple)) and len(item) == 2:
            title, source = item
        else:
            title, source = "", item
        if str(source).strip():
            result.append((str(title).strip(), str(source).strip()))
    return result


def _read_scene(path: Path) -> Scene:
    from .pdf_bookmarks import bookmark_list   # pdf_bookmarks importuje ten moduł
    meta, body = read_document(path.read_text(encoding="utf-8"))
    def strings(key: str) -> list[str]:
        value = meta.get(key, [])
        return [str(v) for v in value if str(v).strip()] if isinstance(value, list) else []
    return Scene(id=path.stem, title=str(meta.get("tytul", "")), body=body, entries=strings("hasla"),
                 played=bool(meta.get("rozegrana", False)), created=str(meta.get("utworzono", "")),
                 music=str(meta.get("muzyka", "")), tracks=track_list(meta.get("utwory", [])),
                 images=[i for i in strings("obrazy") if IMAGE_NAME_RE.match(i)],
                 pdfs=bookmark_list(meta.get("pdf", [])), version=version_of(path))


def load(name: str) -> Plan:
    folder = plan_dir(name)
    path = folder / "plan.md"
    if not path.is_file():
        raise PlanError(f"Nie ma planu sesji {name}.")
    meta, body = read_document(path.read_text(encoding="utf-8"))
    order = [str(i) for i in meta.get("sceny", []) if isinstance(i, str)] if isinstance(meta.get("sceny"), list) else []
    scenes = {p.stem: _read_scene(p) for p in sorted((folder / "sceny").glob("*.md")) if SCENE_ID_RE.match(p.stem)}
    ordered = [scenes.pop(i) for i in order if i in scenes]
    ordered += sorted(scenes.values(), key=lambda s: (s.created, s.id))   # nowe sceny (także z innego komputera)
    notes = folder / "notatki.md"
    return Plan(name=name, title=str(meta.get("tytul", "")), body=body, order=order, scenes=ordered,
                version=version_of(path), notes=notes.read_text(encoding="utf-8") if notes.is_file() else "",
                notes_version=version_of(notes))


def create(name: str, title: str = "") -> Plan:
    _check_name(name)
    if exists(name):
        raise PlanError(f"Plan sesji {name} już istnieje.")
    _write(plan_dir(name) / "plan.md", write_document({"tytul": title.strip(), "sceny": []}, ""), None)
    return load(name)


def save_plan(name: str, title: str, body: str, expected: str, order: list[str] | None = None) -> str:
    """Tytuł, notatki i (opcjonalnie) kolejność scen - jeden plik, więc jeden zapis."""
    plan = load(name)
    known = [s.id for s in plan.scenes]
    if order is not None:
        known = [i for i in order if i in known] + [i for i in known if i not in order]
    meta = {"tytul": title.strip(), "sceny": known}
    return _write(plan_dir(name) / "plan.md", write_document(meta, body), expected)


def reorder(name: str, scene_ids: list[str], expected: str) -> str:
    plan = load(name)
    known = {s.id for s in plan.scenes}
    order = [i for i in scene_ids if i in known] + [s.id for s in plan.scenes if s.id not in scene_ids]
    return _write(plan_dir(name) / "plan.md",
                  write_document({"tytul": plan.title, "sceny": order}, plan.body), expected)


def _scene_path(name: str, scene_id: str) -> Path:
    if not SCENE_ID_RE.match(scene_id or ""):
        raise PlanError(f"Zły identyfikator sceny: {scene_id}")
    return plan_dir(name) / "sceny" / f"{scene_id}.md"


def _scene_text(scene: Scene) -> str:
    meta = {"tytul": scene.title.strip(), "hasla": scene.entries, "rozegrana": scene.played, "utworzono": scene.created}
    if scene.music:
        meta["muzyka"] = scene.music
    if scene.tracks:   # sam link bez tytułu zostaje napisem (czytelniej w pliku)
        meta["utwory"] = [[t, s] if t else s for t, s in scene.tracks]
    if scene.images:
        meta["obrazy"] = scene.images
    if scene.pdfs:
        meta["pdf"] = [b.as_toml() for b in scene.pdfs]
    return write_document(meta, scene.body)


def add_scene(name: str, title: str = "") -> Scene:
    if not exists(name):
        raise PlanError(f"Nie ma planu sesji {name}.")
    # zegar Windowsa tyka co kilka-kilkanaście ms - dwie sceny dodane naraz dostałyby ten sam czas i losową kolejność
    now = datetime.datetime.now()
    latest = max((s.created for s in load(name).scenes), default="")
    try:
        if latest and datetime.datetime.fromisoformat(latest) >= now:
            now = datetime.datetime.fromisoformat(latest) + datetime.timedelta(microseconds=1)
    except ValueError:
        pass
    scene = Scene(id=f"{datetime.date.today():%y%m%d}-{secrets.token_hex(3)}", title=title.strip(),
                  created=now.isoformat(timespec="microseconds"))
    scene.version = _write(_scene_path(name, scene.id), _scene_text(scene), None)
    return scene


def save_scene(name: str, scene_id: str, expected: str, *, title=None, body=None, entries=None, played=None,
               music=None, tracks=None, images=None, pdfs=None) -> Scene:
    """Zmienia podane pola sceny; reszta zostaje z pliku."""
    path = _scene_path(name, scene_id)
    if not path.is_file():
        raise PlanError("Tej sceny już nie ma (usunięta, np. na innym komputerze).")
    scene = _read_scene(path)
    if title is not None:
        scene.title = str(title)
    if body is not None:
        scene.body = str(body)
    if entries is not None:
        scene.entries = list(dict.fromkeys(str(e).strip() for e in entries if str(e).strip()))
    if played is not None:
        scene.played = bool(played)
    if music is not None:
        scene.music = str(music).strip()
    if tracks is not None:
        scene.tracks = track_list(list(tracks))
    if pdfs is not None:
        from .pdf_bookmarks import bookmark_list
        scene.pdfs = bookmark_list(list(pdfs))
    removed = []
    if images is not None:
        new = list(dict.fromkeys(str(i) for i in images if IMAGE_NAME_RE.match(str(i))))
        removed = [i for i in scene.images if i not in new]
        scene.images = new
    scene.version = _write(path, _scene_text(scene), expected)
    _remove_unused_images(name, removed)
    return scene


def delete_scene(name: str, scene_id: str) -> None:
    path = _scene_path(name, scene_id)
    images = _read_scene(path).images if path.is_file() else []
    path.unlink(missing_ok=True)
    _remove_unused_images(name, images)


def save_notes(name: str, text: str, expected: str) -> str:
    """Notatki robocze z trybu sesji; puste = plik usunięty."""
    if not exists(name):
        raise PlanError(f"Nie ma planu sesji {name}.")
    path = plan_dir(name) / "notatki.md"
    if not text.strip():
        if version_of(path) != expected:
            raise VersionConflict("Notatki zmieniły się w międzyczasie (np. synchronizacja z innego komputera).")
        path.unlink(missing_ok=True)
        return ""
    return _write(path, text.rstrip() + "\n", expected)


# --- obrazki scen ---

def image_file(name: str, filename: str) -> Path:
    if not IMAGE_NAME_RE.match(filename or ""):
        raise PlanError(f"Zła nazwa obrazka: {filename}")
    return plan_dir(name) / "obrazy" / filename


def add_image(name: str, original: str, content: bytes) -> str:
    """Zapisuje obrazek w obrazy/ planu i zwraca nazwę pliku (scena dopisuje ją do swojej listy)."""
    if not exists(name):
        raise PlanError(f"Nie ma planu sesji {name}.")
    stem, ext = os.path.splitext(os.path.basename(str(original)))
    ext = ext.lower()
    if ext not in IMAGE_EXTENSIONS:
        raise PlanError(f"Nieobsługiwany format obrazka ({ext or 'brak rozszerzenia'}) - użyj JPG, PNG, WebP albo GIF.")
    clean = re.sub(r"[^\w-]+", "_", stem.casefold()).strip("_")[:60]
    filename = f"{secrets.token_hex(3)}-{clean}{ext}"
    path = image_file(name, filename)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{filename}.part")
    tmp.write_bytes(content)
    os.replace(tmp, path)
    return filename


def image_caption(filename: str) -> str:
    """Podpis obrazka z nazwy pliku: „a1b2c3-mapa_lasu.jpg” → „mapa lasu”."""
    return os.path.splitext(filename)[0].partition("-")[2].replace("_", " ").strip()


def _remove_unused_images(name: str, filenames: list[str]) -> None:
    """Usuwa pliki obrazków, których nie używa już żadna scena planu."""
    if not filenames:
        return
    from . import combat   # mapka walki też używa obrazków planu
    used = {i for s in load(name).scenes for i in s.images} | {combat.map_image(name)}
    for filename in filenames:
        if filename not in used:
            image_file(name, filename).unlink(missing_ok=True)


def delete_plan(name: str) -> None:
    folder = plan_dir(name)
    for path in sorted(folder.rglob("*"), reverse=True):
        path.unlink() if path.is_file() else path.rmdir()
    folder.rmdir()


# --- dla AI ---

def prompt_text(name: str, limit: int = PROMPT_LIMIT) -> str:
    """Plan jako tekst do promptu kroniki (pusty, gdy planu nie ma)."""
    if not exists(name):
        return ""
    plan = load(name)
    parts = []
    if plan.title:
        parts.append(f"Tytuł: {plan.title}")
    if plan.body.strip():
        parts.append(plan.body.strip())
    for number, scene in enumerate(plan.scenes, 1):
        head = f"Scena {number}: {scene.title or 'bez tytułu'}"
        if scene.entries:
            head += f" (przypięte: {', '.join(scene.entries)})"
        parts.append(head + (f"\n{scene.body.strip()}" if scene.body.strip() else ""))
    text = "\n\n".join(parts).strip()
    return text if len(text) <= limit else text[:limit].rstrip() + "\n[…]"


def notes_prompt_text(name: str, limit: int = NOTES_LIMIT) -> str:
    """Notatki z trybu sesji do promptu kroniki - bez linii prywatnych („!” na początku)."""
    if not exists(name):
        return ""
    lines = [line.rstrip() for line in load(name).notes.splitlines() if not line.lstrip().startswith(PRIVATE_MARK)]
    text = "\n".join(lines).strip()
    return text if len(text) <= limit else text[:limit].rstrip() + "\n[…]"
