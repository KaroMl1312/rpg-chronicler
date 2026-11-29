"""Muzyka w oknie: playlisty kampanii i sterowanie odtwarzaczem mpv (jeden na program)."""
from .. import music, settings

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


def status() -> dict:
    return player.status()


def control(action: str, value=None) -> dict:
    if action == "toggle":
        return player.toggle()
    if action == "next":
        return player.next(1)
    if action == "prev":
        return player.next(-1)
    if action == "volume":
        return player.set_volume(int(value))
    if action == "stop":
        return player.stop()
    raise ValueError(f"Nieznane polecenie odtwarzacza: {action}")


def shutdown() -> None:
    player.shutdown()
