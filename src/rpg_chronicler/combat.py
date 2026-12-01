"""Okno walki w trybie sesji: uczestnicy z inicjatywą, punktami życia i stanami, rundy, mapka bitewna, log.

Stan walki to jeden mały plik w folderze planu (synchronizowany jak reszta przygotowań):
    kampanie/<Kampania>/sesje/<Kampania_RRMMDD>/walka.json
W trakcie gry pisze go tylko komputer prowadzącego, więc zapis nie sprawdza wersji. Uczestników z kart haseł
(cards.py) tworzy `participants`: punkty życia z pola życia szablonu karty, inicjatywa z pola o nazwie
inicjatywy. Mapka: tło = obrazek z obrazy/ planu (jak obrazki scen), kreski i znaczniki we współrzędnych 0-1.
Tylko stdlib.
"""
import json
import os
import re
import secrets
from pathlib import Path

from . import cards, session_plans
from .campaigns import campaign_for

INITIATIVE_KEYS = ("ini", "inicjatywa", "i", "init", "initiative")
SIDES = ("gracze", "sojusznicy", "wrogowie")
MAX_STROKES = 400            # kresek na mapce (stare odpadają) - plik i pamięć zostają małe
MAX_LOG = 300
MAX_TOKEN_SIZE = 10          # krążek na mapce: od 1×1 do 10×10 kratek


def path(name: str) -> Path:
    return session_plans.plan_dir(name) / "walka.json"


def empty() -> dict:
    return {"active": False, "round": 0, "turn": 0, "participants": [], "log": [],
            "map": {"image": "", "strokes": [], "tokens": []}}


def load(name: str) -> dict:
    state = empty()
    try:
        data = json.loads(path(name).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        return state
    if isinstance(data, dict):
        state.update({k: data[k] for k in state if k in data})
        if not isinstance(state["map"], dict):
            state["map"] = empty()["map"]
        state["map"] = {**empty()["map"], **state["map"]}
    return state


def clean(state: dict) -> dict:
    """Stan z okna: tylko znane pola i rozsądne rozmiary."""
    result = empty()
    result["active"] = bool(state.get("active"))
    result["round"] = max(0, int(state.get("round") or 0))
    result["turn"] = max(0, int(state.get("turn") or 0))
    result["participants"] = [_participant(p) for p in state.get("participants", []) if isinstance(p, dict)][:60]
    result["log"] = [str(line)[:300] for line in state.get("log", [])][-MAX_LOG:]
    board = state.get("map") or {}
    image = str(board.get("image") or "")
    result["map"] = {
        "image": image if session_plans.IMAGE_NAME_RE.match(image) else "",
        "strokes": [{"color": str(s.get("color", "#d33"))[:20], "width": float(s.get("width", 0.004)),
                     "points": [[round(float(x), 4), round(float(y), 4)] for x, y in s.get("points", [])][:2000]}
                    for s in board.get("strokes", []) if isinstance(s, dict)][-MAX_STROKES:],
        "tokens": [{"id": str(t.get("id", "")), "x": round(float(t.get("x", 0.5)), 4), "y": round(float(t.get("y", 0.5)), 4)}
                   for t in board.get("tokens", []) if isinstance(t, dict)],
    }
    return result


def _number(value, default=None):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _participant(p: dict) -> dict:
    side = str(p.get("side", "wrogowie"))
    return {"id": str(p.get("id") or secrets.token_hex(3))[:20], "name": str(p.get("name", "?"))[:80],
            "entry": str(p.get("entry", ""))[:80], "side": side if side in SIDES else "wrogowie",
            "init": _number(p.get("init"), 0), "hp": _number(p.get("hp")), "hp_max": _number(p.get("hp_max")),
            "conditions": [str(c)[:40] for c in p.get("conditions", [])][:12], "note": str(p.get("note", ""))[:300],
            "weapons": [str(w)[:120] for w in p.get("weapons", []) if str(w).strip()][:8],
            "info": [str(i)[:120] for i in p.get("info", []) if str(i).strip()][:8],
            # potwór: tabela ataków (nazwy; opisy z karty), ostatni wylosowany, zasada liczby tur i tury zużyte w rundzie
            "attacks": [str(a)[:120] for a in p.get("attacks", [])][:20],
            "last_attack": _number(p.get("last_attack"), 0), "turns_rule": str(p.get("turns_rule", ""))[:60],
            "turns_used": max(0, _number(p.get("turns_used"), 0)),
            **_token_size(p)}


def _token_size(p: dict) -> dict:
    """Znacznik na mapce: w×h kratek (kwadrat = koło, inne = prostokąt)."""
    clamp = lambda n: max(1, min(MAX_TOKEN_SIZE, n or 1))  # noqa: E731
    w = clamp(_number(p.get("w"), _number(p.get("size"), 1)))
    return {"w": w, "h": clamp(_number(p.get("h"), w))}


def save(name: str, state: dict) -> dict:
    if not session_plans.exists(name):
        raise session_plans.PlanError(f"Nie ma planu sesji {name}.")
    state = clean(state)
    target = path(name)
    tmp = target.with_name(".walka.json.part")
    tmp.write_text(json.dumps(state, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    os.replace(tmp, target)
    return state


def first_number(text: str) -> int | None:
    """„12”, „12/15”, „ok. 8” → pierwsza liczba; „—” → None."""
    found = re.search(r"-?\d+", str(text))
    return int(found.group()) if found else None


def participants(name: str, entries: list[str], count: int = 1) -> list[dict]:
    """Uczestnicy walki z haseł kampanii: PŻ i inicjatywa z kart, strona wg kategorii.
    `count` > 1 tworzy kilku takich samych (np. „Goblin 1”, „Goblin 2”)."""
    campaign = campaign_for(name)
    result = []
    for raw in entries:
        entry = next((n for n in campaign.all_names() if n.casefold() == str(raw).strip().casefold()), str(raw).strip())
        if not entry:
            continue
        category = campaign.category_of(entry) or ""
        card = cards.load_card(campaign.key, entry) if campaign.key else cards.Card(entry)
        template = cards.template_for(campaign.key, campaign.system, category, card.kind) if campaign.key \
            else cards.default_template("")
        stats = card.stats
        view = cards.view(card, template)
        # przy uczestniku: broń z obrażeniami po modyfikatorze i pola wskazane w szablonie (np. pancerz, ruch)
        weapons = [" · ".join(x for x in (w["name"], w["skill"], w["total"]) if x) for w in view["weapons"]]
        info = [f"{c['key']}: {c['value']}" for c in view["combat"] if c["key"] != template.life]
        hp = first_number(stats.get(template.life, "")) if template.life else None
        init = next((first_number(v) for k, v in stats.items() if k.casefold() in INITIATIVE_KEYS
                     and first_number(v) is not None), None)
        side = "gracze" if category == "postacie_graczy" else ("wrogowie" if category == "przeciwnicy" else
                                                              ("sojusznicy" if category == "npc" else "wrogowie"))
        copies = max(1, min(int(count), 20)) if side != "gracze" else 1
        for number in range(1, copies + 1):
            result.append(_participant({"name": f"{entry} {number}" if copies > 1 else entry, "entry": entry,
                                        "side": side, "init": init or 0, "hp": hp, "hp_max": hp,
                                        "weapons": weapons, "info": info,
                                        "attacks": [a["name"] or f"Atak {a['n']}" for a in view["attacks"]],
                                        "turns_rule": view["turns"],
                                        **({"w": view["size"], "h": view["size"]} if view["size"] else {})}))
    return result


def party(name: str) -> list[str]:
    return list(campaign_for(name).player_characters)


def map_image(name: str) -> str:
    """Obrazek tła mapki (żeby porządki obrazków scen go nie usunęły)."""
    return load(name)["map"]["image"] if path(name).is_file() else ""
