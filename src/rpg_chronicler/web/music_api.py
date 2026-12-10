"""Muzyka w oknie: playlisty kampanii i sterowanie odtwarzaczem mpv (jeden na program)."""
import webbrowser

from .. import music, session_plans, settings

player = music.Player()


def folder() -> str:
    return settings.load().get("muzyka.folder") or music.default_folder()


def _conflict(key: str, error: Exception) -> dict:
    return {"conflict": True, "message": str(error), "playlists": playlists(key)["playlists"]}


def playlists(key: str) -> dict:
    return {"playlists": [p.to_dict() for p in music.list_playlists(key)], "folder": folder(),
            "available": music.mpv_path() is not None}


def create(key: str, name: str) -> dict:
    return music.create(key, name).to_dict()


def save(key: str, playlist_id: str, version: str, fields: dict) -> dict:
    allowed = {k: fields[k] for k in ("name", "tags", "loop", "shuffle") if k in fields}
    if "tracks" in fields:
        allowed["tracks"] = [(t.get("title", ""), t.get("source", "")) for t in fields["tracks"]]
    try:
        return music.save(key, playlist_id, version, **allowed).to_dict()
    except music.VersionConflict as e:
        return _conflict(key, e)


def delete(key: str, playlist_id: str) -> dict:
    music.delete(key, playlist_id)
    return {"ok": True}


def play(key: str, playlist_id: str, index: int = 0) -> dict:
    return player.play(key, music.load(key, playlist_id), folder(), index)


def play_scene(name: str, scene_id: str, index: int = 0) -> dict:
    """Własne utwory sceny planu (linki/pliki wpisane w scenie) jako playlista z zapętleniem."""
    scene = next((s for s in session_plans.load(name).scenes if s.id == scene_id), None)
    if scene is None:
        raise music.MusicError("Tej sceny już nie ma.")
    playlist = music.Playlist(f"scena-{scene.id}", scene.title or "Muzyka sceny", [], list(scene.tracks))
    key = session_plans.campaign_key(name) or ""
    return player.play(key, playlist, folder(), index)


def search_tags() -> list[str]:
    return music.parse_tags(settings.load().get("muzyka.slowa") or "")


def search_files(query: str) -> dict:
    return {"files": music.find_files(folder(), query), "folder": folder()}


def search_web(query: str, tags: list[str] | None = None, open_here: bool = True) -> dict:
    """Adres wyszukiwania (z ustawień) dla frazy - link użytkownik wkleja potem sam.
    `tags` - tagi z okienka (domyślne z ustawień, część mogła zostać usunięta); None = z ustawień.
    `open_here` - otwiera przeglądarkę z serwera; False = tylko adres, otworzy go okno programu (okno GTK
    przekazuje przeglądarce fokus, serwer w tle tego nie umie)."""
    phrase = music.search_phrase(query, search_tags() if tags is None else [str(t) for t in tags])
    if not phrase.strip():
        raise ValueError("Wpisz, czego szukać.")
    values = settings.load()
    url = music.search_url(values.get("muzyka.wyszukiwarka") or music.SEARCH_DEFAULT, phrase)
    if open_here:
        webbrowser.open(url)
    return {"url": url}


def status() -> dict:
    return player.status()


def control(action: str, value=None) -> dict:
    if action == "toggle":
        return player.toggle()
    if action == "next":
        return player.next(1)
    if action == "prev":
        return player.next(-1)
    if action == "loop":
        return player.loop_track(bool(value))
    if action == "volume":
        return player.set_volume(int(value))
    if action == "stop":
        return player.stop()
    raise ValueError(f"Nieznane polecenie odtwarzacza: {action}")


def shutdown() -> None:
    player.shutdown()
