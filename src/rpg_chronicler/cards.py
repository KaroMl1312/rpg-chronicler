"""Karty haseł kampanii: statystyki, sekcje i opis postaci graczy, BN-ów i przeciwników.

Pliki w folderze transkrypcji (synchronizowane dwukierunkowo, storage/campaign_sync), każda karta osobno:
    kampanie/<Kampania>/karty/<nazwa_hasła>.md      nagłówek TOML (statystyki, sekcje) + opis/notatki Markdown
    kampanie/<Kampania>/karta-szablon.toml          szablon kart (pola, pole życia, sekcje, pola w oknie walki)
    kampanie/<Kampania>/karta-szablon-bn.toml       opcjonalny osobny szablon dla BN-ów i przeciwników
    kampanie/<Kampania>/karta-szablon-potwor.toml   opcjonalny szablon potworów (karta BN-a/przeciwnika z
                                                    `szablon = "potwor"`): tabela ataków, rozmiar, tury w rundzie
Bez pliku szablonu karta ma ogólne pola - pola swojego systemu użytkownik wpisuje w szablonie kampanii (statystyki
i zasady konkretnych systemów RPG nie należą do programu). Wartości są tekstem („35”, „2k6”, „—”). Karta zachowuje
też pola spoza szablonu (np. dopisane na innym komputerze). Zapis sprawdza wersję pliku. Tylko stdlib.

Sekcje karty włącza szablon (`sekcje`): umiejętności (nazwa + wartość), zdolności (nazwy), broń (nazwa, umiejętność,
obrażenia - wyświetlane z dodanym polem modyfikatora obrażeń z szablonu), wyposażenie i inne (tekst). Program nie
zawiera statystyk ani zasad żadnego systemu - pola osobnego szablonu przychodzą z danych kampanii użytkownika.
"""
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from . import session as _session
from .campaigns import image_stem
from .session_plans import VersionConflict, read_document, version_of, write_document
from .session_plans import _write as write_checked

CARD_CATEGORIES = ("postacie_graczy", "npc", "przeciwnicy")   # hasła, które mają karty
NPC_CATEGORIES = ("npc", "przeciwnicy")                          # mogą mieć osobny szablon (karta-szablon-bn.toml)
SECTIONS = {"umiejetnosci": "Umiejętności", "zdolnosci": "Zdolności", "bron": "Broń", "ataki": "Tabela ataków",
            "wyposazenie": "Wyposażenie", "inne": "Inne"}
KINDS = ("", "bn", "potwor")    # "" = szablon główny, "bn" = BN-i i przeciwnicy, "potwor" = karty przełączone na potwora
TEMPLATE_FILES = {"": "karta-szablon.toml", "bn": "karta-szablon-bn.toml", "potwor": "karta-szablon-potwor.toml"}

# (skrót, pełna nazwa), pole życia - ogólny szablon; pól konkretnych systemów RPG program nie zawiera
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
    mod: str = ""                                          # pole modyfikatora obrażeń (doliczane do broni)
    combat: list[str] = field(default_factory=list)        # pola pokazywane przy uczestniku w oknie walki
    sections: list[str] = field(default_factory=list)      # klucze z SECTIONS
    kind: str = ""
    size: str = ""                                         # pole rozmiaru → wielkość znacznika na mapce walki
    sizes: list[tuple[str, int]] = field(default_factory=list)   # (wartość pola, kratki), np. („Duży”, 2)
    turns: str = ""                                        # pole liczby tur w rundzie (liczba albo „PG-1 (min. 1)”)

    def to_dict(self) -> dict:
        return {"fields": [{"key": k, "label": label} for k, label in self.fields], "life": self.life,
                "version": self.version, "custom": self.custom, "mod": self.mod, "combat": self.combat,
                "sections": self.sections, "kind": self.kind, "size": self.size,
                "sizes": [{"label": v, "tiles": n} for v, n in self.sizes], "turns": self.turns}


@dataclass
class Card:
    name: str
    stats: dict[str, str] = field(default_factory=dict)
    notes: str = ""                                                    # opis / notatki (Markdown, treść pliku)
    version: str = ""
    skills: list[tuple[str, str]] = field(default_factory=list)        # (nazwa, wartość)
    abilities: list[str] = field(default_factory=list)
    weapons: list[tuple[str, str, str]] = field(default_factory=list)  # (nazwa, umiejętność, obrażenia)
    equipment: str = ""
    other: str = ""
    attacks: list[tuple[str, str]] = field(default_factory=list)       # tabela ataków: (nazwa, opis Markdown)
    kind: str = ""                                                     # "potwor" = karta używa szablonu potworów

    def empty(self) -> bool:
        return not (any(v.strip() for v in self.stats.values()) or self.notes.strip() or self.skills or self.attacks
                    or self.abilities or self.weapons or self.equipment.strip() or self.other.strip())


def campaign_dir(key: str) -> Path:
    return Path(_session.TXT_DIR) / "kampanie" / key


def template_path(key: str, kind: str = "") -> Path:
    if kind not in KINDS:
        raise CardError(f"Nieznany rodzaj szablonu: {kind}")
    return campaign_dir(key) / TEMPLATE_FILES[kind]


def card_path(key: str, name: str) -> Path:
    return campaign_dir(key) / "karty" / f"{image_stem(name)}.md"


def default_template(system: str = "") -> Template:
    """Szablon bez pliku kampanii: ogólne pola, niezależnie od systemu."""
    return Template(list(GENERIC[0]), GENERIC[1])


def _strings(data: dict, name: str) -> list[str]:
    value = data.get(name, [])
    return [str(x) for x in value if str(x).strip()] if isinstance(value, list) else []


def load_template(key: str, system: str, kind: str = "") -> Template:
    """Szablon kampanii; `kind="bn"` bez własnego pliku = kopia szablonu głównego (do założenia osobnego)."""
    path = template_path(key, kind)
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        if kind:
            base = load_template(key, system, "bn" if kind == "potwor" else "")
            return Template(base.fields, base.life, "", False, base.mod, base.combat, base.sections, kind)
        return default_template(system)
    except (OSError, tomllib.TOMLDecodeError):
        base = default_template(system)
        return Template(base.fields, base.life, version_of(path), True, kind=kind)
    fields = [(str(f[0]), str(f[1]) if len(f) > 1 else str(f[0])) for f in data.get("pola", [])
              if isinstance(f, list) and f and str(f[0]).strip()]
    sizes = []
    for item in data.get("rozmiary", []) if isinstance(data.get("rozmiary"), list) else []:
        if isinstance(item, list) and len(item) == 2 and str(item[0]).strip():
            try:
                sizes.append((str(item[0]).strip(), max(1, min(10, int(item[1])))))
            except (TypeError, ValueError):
                continue
    return Template(fields, str(data.get("zycie", "")), version_of(path), True, str(data.get("mod_obrazen", "")),
                    _strings(data, "walka"), [x for x in _strings(data, "sekcje") if x in SECTIONS], kind,
                    str(data.get("rozmiar", "")), sizes, str(data.get("tury", "")))


def template_for(key: str, system: str, category: str, card_kind: str = "") -> Template:
    """Szablon karty hasła: potwór (karta przełączona na szablon potworów), potem osobny szablon BN-ów i przeciwników,
    jeśli kampania go założyła; postacie graczy zawsze główny."""
    if category in NPC_CATEGORIES:
        if card_kind == "potwor" and template_path(key, "potwor").is_file():
            return load_template(key, system, "potwor")
        if template_path(key, "bn").is_file():
            return load_template(key, system, "bn")
    return load_template(key, system)


def parse_sizes(text: str) -> list[tuple[str, int]]:
    """Linie „Duży = 2” (wartość pola rozmiaru = kratki znacznika) z okna szablonu."""
    sizes = []
    for line in text.splitlines():
        label, _, tiles = line.rpartition("=")
        try:
            if label.strip():
                sizes.append((label.strip(), max(1, min(10, int(tiles.strip())))))
        except ValueError:
            continue
    return sizes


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


def save_template(key: str, fields: list[tuple[str, str]], life: str, expected: str | None, *, kind: str = "",
                  mod: str = "", combat: list[str] | None = None, sections: list[str] | None = None, size: str = "",
                  sizes: list[tuple[str, int]] | None = None, turns: str = "") -> str:
    if not fields:
        raise CardError("Szablon karty potrzebuje co najmniej jednego pola.")
    keys = [k for k, _ in fields]
    for label, value in (("punktów życia", life), ("modyfikatora obrażeń", mod), ("rozmiaru", size),
                         ("liczby tur", turns)):
        if value and value not in keys:
            raise CardError(f"Pole {label} „{value}” nie jest w szablonie.")
    combat = [k for k in (combat or []) if k in keys]
    sections = [x for x in (sections or []) if x in SECTIONS]
    lines = ["# Szablon karty kampanii: pola = [skrót, pełna nazwa]; zycie = pole punktów życia;",
             "# mod_obrazen = pole doliczane do obrażeń broni; walka = pola przy uczestniku walki; sekcje karty",
             "pola = ["] + [f"    [{_q(k)}, {_q(label)}]," for k, label in fields] + ["]",
             f"zycie = {_q(life)}", f"mod_obrazen = {_q(mod)}",
             "walka = [" + ", ".join(_q(k) for k in combat) + "]",
             "sekcje = [" + ", ".join(_q(x) for x in sections) + "]",
             f"rozmiar = {_q(size)}", "rozmiary = [" + ", ".join(f"[{_q(v)}, {int(n)}]" for v, n in sizes or []) + "]",
             f"tury = {_q(turns)}", ""]
    return write_checked(template_path(key, kind), "\n".join(lines), expected)


def delete_template(key: str, kind: str) -> None:
    """Usuwa osobny szablon BN-ów albo potworów (wtedy obowiązuje główny / BN-ów)."""
    if kind:
        template_path(key, kind).unlink(missing_ok=True)


def _q(text: str) -> str:
    return '"' + str(text).replace("\\", "\\\\").replace('"', '\\"') + '"'


def _rows(value, keys: tuple[str, ...]) -> list[tuple[str, ...]]:
    """Wiersze tabeli z pliku (listy) albo z okna (słowniki o kluczach `keys`); puste wiersze odpadają."""
    rows = []
    for item in value if isinstance(value, list) else []:
        cells = [item.get(k, "") for k in keys] if isinstance(item, dict) else \
            list(item) if isinstance(item, (list, tuple)) else [item]
        cells = tuple(str(x).strip() for x in cells[:len(keys)]) + ("",) * max(0, len(keys) - len(cells))
        if any(cells):
            rows.append(cells)
    return rows


SKILL_KEYS = ("name", "value")
WEAPON_KEYS = ("name", "skill", "damage")
ATTACK_KEYS = ("name", "description")


def load_card(key: str, name: str) -> Card:
    path = card_path(key, name)
    if not path.is_file():
        return Card(name)
    meta, body = read_document(path.read_text(encoding="utf-8"))
    stats = {str(p[0]): str(p[1]) for p in meta.get("statystyki", []) if isinstance(p, list) and len(p) == 2}
    kind = str(meta.get("szablon", ""))
    return Card(name, stats, body, version_of(path), _rows(meta.get("umiejetnosci"), SKILL_KEYS),
                _strings(meta, "zdolnosci"), _rows(meta.get("bron"), WEAPON_KEYS),
                str(meta.get("wyposazenie", "")), str(meta.get("inne", "")), _rows(meta.get("ataki"), ATTACK_KEYS),
                kind if kind in KINDS else "")


def save_card(key: str, name: str, stats: dict[str, str], notes: str, expected: str, *, skills=None, abilities=None,
              weapons=None, equipment: str = "", other: str = "", attacks=None, kind: str = "") -> str:
    """Zapis karty; puste wartości i wiersze odpadają. Pusta karta = plik usunięty."""
    path = card_path(key, name)
    card = Card(name, {str(k).strip(): str(v).strip() for k, v in stats.items() if str(k).strip() and str(v).strip()},
                notes, "", _rows(skills, SKILL_KEYS), [str(a).strip() for a in abilities or [] if str(a).strip()],
                _rows(weapons, WEAPON_KEYS), str(equipment or ""), str(other or ""), _rows(attacks, ATTACK_KEYS),
                kind if kind in KINDS else "")
    if card.empty() and not card.kind:
        if version_of(path) != expected:
            raise VersionConflict(f"Karta {name} zmieniła się w międzyczasie (np. synchronizacja).")
        path.unlink(missing_ok=True)
        return ""
    meta = {"nazwa": name, "statystyki": [[k, v] for k, v in card.stats.items()]}
    if card.kind:
        meta["szablon"] = card.kind
    if card.attacks:
        meta["ataki"] = [list(r) for r in card.attacks]
    if card.skills:
        meta["umiejetnosci"] = [list(r) for r in card.skills]
    if card.abilities:
        meta["zdolnosci"] = card.abilities
    if card.weapons:
        meta["bron"] = [list(r) for r in card.weapons]
    if card.equipment.strip():
        meta["wyposazenie"] = card.equipment.strip()
    if card.other.strip():
        meta["inne"] = card.other.strip()
    return write_checked(path, write_document(meta, notes), expected)


def list_cards(key: str) -> list[str]:
    """Nazwy haseł z zapisaną kartą (do „Kopiuj z karty…”)."""
    folder = campaign_dir(key) / "karty"
    names = []
    for path in sorted(folder.glob("*.md")) if folder.is_dir() else []:
        try:
            meta, _ = read_document(path.read_text(encoding="utf-8"))
        except OSError:
            continue
        names.append(str(meta.get("nazwa") or path.stem))
    return sorted(names, key=str.casefold)


def damage_with_mod(damage: str, mod: str) -> str:
    """Obrażenia broni z doliczonym modyfikatorem: („2k8”, „+k4”) → „2k8+k4”; „—”/puste = bez zmian."""
    damage, mod = damage.strip(), mod.strip()
    if not damage or not mod or mod in ("—", "-", "–", "0", "+0"):
        return damage
    return damage + (mod if mod[0] in "+-−" else "+" + mod)


def size_tiles(card: Card, template: Template) -> int | None:
    """Wielkość znacznika (kratki) z pola rozmiaru wg tabeli szablonu („Duży” → 2); None = nie dotyczy."""
    value = card.stats.get(template.size, "").strip().casefold() if template.size else ""
    return next((n for label, n in template.sizes if label.casefold() == value), None) if value else None


def summary(card: Card, template: Template) -> list[dict]:
    """Wypełnione pola w kolejności szablonu (potem pola spoza szablonu) - do kart w trybie sesji."""
    known = [k for k, _ in template.fields]
    labels = dict(template.fields)
    order = known + [k for k in card.stats if k not in known]
    return [{"key": k, "label": labels.get(k, k), "value": card.stats[k], "life": k == template.life}
            for k in order if card.stats.get(k)]


def view(card: Card, template: Template) -> dict:
    """Karta do pokazania (tryb sesji, okno walki): pola, sekcje, broń z obrażeniami po modyfikatorze."""
    mod = card.stats.get(template.mod, "") if template.mod else ""
    labels = dict(template.fields)
    return {"stats": summary(card, template), "skills": [{"name": n, "value": v} for n, v in card.skills],
            "abilities": card.abilities, "equipment": card.equipment, "other": card.other,
            "weapons": [{"name": n, "skill": s, "damage": d, "total": damage_with_mod(d, mod)}
                        for n, s, d in card.weapons],
            "combat": [{"key": k, "label": labels.get(k, k), "value": card.stats[k]}
                       for k in template.combat if card.stats.get(k)],
            "attacks": [{"n": i, "name": n, "description": d} for i, (n, d) in enumerate(card.attacks, 1)],
            "die": f"k{len(card.attacks)}" if card.attacks else "",
            "turns": card.stats.get(template.turns, "") if template.turns else "",
            "size": size_tiles(card, template), "kind": card.kind}
