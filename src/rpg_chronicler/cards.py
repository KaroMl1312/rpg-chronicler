"""Karty haseł kampanii: statystyki i notatki postaci graczy, BN-ów i przeciwników.

Pliki w folderze transkrypcji (synchronizowane dwukierunkowo, storage/campaign_sync), każda karta osobno:
    kampanie/<Kampania>/karty/<nazwa_hasła>.md      nagłówek TOML (nazwa, statystyki) + notatki Markdown
    kampanie/<Kampania>/karta-szablon.toml          pola statystyk kampanii i pole punktów życia (okno walki)
Szablon domyślny zależy od systemu kampanii (Warhammer, Fallout, Dragonbane, inaczej ogólny) - użytkownik go
zmienia, bo wydania podręczników różnią się nazwami. Wartości są tekstem („35”, „2k6”, „—”). Karta zachowuje też
pola spoza szablonu (np. dopisane na innym komputerze). Zapis sprawdza wersję pliku. Tylko stdlib.
"""
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from . import session as _session
from .campaigns import image_stem
from .session_plans import VersionConflict, read_document, version_of, write_document
from .session_plans import _write as write_checked

CARD_CATEGORIES = ("postacie_graczy", "npc", "przeciwnicy")   # hasła, które mają karty

# (skrót, pełna nazwa); pole życia - do okna walki
TEMPLATES = {
    "warhammer": ([("WW", "Walka Wręcz"), ("US", "Umiejętności Strzeleckie"), ("S", "Siła"), ("Wt", "Wytrzymałość"),
                   ("I", "Inicjatywa"), ("Zw", "Zwinność"), ("Zr", "Zręczność"), ("Int", "Inteligencja"),
                   ("SW", "Siła Woli"), ("Ogd", "Ogłada"), ("Żyw", "Żywotność"), ("Szyb", "Szybkość")], "Żyw"),
    "fallout": ([("S", "Siła"), ("P", "Percepcja"), ("E", "Wytrzymałość"), ("C", "Charyzma"), ("I", "Inteligencja"),
                 ("A", "Zwinność"), ("L", "Szczęście"), ("PŻ", "Punkty życia"), ("Obr", "Obrona"),
                 ("Ini", "Inicjatywa"), ("Pancerz", "Odporność na obrażenia")], "PŻ"),
    "dragonbane": ([("SIŁ", "Siła"), ("BC", "Budowa ciała"), ("ZRĘ", "Zręczność"), ("INT", "Inteligencja"),
                    ("WOL", "Wola"), ("CHA", "Charyzma"), ("PŻ", "Punkty życia"), ("PW", "Punkty woli"),
                    ("Ruch", "Ruch"), ("Pancerz", "Pancerz")], "PŻ"),
}
GENERIC = ([("PŻ", "Punkty życia"), ("Pancerz", "Pancerz"), ("Ini", "Inicjatywa"), ("Ruch", "Ruch"),
            ("Atak", "Atak"), ("Obrona", "Obrona")], "PŻ")


class CardError(ValueError):
    pass


@dataclass
class Template:
    fields: list[tuple[str, str]]
    life: str = ""
    version: str = ""
    custom: bool = False

    def to_dict(self) -> dict:
        return {"fields": [{"key": k, "label": label} for k, label in self.fields], "life": self.life,
                "version": self.version, "custom": self.custom}


@dataclass
class Card:
    name: str
    stats: dict[str, str] = field(default_factory=dict)
    notes: str = ""
    version: str = ""


def campaign_dir(key: str) -> Path:
    return Path(_session.TXT_DIR) / "kampanie" / key


def template_path(key: str) -> Path:
    return campaign_dir(key) / "karta-szablon.toml"


def card_path(key: str, name: str) -> Path:
    return campaign_dir(key) / "karty" / f"{image_stem(name)}.md"


def default_template(system: str) -> Template:
    lowered = system.casefold()
    for word, (fields, life) in TEMPLATES.items():
        if word in lowered:
            return Template(list(fields), life)
    return Template(list(GENERIC[0]), GENERIC[1])


def load_template(key: str, system: str) -> Template:
    path = template_path(key)
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default_template(system)
    except (OSError, tomllib.TOMLDecodeError):
        return Template(default_template(system).fields, default_template(system).life, version_of(path), True)
    fields = [(str(f[0]), str(f[1]) if len(f) > 1 else str(f[0])) for f in data.get("pola", [])
              if isinstance(f, list) and f and str(f[0]).strip()]
    return Template(fields, str(data.get("zycie", "")), version_of(path), True)


def parse_template_text(text: str) -> list[tuple[str, str]]:
    """Linie „SKRÓT - Pełna nazwa” (albo samo „SKRÓT”) z okna ustawień kampanii."""
    fields, seen = [], set()
    for line in text.splitlines():
        key, _, label = line.partition(" - ") if " - " in line else line.partition("=")
        key, label = key.strip(), label.strip() or key.strip()
        if key and key.casefold() not in seen:
            seen.add(key.casefold())
            fields.append((key, label))
    return fields


def save_template(key: str, fields: list[tuple[str, str]], life: str, expected: str | None) -> str:
    if not fields:
        raise CardError("Szablon karty potrzebuje co najmniej jednego pola.")
    if life and life not in [k for k, _ in fields]:
        raise CardError(f"Pole punktów życia „{life}” nie jest w szablonie.")
    lines = ["# Szablon karty kampanii (pola statystyk): [skrót, pełna nazwa]; zycie = pole punktów życia",
             "pola = ["] + [f"    [{_q(k)}, {_q(label)}]," for k, label in fields] + ["]", f"zycie = {_q(life)}", ""]
    return write_checked(template_path(key), "\n".join(lines), expected)


def _q(text: str) -> str:
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def load_card(key: str, name: str) -> Card:
    path = card_path(key, name)
    if not path.is_file():
        return Card(name)
    meta, body = read_document(path.read_text(encoding="utf-8"))
    stats = {str(p[0]): str(p[1]) for p in meta.get("statystyki", []) if isinstance(p, list) and len(p) == 2}
    return Card(name, stats, body, version_of(path))


def save_card(key: str, name: str, stats: dict[str, str], notes: str, expected: str) -> str:
    """Zapis karty; puste wartości odpadają. Pusta karta = plik usunięty."""
    path = card_path(key, name)
    clean = [[str(k).strip(), str(v).strip()] for k, v in stats.items() if str(k).strip() and str(v).strip()]
    if not clean and not notes.strip():
        if version_of(path) != expected:
            raise VersionConflict(f"Karta {name} zmieniła się w międzyczasie (np. synchronizacja).")
        path.unlink(missing_ok=True)
        return ""
    return write_checked(path, write_document({"nazwa": name, "statystyki": clean}, notes), expected)


def summary(card: Card, template: Template) -> list[dict]:
    """Wypełnione pola w kolejności szablonu (potem pola spoza szablonu) - do kart w trybie sesji."""
    known = [k for k, _ in template.fields]
    labels = dict(template.fields)
    order = known + [k for k in card.stats if k not in known]
    return [{"key": k, "label": labels.get(k, k), "value": card.stats[k], "life": k == template.life}
            for k in order if card.stats.get(k)]
