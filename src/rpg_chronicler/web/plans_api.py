"""Plany sesji i tryb sesji w oknie. Zapisy sprawdzają wersję pliku: gdy synchronizacja podmieniła go w międzyczasie,
okno dostaje {"conflict": True, ...} z aktualną treścią i samo decyduje (wczytać nową czy nadpisać)."""
import base64
import binascii
import datetime
import os

from .. import campaigns, cards, combat, music, notes, session_plans
from ..campaigns import GLOSSARY_CATEGORIES, campaign_for, image_path
from ..session import list_sessions
from . import pdf_api
from .api import notes_html

HEAVY_COMMANDS = {"run", "transcribe", "summarize", "speakers", "voices", "brief", "quotes", "glossary", "memory",
                  "revise", "encyclopedia", "describe", "recap", "ideas", "names", "gm-notes", "ask", "image", "diary", "backfill"}
session_mode = {"name": None}     # trwający tryb sesji (blokuje ciężkie zadania)
IMAGE_LIMIT = 15 * 1024 * 1024     # bajtów obrazka sceny wczytywanego z okna


def _version(path) -> str:
    """Wersja zdjęcia do adresu (przeglądarka nie trzyma starego); pusta, gdy zdjęcia nie ma."""
    try:
        return str(os.stat(path).st_mtime_ns) if path else ""
    except OSError:
        return ""


def _entry(campaign, name: str) -> dict:
    canonical = next((n for n in campaign.all_names() if n.casefold() == name.casefold()), name)
    card = cards.load_card(campaign.key, canonical)
    category = campaign.category_of(canonical) or ""
    template = cards.template_for(campaign.key, campaign.system, category, card.kind)
    return {"name": canonical, "known": canonical in campaign.all_names(), "category": category,
            "description": campaign.description(canonical), "image": _version(image_path(campaign.key, canonical)),
            **card_view(card, template)}


def card_view(card, template) -> dict:
    """Karta do pokazania (tryb sesji, okienko karty w walce): pola, sekcje, opis w HTML."""
    view = cards.view(card, template)
    return {**view, "notes_html": notes_html(card.notes) if card.notes.strip() else "",
            "equipment_html": notes_html(view["equipment"]) if view["equipment"].strip() else "",
            "other_html": notes_html(view["other"]) if view["other"].strip() else "",
            "attacks": [{**a, "html": notes_html(a["description"]) if a["description"].strip() else ""}
                        for a in view["attacks"]]}


def entry_card(name: str, entry: str) -> dict:
    """Karta hasła do okienka w oknie walki (kampania z nazwy planu)."""
    return _entry(campaign_for(name), entry)


def scenes_label(count: int) -> str:
    if count == 1:
        return "1 scena"
    few = 2 <= count % 10 <= 4 and not 12 <= count % 100 <= 14
    return f"{count} {'sceny' if few else 'scen'}"


def planned_items(existing: set[str]) -> list[dict]:
    """Plany sesji, których jeszcze nie ma na liście sesji (nienagrane) - grupa „Zaplanowane”."""
    items = []
    ended = {key for key, c in campaigns.load_campaigns().items() if c.ended}
    for name in session_plans.list_plans():
        if name in existing:
            continue
        try:
            plan = session_plans.load(name)
        except (session_plans.PlanError, OSError):
            continue
        if plan.campaign in ended:      # plany zakończonej kampanii nie wiszą w „Zaplanowanych”
            continue
        items.append({"name": name, "campaign": plan.campaign, "title": plan.title,
                      "stage": f"plan · {scenes_label(len(plan.scenes))}"})
    return items


def name_options(campaign) -> list[dict]:
    """Hasła słownika do podpowiedzi przy przypinaniu (nazwa + grupa)."""
    names = [{"name": n, "group": "Postacie graczy"} for n in campaign.player_characters]
    for category, label in (("npc", "BN-i"), ("przeciwnicy", "Przeciwnicy"), ("miejsca", "Miejsca"),
                            ("przedmioty", "Przedmioty"), ("inne", "Inne")):
        names += [{"name": n, "group": label} for n in campaign.names(category)]
    return names


def category_options() -> list[dict]:
    return [{"key": k, "label": label} for k, label in GLOSSARY_CATEGORIES.items()]


def plan(name: str) -> dict:
    data = session_plans.load(name).to_dict()
    campaign = campaign_for(name)
    data["names"] = name_options(campaign)
    data["categories"] = category_options()
    for scene in data["scenes"]:
        _scene_view(campaign, scene)
    data["html"] = notes_html(data["body"]) if data["body"].strip() else ""
    data["playlists"] = [{"id": p.id, "name": p.name, "tags": p.tags} for p in music.list_playlists(data["campaign"])] \
        if data["campaign"] else []
    data["recorded"] = name in {s.name for s in list_sessions()}
    data["campaign_pdfs"] = pdf_api.plan_bookmarks(name)
    return data


def create(campaign: str, date: str, title: str = "") -> dict:
    try:
        name = notes.session_name(campaign, datetime.date.fromisoformat(date))
    except (ValueError, notes.NotesError) as e:
        raise ValueError(str(e)) from None
    session_plans.create(name, title)
    return plan(name)


def suggest_name(campaign: str, date: str) -> dict:
    try:
        name = notes.session_name(campaign, datetime.date.fromisoformat(date))
    except (ValueError, notes.NotesError) as e:
        return {"name": "", "error": str(e) if campaign.strip() else ""}
    return {"name": name, "error": f"Plan sesji {name} już istnieje." if session_plans.exists(name) else ""}


def _conflict(name: str, error: Exception) -> dict:
    return {"conflict": True, "message": str(error), "plan": plan(name)}


def save_plan(name: str, title: str, body: str, version: str, order: list[str] | None = None) -> dict:
    try:
        return {"version": session_plans.save_plan(name, title, body, version, order)}
    except session_plans.VersionConflict as e:
        return _conflict(name, e)


def reorder(name: str, scene_ids: list[str], version: str) -> dict:
    try:
        return {"version": session_plans.reorder(name, scene_ids, version)}
    except session_plans.VersionConflict as e:
        return _conflict(name, e)


def _scene_view(campaign, scene: dict) -> dict:
    """Scena dla okna: hasła z opisami i kartami, treść w HTML, obrazki z podpisami."""
    scene["entries"] = [_entry(campaign, n) for n in scene["entries"]]
    scene["html"] = notes_html(scene["body"]) if scene["body"].strip() else ""
    scene["images"] = [{"file": f, "caption": session_plans.image_caption(f)} for f in scene["images"]]
    scene["pdfs"] = pdf_api.view(pdf_api.bookmark_list(scene["pdfs"]), campaign.key)
    return scene


def save_notes(name: str, text: str, version: str) -> dict:
    try:
        return {"version": session_plans.save_notes(name, str(text), version)}
    except session_plans.VersionConflict as e:
        return _conflict(name, e)


def add_scene(name: str, title: str = "") -> dict:
    return _scene_view(campaign_for(name), session_plans.add_scene(name, title).to_dict())


def save_scene(name: str, scene_id: str, version: str, fields: dict) -> dict:
    allowed = {k: fields[k] for k in ("title", "body", "entries", "played", "music", "tracks", "images", "pdfs") if k in fields}
    if "pdfs" in allowed:
        allowed["pdfs"] = pdf_api.clean(allowed["pdfs"], session_plans.campaign_key(name) or "")
    if "images" in allowed:   # okno wysyła obiekty {file, caption}
        allowed["images"] = [i["file"] if isinstance(i, dict) else i for i in allowed["images"]]
    try:
        scene = session_plans.save_scene(name, scene_id, version, **allowed).to_dict()
    except session_plans.VersionConflict as e:
        return _conflict(name, e)
    return _scene_view(campaign_for(name), scene)


def upload_image(name: str, filename: str, data: str) -> dict:
    """Obrazek sceny wybrany w oknie (treść w base64); scena dopisuje plik przy swoim zapisie."""
    try:
        content = base64.b64decode(data, validate=True)
    except (binascii.Error, ValueError) as e:
        raise ValueError("Nie można odczytać obrazka") from e
    if not content or len(content) > IMAGE_LIMIT:
        raise ValueError(f"Obrazek może mieć najwyżej {IMAGE_LIMIT // 2 ** 20} MB")
    stored = session_plans.add_image(name, filename, content)
    return {"file": stored, "caption": session_plans.image_caption(stored)}


def image_file(name: str, filename: str) -> str:
    path = session_plans.image_file(name, filename)
    if not path.is_file():
        raise ValueError("Brak obrazka")
    return str(path)


def add_entry(name: str, entry: str, category: str, description: str) -> dict:
    """Nowe hasło słownika kampanii planu (okienko przy przypinaniu nazwy spoza słownika)."""
    return add_campaign_entry(lambda: campaign_for(name), entry, category, description)


def add_campaign_entry(get_campaign, entry: str, category: str, description: str) -> dict:
    """Nowe hasło słownika kampanii (`get_campaign` czyta ją pod zamkiem - mogła się zmienić)."""
    from . import campaign_api
    entry = " ".join(str(entry).split())
    if not entry:
        raise ValueError("Podaj nazwę")
    if category not in GLOSSARY_CATEGORIES:
        raise ValueError(f"Nieznana kategoria: {category}")
    with campaign_api._lock:
        campaign = get_campaign()
        if any(n.casefold() == entry.casefold() for n in campaign.all_names()):
            raise ValueError(f"„{entry}” już jest w słowniku kampanii {campaign.key}.")
        campaign = campaign.with_names(category, [*campaign.names(category), entry])
        if description.strip():
            campaign = campaign.with_description(entry, description.strip())
        campaign_api._save(campaign)
    return {"key": campaign.key, **_entry(get_campaign(), entry)}


def delete_scene(name: str, scene_id: str) -> dict:
    session_plans.delete_scene(name, scene_id)
    return {"ok": True}


def delete_plan(name: str) -> dict:
    session_plans.delete_plan(name)
    return {"ok": True}


def combat_state(name: str) -> dict:
    return {**combat.load(name), "party": combat.party(name)}


def save_combat(name: str, state: dict) -> dict:
    combat.save(name, state)
    return {"ok": True}


def combat_add(name: str, entries: list[str], count: int = 1) -> dict:
    return {"participants": combat.participants(name, entries, count)}


def set_session_mode(name: str | None) -> dict:
    session_mode["name"] = name or None
    return {"session_mode": session_mode["name"]}


def blocked(args: list[str]) -> bool:
    """Ciężkie zadanie (AI, transkrypcja) w trakcie sesji - okno pyta, zanim je uruchomi."""
    return bool(session_mode["name"]) and bool(args) and args[0] in HEAVY_COMMANDS
