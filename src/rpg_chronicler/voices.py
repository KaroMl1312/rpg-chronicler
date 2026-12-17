"""Rozpoznawanie mówców po głosie: odciski głosu sesji, profile głosów kampanii i dopasowanie.

Odcisk głosu (wektor z modelu wespeaker ResNet34-LM, przez pyannote albo onnxruntime) liczy `transcription/voiceprints.py` i zapisuje
w `<sesja>.glosy.json` obok transkrypcji. Ten moduł (tylko biblioteka standardowa, używa go też GUI)
buduje profile z sesji tej samej kampanii, które mają nazwanych mówców, i podpowiada imiona.
Profile da się poprawić w zakładce Kampanie → Głosy: zmiana nazwy (np. imię gracza → jego postać) i pominięcie
nazwy - zapisane w małym pliku kampanii `kampanie/<K>/glosy.toml` (pliki sesji zostają bez zmian).

Progi dobrane na nazwanych sesjach użytkownika (test „każda sesja na podstawie pozostałych”):
podpowiedź „pewna” była trafna w ok. 96% przypadków, „możliwa” w ok. 78%.
"""
import difflib
import json
import math
import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from . import session as _session
from .campaigns import Campaign, campaign_key
from .session import Session, list_sessions
from .transcript import load_speaker_mapping

FORMAT_VERSION = 1
EMBEDDING_MODEL = "pyannote/wespeaker-voxceleb-resnet34-LM"

CONFIDENT_SCORE = 0.65    # podobieństwo do najbliższego znanego odcisku
CONFIDENT_MARGIN = 0.10   # przewaga nad drugim kandydatem
HINT_SCORE = 0.50         # poniżej - nie podpowiadamy wcale
FUZZY_NAME_RATIO = 0.85   # „Krzystof” i „Krzysztof” to ta sama postać (literówki w nazwach mówców)
GAME_MASTER = "MG"
OVERRIDES_FILE = "glosy.toml"


@dataclass(frozen=True)
class Voiceprint:
    vector: tuple[float, ...]   # znormalizowany (długość 1)
    seconds: float              # ile mowy posłużyło do policzenia odcisku


@dataclass(frozen=True)
class Suggestion:
    name: str
    score: float                # podobieństwo 0..1 (do wyświetlenia jako %)
    confident: bool
    alternatives: tuple[tuple[str, float], ...] = ()


# --- zapis i odczyt ---

def voices_path(session: Session) -> str:
    return os.path.splitext(session.txt_path)[0] + ".glosy.json"


def save_voiceprints(path: str, voiceprints: dict[str, Voiceprint]) -> None:
    data = {
        "version": FORMAT_VERSION,
        "model": EMBEDDING_MODEL,
        "mowcy": {spk: {"wektor": [round(x, 5) for x in vp.vector], "sekundy": round(vp.seconds, 1)}
                  for spk, vp in voiceprints.items()},
    }
    tmp_path = path + ".part"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    os.replace(tmp_path, path)


def load_voiceprints(path: str) -> dict[str, Voiceprint]:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if data.get("model") != EMBEDDING_MODEL:
            return {}  # odciski z innego modelu są nieporównywalne
        return {spk: Voiceprint(_normalized(item["wektor"]), float(item.get("sekundy", 0)))
                for spk, item in data.get("mowcy", {}).items()}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def has_voiceprints(session: Session) -> bool:
    return os.path.exists(voices_path(session))


# --- nazwy ---

class NameResolver:
    """Ujednolica nazwy mówców w kampanii: wielkość liter, literówki, gracz → jego postać."""

    def __init__(self, campaign: Campaign):
        self.canonical: list[str] = [GAME_MASTER, *campaign.player_characters]
        self.players = {player.casefold(): name for name, player in campaign.player_characters.items() if player}

    def resolve(self, name: str) -> str:
        name = name.strip()
        if name.casefold() in self.players:
            return self.players[name.casefold()]
        for known in self.canonical:
            if name.casefold() == known.casefold() or \
                    difflib.SequenceMatcher(None, name.casefold(), known.casefold()).ratio() >= FUZZY_NAME_RATIO:
                return known
        self.canonical.append(name)
        return name


# --- poprawki profili (zakładka Kampanie → Głosy) ---

class VoicesError(ValueError):
    pass


@dataclass
class Overrides:
    renames: dict[str, str] = field(default_factory=dict)   # nazwa z sesji -> nazwa profilu
    hidden: list[str] = field(default_factory=list)          # nazwy, których nie podpowiadamy

    def target(self, name: str) -> str:
        for source, target in self.renames.items():
            if source.casefold() == name.casefold():
                return target
        return name

    def is_hidden(self, name: str) -> bool:
        return any(h.casefold() == name.casefold() for h in self.hidden)


def overrides_path(key: str) -> Path:
    return Path(_session.TXT_DIR) / "kampanie" / key / OVERRIDES_FILE


def load_overrides(key: str) -> tuple[Overrides, str]:
    """(poprawki, wersja pliku); brak pliku = brak poprawek, uszkodzony plik = brak poprawek."""
    from .session_plans import version_of
    file = overrides_path(key)
    try:
        data = tomllib.loads(file.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return Overrides(), version_of(file)
    renames = data.get("nazwy", {})
    hidden = data.get("pomijane", [])
    return Overrides(
        {str(k).strip(): str(v).strip() for k, v in renames.items() if str(k).strip() and str(v).strip()}
        if isinstance(renames, dict) else {},
        [str(h).strip() for h in hidden if str(h).strip()] if isinstance(hidden, list) else [],
    ), version_of(file)


def _overrides_text(overrides: Overrides) -> str:
    q = lambda text: json.dumps(text, ensure_ascii=False)   # napis JSON jest poprawnym napisem TOML
    lines = ["# Głosy graczy (rpg-chronicler): zmiany nazw profili i nazwy, których okno nie podpowiada",
             "pomijane = [" + ", ".join(q(h) for h in overrides.hidden) + "]", "", "[nazwy]"]
    lines += [f"{q(source)} = {q(target)}" for source, target in sorted(overrides.renames.items())]
    return "\n".join(lines) + "\n"


def change_overrides(key: str, change) -> Overrides:
    """Wczytuje poprawki, zmienia je i zapisuje; przy zmianie pliku w międzyczasie (synchronizacja) próbuje znowu."""
    from .session_plans import VersionConflict, _write
    for _ in range(3):
        overrides, version = load_overrides(key)
        change(overrides)
        try:
            _write(overrides_path(key), _overrides_text(overrides), version)
            return overrides
        except VersionConflict:
            continue
    raise VoicesError("Plik głosów ciągle się zmienia (synchronizacja?) - spróbuj za chwilę.")


def rename_profile(key: str, name: str, new_name: str) -> Overrides:
    """Profil `name` (z wszystkimi nazwami, które już do niego prowadzą) odtąd nazywa się `new_name`."""
    new_name = new_name.strip()
    if not new_name:
        raise VoicesError("Podaj nową nazwę.")

    def change(o: Overrides):
        for source, target in list(o.renames.items()):
            if target.casefold() == name.casefold():
                o.renames[source] = new_name
        if not any(s.casefold() == name.casefold() for s in o.renames):
            o.renames[name] = new_name
        o.renames = {s: t for s, t in o.renames.items() if s.casefold() != t.casefold()}
    return change_overrides(key, change)


def restore_names(key: str, name: str) -> Overrides:
    """Cofa zmiany nazw prowadzące do profilu `name` - wraca podział jak w plikach sesji."""
    def change(o: Overrides):
        o.renames = {s: t for s, t in o.renames.items() if t.casefold() != name.casefold()}
    return change_overrides(key, change)


def set_hidden(key: str, name: str, hidden: bool) -> Overrides:
    def change(o: Overrides):
        o.hidden = [h for h in o.hidden if h.casefold() != name.casefold()] + ([name] if hidden else [])
    return change_overrides(key, change)


# --- profile i dopasowanie ---

def _labelled_prints(campaign: Campaign, overrides: Overrides, exclude: str | None, sessions: list[Session] | None):
    """(nazwa z sesji po ujednoliceniu, nazwa profilu, sesja, odcisk) dla nazwanych sesji kampanii."""
    resolver = NameResolver(campaign)
    for session in sessions if sessions is not None else list_sessions():
        if session.name == exclude or campaign_key(session.name) != campaign.key or not session.has_speakers:
            continue
        mapping = load_speaker_mapping(session.txt_path)
        for spk, voiceprint in load_voiceprints(voices_path(session)).items():
            if mapping.get(spk, "").strip():
                source = resolver.resolve(mapping[spk])
                target = overrides.target(source)
                yield source, resolver.resolve(target) if target != source else source, session.name, voiceprint


def campaign_profiles(campaign: Campaign, exclude: str | None = None,
                      sessions: list[Session] | None = None) -> dict[str, list[Voiceprint]]:
    """Imię -> odciski głosu z nazwanych sesji tej kampanii (bez sesji `exclude` i nazw pominiętych)."""
    overrides, _ = load_overrides(campaign.key)
    profiles: dict[str, list[Voiceprint]] = {}
    for _source, name, _session_name, voiceprint in _labelled_prints(campaign, overrides, exclude, sessions):
        if not overrides.is_hidden(name):
            profiles.setdefault(name, []).append(voiceprint)
    return profiles


def profile_list(campaign: Campaign, sessions: list[Session] | None = None) -> list[dict]:
    """Profile głosów kampanii do zakładki „Głosy”: nazwa, sesje, czas mowy, nazwy z sesji, pominięty."""
    overrides, _ = load_overrides(campaign.key)
    found: dict[str, dict] = {}
    for source, name, session_name, voiceprint in _labelled_prints(campaign, overrides, None, sessions):
        item = found.setdefault(name, {"name": name, "sessions": [], "seconds": 0.0, "sources": []})
        if session_name not in item["sessions"]:
            item["sessions"].append(session_name)
        item["seconds"] += voiceprint.seconds
        if source != name and source not in item["sources"]:
            item["sources"].append(source)
    characters = {n.casefold() for n in [GAME_MASTER, *campaign.player_characters]}
    for item in found.values():
        item["seconds"] = round(item["seconds"])
        item["hidden"] = overrides.is_hidden(item["name"])
        item["character"] = item["name"].casefold() in characters
    return sorted(found.values(), key=lambda i: (i["hidden"], not i["character"], -len(i["sessions"]), i["name"].casefold()))


def learning_candidates(campaign: Campaign, sessions: list[Session] | None = None) -> list[Session]:
    """Nazwane sesje kampanii z nagraniem, dla których nie policzono jeszcze odcisków głosu."""
    return [s for s in (sessions if sessions is not None else list_sessions())
            if campaign_key(s.name) == campaign.key and s.has_speakers and s.audio_path and not has_voiceprints(s)]


def suggest(voiceprints: dict[str, Voiceprint], profiles: dict[str, list[Voiceprint]]) -> dict[str, Suggestion]:
    """Podpowiedzi imion dla mówców sesji. Kilka etykiet może dostać to samo imię (diaryzacja dzieli osoby)."""
    if not profiles:
        return {}
    suggestions = {}
    for spk, voiceprint in voiceprints.items():
        nearest, combined = {}, {}
        for name, prints in profiles.items():
            nearest[name] = max(_dot(voiceprint.vector, p.vector) for p in prints)
            combined[name] = (nearest[name] + _dot(voiceprint.vector, _mean(prints))) / 2
        ranked_nearest = sorted(nearest.values(), reverse=True)
        best_name = max(nearest, key=nearest.get)
        margin = ranked_nearest[0] - (ranked_nearest[1] if len(ranked_nearest) > 1 else 0.0)
        confident = ranked_nearest[0] >= CONFIDENT_SCORE and margin >= CONFIDENT_MARGIN

        ranked = sorted(combined.items(), key=lambda item: -item[1])
        name, score = (best_name, combined[best_name]) if confident else ranked[0]
        if not confident and score < HINT_SCORE:
            continue
        alternatives = tuple((n, round(s, 3)) for n, s in ranked if n != name)[:2]
        suggestions[spk] = Suggestion(name, round(max(0.0, score), 3), confident, alternatives)
    return suggestions


def suggest_for_session(session: Session, sessions: list[Session] | None = None) -> dict[str, Suggestion]:
    voiceprints = load_voiceprints(voices_path(session))
    if not voiceprints:
        return {}
    return suggest(voiceprints, campaign_profiles(session.campaign, exclude=session.name, sessions=sessions))


def _normalized(vector) -> tuple[float, ...]:
    length = math.sqrt(sum(x * x for x in vector)) or 1.0
    return tuple(float(x) / length for x in vector)


def _dot(a, b) -> float:
    return sum(x * y for x, y in zip(a, b))


def _mean(prints: list[Voiceprint]) -> tuple[float, ...]:
    """Średni odcisk ważony czasem mowy (znormalizowany)."""
    total = sum(p.seconds for p in prints) or len(prints)
    size = len(prints[0].vector)
    mean = [0.0] * size
    for p in prints:
        weight = (p.seconds or 1.0) / total
        for i, x in enumerate(p.vector):
            mean[i] += weight * x
    return _normalized(mean)
