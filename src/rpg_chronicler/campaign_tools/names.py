"""Imiona na poczekaniu: pula imion BN-ów i nazw miejsc przygotowana przez AI przed sesją.

W trakcie gry MG bierze z niej nazwę jednym dotknięciem (tryb sesji → panel notatek → „🎲 Imię”): nazwa trafia do
notatek z sesji i znika z puli, żeby się nie powtórzyła. Pula to mały plik kampanii `kampanie/<K>/imiona.toml`
(synchronizowany z Drive jak inne przygotowania). Generowanie nie potrzebuje kronik - wystarczy opis kampanii,
a nazwy ze słownika podpowiadają AI styl świata. Tylko stdlib.
"""
import json
import re
import tomllib
from pathlib import Path

from .. import session as _session
from ..campaigns import Campaign
from ..session_plans import PlanError, VersionConflict, _write, version_of

# klucz w pliku -> (nazwa w oknie, kategoria słownika przy dodawaniu, czego chcemy od AI)
CATEGORIES = {
    "postacie": ("Postacie", "npc", "imiona i nazwiska (albo przydomki) postaci niezależnych - mieszkańców, kupców, "
                                    "strażników, podróżnych; kobiety i mężczyźni po równo"),
    "miejsca": ("Miejscowości i okolice", "miejsca", "nazwy wiosek, miasteczek, dzielnic, rzek, lasów, wzgórz i dróg"),
    "lokale": ("Karczmy, sklepy, warsztaty", "miejsca", "nazwy karczm, gospód, sklepów, warsztatów i świątyń"),
}
COUNT = 10            # nowych nazw na kategorię przy jednym generowaniu
POOL_LIMIT = 60       # najwyżej tyle nazw w kategorii (najstarsze odpadają)
FILENAME = "imiona.toml"


class NamesError(PlanError):
    pass


def path(key: str) -> Path:
    return Path(_session.TXT_DIR) / "kampanie" / key / FILENAME


def _q(text: str) -> str:
    return json.dumps(str(text), ensure_ascii=False)   # napis JSON jest poprawnym napisem TOML


def _text(pool: dict[str, list[tuple[str, str]]]) -> str:
    lines = ["# Imiona na poczekaniu (rpg-chronicler): [nazwa, krótki opis]"]
    for category in CATEGORIES:
        lines.append(f"{category} = [")
        lines.extend(f"    [{_q(name)}, {_q(note)}]," for name, note in pool.get(category, []))
        lines.append("]")
    return "\n".join(lines) + "\n"


def load(key: str) -> tuple[dict[str, list[tuple[str, str]]], str]:
    """(pula: kategoria -> [(nazwa, opis)], wersja pliku); brak pliku = pusta pula."""
    file = path(key)
    try:
        data = tomllib.loads(file.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {c: [] for c in CATEGORIES}, ""
    except tomllib.TOMLDecodeError as e:
        raise NamesError(f"Plik {FILENAME} kampanii {key} jest uszkodzony: {e}") from None
    pool = {}
    for category in CATEGORIES:
        items = data.get(category, [])
        pool[category] = [(str(i[0]).strip(), str(i[1]).strip() if len(i) > 1 else "")
                          for i in items if isinstance(i, list) and i and str(i[0]).strip()] \
            if isinstance(items, list) else []
    return pool, version_of(file)


def _change(key: str, change) -> dict[str, list[tuple[str, str]]]:
    """Wczytuje pulę, zmienia ją i zapisuje; gdy plik zmienił się w międzyczasie (synchronizacja), próbuje znowu."""
    for _ in range(3):
        pool, version = load(key)
        result = change(pool)
        try:
            _write(path(key), _text(pool), version)
            return result
        except VersionConflict:
            continue
    raise NamesError("Plik imion ciągle się zmienia (synchronizacja?) - spróbuj za chwilę.")


def merge(key: str, new: dict[str, list[tuple[str, str]]], known: set[str]) -> int:
    """Dopisuje nowe nazwy do puli, bez powtórek z pulą i słownikiem (`known` - małymi literami); zwraca ich liczbę."""
    def change(pool):
        taken = set(known) | {n.casefold() for items in pool.values() for n, _ in items}
        added = 0
        for category in CATEGORIES:
            for name, note in new.get(category, []):
                if name.casefold() not in taken:
                    taken.add(name.casefold())
                    pool[category].append((name, note))
                    added += 1
            pool[category] = pool[category][-POOL_LIMIT:]
        return added
    return _change(key, change)


def take(key: str, category: str, name: str) -> tuple[str, str]:
    """Zabiera nazwę z puli (użyta w grze); zwraca (nazwa, opis). Nazwy już nie ma = błąd (wzięta na innym komputerze)."""
    if category not in CATEGORIES:
        raise NamesError(f"Nieznana kategoria imion: {category}")

    def change(pool):
        for item in pool[category]:
            if item[0] == name:
                pool[category].remove(item)
                return item
        raise NamesError(f"Nie ma już „{name}” w puli imion.")
    return _change(key, change)


def prompt(campaign: Campaign, pool: dict[str, list[tuple[str, str]]], count: int = COUNT) -> str:
    from ..prompts import render

    info = campaign.prompt_info()
    existing = [n for items in pool.values() for n, _ in items]
    wanted = "\n".join(f'- "{c}": {count} - {what}' for c, (_, _, what) in CATEGORIES.items())
    return render("names", system_name=campaign.system, count=count, categories=wanted,
                  campaign_info=f"\nInformacje o kampanii:\n{info}\n" if info else "",
                  existing=f"\nNazwy już przygotowane (nie powtarzaj ich): {', '.join(existing)}\n" if existing else "")


def parse_response(text: str) -> dict[str, list[tuple[str, str]]]:
    """JSON {"postacie": [{"nazwa": …, "opis": …}], …} z odpowiedzi AI (tekst wokół jest pomijany)."""
    match = re.search(r"\{.*\}", text, re.DOTALL)
    if not match:
        raise NamesError("Odpowiedź AI nie zawiera obiektu JSON.")
    try:
        data = json.loads(match[0])
    except json.JSONDecodeError as e:
        raise NamesError(f"Niepoprawny JSON w odpowiedzi AI: {e}") from None
    if not isinstance(data, dict):
        raise NamesError("Odpowiedź AI nie jest obiektem JSON.")
    result = {}
    for category in CATEGORIES:
        items = data.get(category, [])
        result[category] = [(str(i["nazwa"]).strip()[:80], str(i.get("opis", "")).strip()[:160])
                            for i in items if isinstance(i, dict) and str(i.get("nazwa", "")).strip()] \
            if isinstance(items, list) else []
    return result


def generate(llm, campaign: Campaign, count: int = COUNT) -> int:
    """Prosi AI o nowe nazwy i dopisuje je do puli; zwraca liczbę dopisanych. Rzuca LLMError albo NamesError."""
    from ..llm import generate as ask, with_retry

    count = max(1, min(30, int(count)))
    pool, _version = load(campaign.key)
    print(f"[{llm.name}] Imiona na poczekaniu dla kampanii {campaign.key}...")
    new = parse_response(with_retry(lambda: ask(llm, prompt(campaign, pool, count)), f"imiona {campaign.key}"))
    return merge(campaign.key, new, {n.casefold() for n in campaign.all_names()})


def view(key: str) -> dict:
    """Pula dla okna: kategorie z etykietą, kategorią słownika i nazwami."""
    pool, version = load(key)
    return {"version": version, "count": sum(len(v) for v in pool.values()),
            "categories": [{"key": c, "label": label, "glossary": glossary,
                            "names": [{"name": n, "note": note} for n, note in pool[c]]}
                           for c, (label, glossary, _) in CATEGORIES.items()]}
