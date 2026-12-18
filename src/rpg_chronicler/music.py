"""Muzyka na sesji: playlisty kampanii i odtwarzacz mpv bez obrazu (sam dźwięk - mało pamięci).

Playlisty (synchronizowane dwukierunkowo, storage/campaign_sync), każda w osobnym pliku:
    kampanie/<Kampania>/muzyka/<id>.toml   nazwa, tagi, zapętlenie, losowo, utwory = [[tytuł, źródło], …]
Źródło to link (mpv otwiera linki obsługiwane przez siebie, w tym YouTube, gdy zainstalowano yt-dlp) albo plik:
ścieżka względna liczy się od folderu muzyki z ustawień (`muzyka.folder`), więc ta sama playlista działa na
komputerach z takim samym układem folderu muzyki.

Odtwarzacz: jeden proces `mpv --idle --no-video`, uruchamiany przy pierwszym odtworzeniu, sterowany przez gniazdo
JSON IPC mpv (Linux: gniazdo uniksowe w XDG_RUNTIME_DIR, Windows: nazwany potok). Zmiana playlisty wycisza
poprzednią płynnie. Program nie zawiera własnego kodu do pobierania z serwisów - tylko przekazuje link mpv.
Tylko stdlib.
"""
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import tomllib
import urllib.parse
from dataclasses import dataclass, field
from pathlib import Path

from . import session as _session
from .config import IS_WINDOWS
from .session_plans import VersionConflict, version_of
from .session_plans import _write as write_checked

ID_RE = re.compile(r"^[a-z0-9-]{3,40}$")
FADE_SECONDS = 1.5
DEFAULT_VOLUME = 60
SEARCH_DEFAULT = "https://duckduckgo.com/?q={}"   # wyszukiwarka linków (ustawienie muzyka.wyszukiwarka)
AUDIO_EXTENSIONS = {".mp3", ".ogg", ".oga", ".opus", ".flac", ".wav", ".m4a", ".aac", ".wma", ".webm", ".mka"}
SCAN_LIMIT = 30000                                  # plików przejrzanych w folderze muzyki przy szukaniu


class MusicError(ValueError):
    pass


# --- playlisty ---

@dataclass
class Playlist:
    id: str
    name: str = ""
    tags: list[str] = field(default_factory=list)
    tracks: list[tuple[str, str]] = field(default_factory=list)   # (tytuł, źródło)
    loop: bool = True
    shuffle: bool = False
    version: str = ""

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "tags": self.tags, "loop": self.loop, "shuffle": self.shuffle,
                "tracks": [{"title": t, "source": s} for t, s in self.tracks], "version": self.version}


def music_dir(key: str) -> Path:
    return Path(_session.TXT_DIR) / "kampanie" / key / "muzyka"


def _path(key: str, playlist_id: str) -> Path:
    if not ID_RE.match(playlist_id or ""):
        raise MusicError(f"Zły identyfikator playlisty: {playlist_id}")
    return music_dir(key) / f"{playlist_id}.toml"


def _q(text) -> str:
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ") + '"'


def _text(p: Playlist) -> str:
    lines = [f"nazwa = {_q(p.name)}", "tagi = [" + ", ".join(_q(t) for t in p.tags) + "]",
             f"zapetlenie = {'true' if p.loop else 'false'}", f"losowo = {'true' if p.shuffle else 'false'}",
             "utwory = ["] + [f"    [{_q(t)}, {_q(s)}]," for t, s in p.tracks] + ["]", ""]
    return "\n".join(lines)


def load(key: str, playlist_id: str) -> Playlist:
    path = _path(key, playlist_id)
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise MusicError("Tej playlisty już nie ma (usunięta, np. na innym komputerze).") from None
    except tomllib.TOMLDecodeError as e:
        raise MusicError(f"Plik playlisty {path.name} jest uszkodzony: {e}") from None
    tracks = [(str(t[0]), str(t[1])) for t in data.get("utwory", []) if isinstance(t, list) and len(t) == 2 and str(t[1]).strip()]
    tags = [str(t) for t in data.get("tagi", []) if str(t).strip()] if isinstance(data.get("tagi"), list) else []
    return Playlist(playlist_id, str(data.get("nazwa", "")), tags, tracks, bool(data.get("zapetlenie", True)),
                    bool(data.get("losowo", False)), version_of(path))


def list_playlists(key: str) -> list[Playlist]:
    folder = music_dir(key)
    result = []
    for path in sorted(folder.glob("*.toml")) if folder.is_dir() else []:
        try:
            result.append(load(key, path.stem))
        except MusicError:
            continue
    return sorted(result, key=lambda p: p.name.casefold())


def create(key: str, name: str) -> Playlist:
    if not name.strip():
        raise MusicError("Podaj nazwę playlisty.")
    playlist = Playlist(f"{re.sub(r'[^a-z0-9]+', '-', name.casefold()).strip('-')[:24] or 'lista'}-{secrets.token_hex(2)}",
                        name.strip())
    playlist.version = write_checked(_path(key, playlist.id), _text(playlist), "")
    return playlist


def save(key: str, playlist_id: str, expected: str, *, name=None, tags=None, tracks=None, loop=None,
         shuffle=None) -> Playlist:
    playlist = load(key, playlist_id)
    if name is not None:
        if not str(name).strip():
            raise MusicError("Podaj nazwę playlisty.")
        playlist.name = str(name).strip()
    if tags is not None:
        playlist.tags = list(dict.fromkeys(str(t).strip() for t in tags if str(t).strip()))
    if tracks is not None:
        playlist.tracks = [(str(t).strip(), str(s).strip()) for t, s in tracks if str(s).strip()]
    if loop is not None:
        playlist.loop = bool(loop)
    if shuffle is not None:
        playlist.shuffle = bool(shuffle)
    playlist.version = write_checked(_path(key, playlist_id), _text(playlist), expected)
    return playlist


def delete(key: str, playlist_id: str) -> None:
    _path(key, playlist_id).unlink(missing_ok=True)


def xdg_user_dir(key: str, fallback: str) -> str:
    """Folder użytkownika z user-dirs.dirs (np. XDG_MUSIC_DIR → ~/Muzyka w polskiej instalacji), inaczej ~/<fallback>."""
    home = os.path.expanduser("~")
    config_home = os.environ.get("XDG_CONFIG_HOME") or os.path.join(home, ".config")
    try:
        lines = Path(config_home, "user-dirs.dirs").read_text(encoding="utf-8").splitlines()
    except OSError:
        lines = []
    for line in lines:
        name, _, value = line.strip().partition("=")
        if name == key and value:
            value = value.strip().strip('"').replace("$HOME", home)
            if os.path.isabs(value):
                return value
    return os.path.join(home, fallback)


def default_folder() -> str:
    """Folder muzyki systemu (XDG_MUSIC_DIR, np. ~/Muzyka w polskiej instalacji), inaczej ~/Music."""
    return xdg_user_dir("XDG_MUSIC_DIR", "Music")


def resolve(source: str, music_folder: str) -> str | None:
    """Link bez zmian; plik: ścieżka bezwzględna albo względem folderu muzyki. None = pliku nie ma."""
    if re.match(r"^[a-z][a-z0-9+.-]*://", source, re.IGNORECASE):
        return source
    path = Path(os.path.expanduser(source))
    if not path.is_absolute():
        path = Path(os.path.expanduser(music_folder)) / path
    return str(path) if path.is_file() else None


def parse_tags(value: str) -> list[str]:
    """Tagi szukania z ustawienia `muzyka.slowa`: pojedyncze słowa („rpg, music” albo „rpg music”)."""
    seen, tags = set(), []
    for tag in str(value or "").replace(",", " ").split():
        if tag.casefold() not in seen:
            seen.add(tag.casefold())
            tags.append(tag)
    return tags


def search_phrase(query: str, tags) -> str:
    """Fraza z dopisanymi tagami (np. „rpg music”) - bez powtórzeń słów, które już są."""
    extra = " ".join(tags) if isinstance(tags, (list, tuple)) else str(tags or "")
    words = query.split()
    present = {w.casefold() for w in words}
    for word in extra.split():
        if word.casefold() not in present:
            present.add(word.casefold())
            words.append(word)
    return " ".join(words)


def search_url(template: str, query: str) -> str:
    """Adres wyszukiwania: {} w szablonie = fraza (bez {} fraza idzie na koniec)."""
    template = (template or SEARCH_DEFAULT).strip()
    if not re.match(r"^https?://", template, re.IGNORECASE):
        raise MusicError("Adres wyszukiwarki musi zaczynać się od http:// albo https://")
    phrase = urllib.parse.quote_plus(query.strip())
    return template.replace("{}", phrase) if "{}" in template else template + phrase


def find_files(music_folder: str, query: str, limit: int = 60) -> list[str]:
    """Pliki dźwiękowe z folderu muzyki, których ścieżka zawiera wszystkie słowa frazy (ścieżki względne)."""
    root = Path(os.path.expanduser(music_folder))
    if not root.is_dir():
        raise MusicError(f"Nie ma folderu muzyki {root} - ustaw go w ustawieniach.")
    return scan_files(root, query, AUDIO_EXTENSIONS, limit)


def scan_files(root: Path, query: str, extensions, limit: int = 60) -> list[str]:
    """Pliki o podanych rozszerzeniach, których ścieżka względna zawiera wszystkie słowa frazy (bez ukrytych folderów)."""
    words = [w for w in query.casefold().split() if w]
    found, seen = [], 0
    for folder, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            seen += 1
            if seen > SCAN_LIMIT:
                return sorted(found, key=str.casefold)
            if os.path.splitext(name)[1].lower() not in extensions:
                continue
            relative = Path(folder, name).relative_to(root).as_posix()
            if all(w in relative.casefold() for w in words):
                found.append(relative)
                if len(found) >= limit:
                    return sorted(found, key=str.casefold)
    return sorted(found, key=str.casefold)


# --- odtwarzacz ---

def mpv_path() -> str | None:
    return shutil.which("mpv")


def ipc_address() -> str:
    if IS_WINDOWS:
        return rf"\\.\pipe\rpg-chronicler-mpv-{os.getpid()}"
    base = os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir()
    return os.path.join(base, f"rpg-chronicler-mpv-{os.getpid()}.sock")   # krótka ścieżka (limit ~108 znaków)


class Connection:
    """JSON IPC mpv: odpowiedzi po request_id, zdarzenia (koniec utworu, błąd) do `on_event` w osobnym wątku."""

    def __init__(self, address: str, on_event):
        if IS_WINDOWS:
            self._file = open(address, "r+b", buffering=0)
        else:
            self._sock = socket.socket(socket.AF_UNIX)
            self._sock.connect(address)
            self._file = self._sock.makefile("rwb", buffering=0)
        self._on_event = on_event
        self._lock = threading.Lock()
        self._waiting: dict[int, dict] = {}
        self._ready = threading.Condition()
        self._next = 0
        self.closed = False
        threading.Thread(target=self._reader, daemon=True).start()

    def _reader(self) -> None:
        try:
            for line in self._file:
                try:
                    message = json.loads(line)
                except ValueError:
                    continue
                if "request_id" in message:
                    with self._ready:
                        self._waiting[message["request_id"]] = message
                        self._ready.notify_all()
                elif "event" in message:
                    self._on_event(message)
        except (OSError, ValueError):
            pass
        finally:
            self.closed = True
            with self._ready:
                self._ready.notify_all()

    def command(self, *args, timeout: float = 5.0):
        with self._lock:
            self._next += 1
            request = self._next
            self._file.write((json.dumps({"command": list(args), "request_id": request}) + "\n").encode("utf-8"))
        end = time.monotonic() + timeout
        with self._ready:
            while request not in self._waiting:
                left = end - time.monotonic()
                if left <= 0 or self.closed:
                    raise MusicError("Odtwarzacz mpv nie odpowiada.")
                self._ready.wait(left)
            message = self._waiting.pop(request)
        if message.get("error") not in ("success", None):
            raise MusicError(f"mpv: {message.get('error')}")
        return message.get("data")

    def close(self) -> None:
        try:
            self._file.close()
        except OSError:
            pass


class Player:
    def __init__(self, command: list[str] | None = None):
        self.extra = command   # testy: dodatkowe opcje mpv (np. --ao=null)
        self.process: subprocess.Popen | None = None
        self.conn: Connection | None = None
        self.address = ipc_address()
        self.playlist: dict | None = None   # {"key", "id", "name"}
        self.volume = DEFAULT_VOLUME
        self.error = ""
        self._lock = threading.RLock()

    @property
    def running(self) -> bool:
        return self.process is not None and self.process.poll() is None and self.conn is not None and not self.conn.closed

    def _event(self, message: dict) -> None:
        if message.get("event") == "end-file" and message.get("reason") == "error":
            self.error = message.get("file_error") or "nie udało się odtworzyć utworu"

    def _start(self) -> None:
        if self.running:
            return
        exe = mpv_path()
        if exe is None:
            raise MusicError("Brak odtwarzacza mpv - zainstaluj go (Fedora: sudo dnf install mpv yt-dlp).")
        if not IS_WINDOWS and os.path.exists(self.address):
            os.unlink(self.address)
        command = [exe, "--idle=yes", "--no-video", "--no-terminal", "--force-window=no", f"--volume={self.volume}",
                   "--ytdl-format=bestaudio/best", f"--input-ipc-server={self.address}", *(self.extra or [])]
        self.process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                        stderr=subprocess.DEVNULL,
                                        creationflags=subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0)
        end = time.monotonic() + 10
        while True:
            try:
                self.conn = Connection(self.address, self._event)
                return
            except OSError:
                if self.process.poll() is not None or time.monotonic() > end:
                    raise MusicError("Nie udało się uruchomić odtwarzacza mpv.") from None
                time.sleep(0.1)

    def _fade(self, start: float, stop: float) -> None:
        steps = 10
        for i in range(1, steps + 1):
            self.conn.command("set_property", "volume", start + (stop - start) * i / steps)
            time.sleep(FADE_SECONDS / steps)

    def play(self, key: str, playlist: Playlist, music_folder: str, index: int = 0) -> dict:
        sources = [s for _, s in playlist.tracks]
        resolved = [resolve(s, music_folder) for s in sources]
        playable = [r for r in resolved if r]
        if not playable:
            raise MusicError("Żadnego utworu z tej playlisty nie da się odtworzyć (brak plików na tym komputerze?)."
                             if sources else "Playlista jest pusta.")
        with self._lock:
            self._start()
            fading = self.playlist is not None and not self._property("idle-active", True)
            if fading:
                self._fade(self.volume, 0)
            self.error = ""
            for number, item in enumerate(playable):
                self.conn.command("loadfile", item, "replace" if number == 0 else "append")
            self.conn.command("set_property", "loop-playlist", "inf" if playlist.loop else "no")
            self.conn.command("set_property", "loop-file", "no")   # zapętlony utwór poprzedniej playlisty
            if playlist.shuffle:
                self.conn.command("playlist-shuffle")
            elif index:
                self.conn.command("playlist-play-index", min(index, len(playable) - 1))
            self.conn.command("set_property", "pause", False)
            if fading:
                self._fade(0, self.volume)
            else:
                self.conn.command("set_property", "volume", self.volume)
            self.playlist = {"key": key, "id": playlist.id, "name": playlist.name}
            missing = len(sources) - len(playable)
        return {**self.status(), "missing": missing}

    def _property(self, name: str, default=None):
        try:
            return self.conn.command("get_property", name)
        except MusicError:
            return default

    def toggle(self) -> dict:
        with self._lock:
            if self.running:
                self.conn.command("cycle", "pause")
        return self.status()

    def loop_track(self, on: bool) -> dict:
        """Zapętlenie bieżącego utworu (mpv loop-file): po końcu zaczyna się od nowa, aż do wyłączenia albo zmiany."""
        with self._lock:
            if self.running:
                self.conn.command("set_property", "loop-file", "inf" if on else "no")
        return self.status()

    def next(self, step: int = 1) -> dict:
        with self._lock:
            if self.running:
                try:
                    self.conn.command("playlist-next" if step > 0 else "playlist-prev", "force")
                except MusicError:
                    pass   # koniec listy bez zapętlenia
        return self.status()

    def set_volume(self, volume: int) -> dict:
        self.volume = max(0, min(100, int(volume)))
        with self._lock:
            if self.running:
                self.conn.command("set_property", "volume", self.volume)
        return self.status()

    def stop(self) -> dict:
        with self._lock:
            if self.running:
                self._fade(self.volume, 0)
                self.conn.command("stop")
                self.conn.command("set_property", "volume", self.volume)
            self.playlist = None
        return self.status()

    def status(self) -> dict:
        if not self.running:
            return {"available": mpv_path() is not None, "running": False, "playing": False, "playlist": None,
                    "title": "", "position": 0, "duration": 0, "loop_track": False, "volume": self.volume, "error": self.error}
        with self._lock:
            idle = self._property("idle-active", True)
            return {"available": True, "running": True, "playing": not idle and not self._property("pause", False),
                    "paused": bool(self._property("pause", False)), "idle": bool(idle),
                    "playlist": self.playlist if not idle else None,
                    "title": "" if idle else (self._property("media-title", "") or ""),
                    "position": round(self._property("playback-time", 0) or 0, 1),
                    "duration": round(self._property("duration", 0) or 0),
                    "loop_track": self._property("loop-file", "no") not in ("no", False, None),
                    "track": (self._property("playlist-pos", 0) or 0) + 1,
                    "tracks": self._property("playlist-count", 0) or 0,
                    "volume": self.volume, "error": self.error}

    def shutdown(self) -> None:
        with self._lock:
            if self.running:
                try:
                    self.conn.command("quit", timeout=2)
                except MusicError:
                    pass
            if self.process is not None:
                try:
                    self.process.wait(3)
                except subprocess.TimeoutExpired:
                    self.process.kill()
            if self.conn is not None:
                self.conn.close()
            self.process = self.conn = None
            if not IS_WINDOWS and os.path.exists(self.address):
                os.unlink(self.address)
