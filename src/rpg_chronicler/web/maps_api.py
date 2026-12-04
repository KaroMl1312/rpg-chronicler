"""Mapy kampanii w oknie (zakładka Kampanie → Mapa i „🗺 Mapa” w trybie sesji). Zapisy sprawdzają wersję pliku:
gdy synchronizacja podmieniła go w międzyczasie, okno dostaje {"conflict": True, "map": …} z aktualnym stanem."""
import base64
import binascii

from .. import maps
from ..session_plans import VersionConflict
from . import campaign_api, plans_api
from .api import markdown_html

IMAGE_LIMIT = 24 * 1024 * 1024     # bajtów obrazu mapy (base64 musi się zmieścić w limicie zapytania serwera)


def _pin_view(campaign, pin: dict) -> dict:
    pin["entries"] = [plans_api._entry(campaign, n) for n in pin["entries"]]
    pin["html"] = markdown_html(pin["body"]) if pin["body"].strip() else ""
    return pin


def map_list(key: str) -> dict:
    campaign = campaign_api._campaign(key)
    return {"key": key, "maps": [{"id": m.id, "name": m.name} for m in maps.list_maps(key)],
            "names": plans_api.name_options(campaign), "categories": plans_api.category_options()}


def map_view(key: str, map_id: str) -> dict:
    campaign = campaign_api._campaign(key)
    data = maps.load(key, map_id).to_dict()
    for pin in data["pins"]:
        _pin_view(campaign, pin)
    return data


def _conflict(key: str, map_id: str, error: Exception) -> dict:
    return {"conflict": True, "error": str(error), "map": map_view(key, map_id)}


def create(key: str, name: str) -> dict:
    campaign_api._campaign(key)
    return map_view(key, maps.create(key, name).id)


def save(key: str, map_id: str, version: str, body: dict) -> dict:
    fields = {k: body[k] for k in ("name", "party", "trail") if k in body}
    try:
        m = maps.save(key, map_id, version, **fields)
    except VersionConflict as e:
        return _conflict(key, map_id, e)
    return {"version": m.version, "name": m.name, "party": list(m.party) if m.party else None,
            "trail": [list(p) for p in m.trail]}


def upload_image(key: str, map_id: str, filename: str, data: str, page=None) -> dict:
    try:
        content = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError) as e:
        raise ValueError("Nie można odczytać obrazu") from e
    if not content or len(content) > IMAGE_LIMIT:
        raise ValueError(f"Obraz mapy może mieć najwyżej {IMAGE_LIMIT // 2 ** 20} MB")
    try:
        maps.set_image(key, map_id, filename, content, int(page) if page else None)
    except maps.PdfPageNeeded as e:
        return {"pages": e.pages}            # okno pyta o stronę i wysyła PDF jeszcze raz
    return map_view(key, map_id)


def image_file(key: str, map_id: str, filename: str) -> str:
    path = maps.image_file(key, map_id, filename)
    if not path.is_file():
        raise ValueError("Brak obrazu mapy")
    return str(path)


def delete(key: str, map_id: str) -> dict:
    maps.delete(key, map_id)
    return {"ok": True}


def add_pin(key: str, map_id: str, body: dict) -> dict:
    campaign = campaign_api._campaign(key)
    pin = maps.add_pin(key, map_id, body.get("name", ""), body.get("x"), body.get("y"), body.get("entries"),
                       body.get("body", ""))
    return _pin_view(campaign, pin.to_dict())


def save_pin(key: str, map_id: str, pin_id: str, version: str, body: dict) -> dict:
    campaign = campaign_api._campaign(key)
    fields = {k: body[k] for k in ("name", "x", "y", "entries", "body") if k in body}
    try:
        pin = maps.save_pin(key, map_id, pin_id, version, **fields)
    except VersionConflict as e:
        return _conflict(key, map_id, e)
    return _pin_view(campaign, pin.to_dict())


def delete_pin(key: str, map_id: str, pin_id: str) -> dict:
    maps.delete_pin(key, map_id, pin_id)
    return {"ok": True}


def add_entry(key: str, entry: str, category: str, description: str) -> dict:
    """Nowe hasło słownika przy przypinaniu do punktu nazwy spoza słownika."""
    return plans_api.add_campaign_entry(lambda: campaign_api._campaign(key), entry, category, description)


def entry_places(key: str, entry: str) -> list[dict]:
    """Punkty map z przypiętym hasłem - do strony hasła („Na mapie”)."""
    return [{"map": m.id, "map_name": m.name, "pin": p.id, "name": p.name} for m, p in maps.pins_with_entry(key, entry)]
