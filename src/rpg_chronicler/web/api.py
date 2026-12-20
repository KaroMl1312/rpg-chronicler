"""Dane dla nowego okna: sesje, transkrypcje, kroniki, ustawienia i klucze - jako słowniki gotowe do JSON-a.

Bez HTTP i bez GTK, więc testowane zwykłym pytestem. Kroniki zamieniamy na HTML biblioteką markdown (jest w .venv);
tekst od AI jest najpierw escapowany, żeby nie mógł wstawić do okna własnego HTML-a.
"""
import os
import re

from .. import chronicle, envfile, music, notes, pdf_bookmarks, session_plans, settings
from ..campaigns import campaign_key
from ..config import (CAMPAIGN_MEMORY, CHRONICLE_BRIEF, CHRONICLE_QUOTES, CHRONICLE_TWO_STEP, CLAUDE_CODE_MODEL,
                      DIARIZATION_ENGINE, GLOSSARY_PROPOSALS, LLM_PROVIDER, MODEL_SIZE, RCLONE_AUDIO_REMOTE,
                      RECORDING_FILTER, RECORDING_FILTER_DEFAULT, RECORDING_UPLOAD,
                      RCLONE_SUMMARY_REMOTE, RCLONE_TXT_REMOTE, WHISPER_CPU_THREADS, WHISPER_NAME_HINTS, WHISPER_VAD)
from ..maintenance import backup
from . import environment
from .text import (campaign_filter_options, format_timestamp, has_speaker_labels, session_campaign, session_stage,
                        transcript_blocks)
from .. import session as session_module
from ..session import Session, SessionNotFound, list_sessions
from ..version import VERSION, changelog

PROVIDERS = [("claude-code", "Claude Code (plan Pro/Max)"), ("anthropic", "Claude API (płatne)"), ("gemini", "Gemini")]
SPEAKER_COLORS = 8  # liczba kolorów mówców w style.css (.mowca-0 … .mowca-7)


def markdown_html(text: str) -> str:
    import markdown
    # Bez „<” tekst nie wstawi znaczników; „>” zostaje, bo w Markdown oznacza cytat
    return markdown.markdown(text.replace("&", "&amp;").replace("<", "&lt;"), extensions=["sane_lists"])


_LIST_ITEM = re.compile(r"[-*+]\s|\d+[.)]\s")
_BLOCK_START = re.compile(r"[-*+]\s|\d+[.)]\s|#{1,6}\s|>")


def _keep_layout(text: str) -> str:
    """Notatki MG pisane jak w zwykłym edytorze: wcięcia tabem/spacjami zostają wcięciami (a nie blokiem kodu),
    a lista albo nagłówek zaczyna się bez pustej linii przed nim."""
    lines, previous = [], ""
    for line in text.replace("\r\n", "\n").split("\n"):
        stripped = line.lstrip(" \t")
        indent = line[:len(line) - len(stripped)]
        in_list = bool(_LIST_ITEM.match(previous.lstrip(" \t")))
        if stripped and _BLOCK_START.match(stripped) and previous.strip() and not in_list and not indent:
            lines.append("")  # lista/nagłówek tuż pod akapitem - Markdown wymaga pustej linii
        if indent and stripped and not (_LIST_ITEM.match(stripped) and in_list):
            # tab = dwie spacje „em”, spacja = twarda spacja: HTML ich nie zwija, a Markdown nie robi z nich kodu
            line = indent.replace("\t", "\u2003\u2003").replace(" ", "\u00a0") + stripped
        lines.append(line)
        previous = line if line.strip() else ""
    return "\n".join(lines)


def notes_html(text: str) -> str:
    """Notatki pisane przez MG (sceny, plan, punkty mapy, karty): każdy Enter to nowa linia, wcięcia zostają."""
    import markdown
    source = _keep_layout(text).replace("&", "&amp;").replace("<", "&lt;")
    return markdown.markdown(source, extensions=["sane_lists", "nl2br"])


def current_provider() -> str:
    return settings.load().get("ai.dostawca", LLM_PROVIDER)


def find_session(name: str) -> Session:
    sessions = list_sessions([name])
    if not sessions:
        raise SessionNotFound(f"Nie ma sesji {name}")
    return sessions[0]


# --- lista sesji ---

def session_item(session: Session) -> dict:
    stage, done = session_stage(session)
    return {"name": session.name, "campaign": session_campaign(session), "stage": stage, "done": done,
            "discord": chronicle.discord_state(session), "notes": session.has_notes and not session.has_transcript,
            "plan": session_plans.exists(session.name)}


def state() -> dict:
    sessions = list_sessions()
    return {
        "version": VERSION,
        "environment": environment.status(),
        "provider": current_provider(),
        "ai": settings.ai_enabled(),
        "providers": [{"key": k, "label": label} for k, label in PROVIDERS],
        "sessions": [session_item(s) for s in sessions],
        "filters": [{"key": k, "label": label} for k, label in campaign_filter_options(sessions)],
        "folders": {"nagrania": session_module.AUDIO_DIR, "transkrypcje": session_module.TXT_DIR,
                    "kroniki": session_module.SUMMARY_DIR},
    }


# --- jedna sesja ---

def _provider_label(key: str) -> str:
    return dict(PROVIDERS).get(key, key)


def session_detail(name: str) -> dict:
    session = find_session(name)
    stage, done = session_stage(session)
    text = chronicle.read_chronicle(session) if session.has_summary else ""
    brief = chronicle.read_brief(session) if session.has_summary else ""
    quotes = chronicle.read_quotes(session) if session.has_summary else []
    sent = chronicle.discord_label(session)
    from_notes = session.has_notes and not session.has_transcript
    if from_notes:
        info = f"{session.system_name} · z notatek MG" + (
            " · notatki zmieniono po kronice - wygeneruj ponownie" if notes.chronicle_is_stale(session)
            else f" · {sent}" if sent else "")
    else:
        info = f"{session.system_name} · " + (sent or f"{_provider_label(current_provider())} przy ponownym "
                                                       "generowaniu")
    pdf = chronicle.pdf_path(session)
    key = campaign_key(session.name)
    from ..campaign_tools import memory
    return {
        "name": session.name,
        "campaign": key,
        "system": session.system_name,
        "date": chronicle.session_date_text(session),
        "stage": stage,
        "done": done,
        "audio": bool(session.audio_path),
        "has_transcript": session.has_transcript,
        "has_notes": session.has_notes,
        "from_notes": from_notes,
        "plan": session_plans.exists(session.name),
        "has_speakers": session.has_speakers,
        "has_summary": session.has_summary,
        "info": info,
        "title": chronicle.chronicle_title(text) if text else "",
        "chronicle_html": markdown_html(text) if text else "",
        "brief_html": markdown_html(brief) if brief else "",
        "brief_current": bool(brief) and chronicle.brief_is_current(session),
        "quotes": [{"text": q.text, "who": q.who, "start": q.start, "end": q.end,
                    "time": chronicle.format_quote_time(q)} for q in quotes],
        "pdf": os.path.exists(pdf),
        "pdf_current": os.path.exists(pdf) and chronicle.pdf_is_current(session),
        "discord": chronicle.discord_state(session),
        "discord_label": sent,
        # przed generowaniem kroniki okno pyta, jak w GTK: mówcy bez imion, niezatwierdzony stan kampanii
        "unnamed_speakers": session.has_transcript and not session.has_speakers and has_speaker_labels(session),
        "memory_warning": memory.unaccepted_warning(key, session.name) if key else None,
        "previous_versions": bool(text) and bool(chronicle.previous_versions(session)),
    }


def transcript(name: str) -> dict:
    """Wypowiedzi z kolorem mówcy (kolejność pierwszego pojawienia się) albo notatki MG jako HTML."""
    session = find_session(name)
    if not session.has_transcript:
        read = notes.read_notes(session) if session.has_notes else None
        return {"kind": "notatki" if read else "brak",
                "stale": bool(read) and session.has_summary and notes.chronicle_is_stale(session),
                "present": list(read.present) if read else [],
                "html": markdown_html(read.text) if read else ""}
    from ..transcript import load_speaker_mapping
    mapping = load_speaker_mapping(session.txt_path)
    colors: dict[str, int] = {}
    blocks = []
    content = session.load_transcript()
    for start, speaker, text in transcript_blocks(content, mapping):
        if speaker is not None and speaker not in colors:
            colors[speaker] = len(colors) % SPEAKER_COLORS
        blocks.append({"start": start, "time": format_timestamp(start), "speaker": speaker,
                       "color": colors.get(speaker), "text": text})
    from .recording_api import transcript_info   # import tutaj: recording_api korzysta z tego modułu
    return {"kind": "transkrypcja", "blocks": blocks, "speakers": list(colors), **transcript_info(session, content)}


# --- ustawienia ---

def _field(key, label, kind, default, hint="", options=None):
    values = settings.load()
    return {"key": key, "label": label, "kind": kind, "value": values.get(key, default), "hint": hint,
            "options": [{"key": k, "label": v} for k, v in options] if options else None}


def _microphone_field() -> dict:
    from . import record_api   # import tutaj: lista mikrofonów tylko przy otwieraniu ustawień
    options, chosen = record_api.device_options()
    field = _field("nagrywanie.mikrofon", "Mikrofon", "microphone", chosen,
                   "Mikrofony dostępne w systemie. „Nagraj próbkę” nagrywa kilka sekund z filtrem jak sesja - "
                   "próbka znika po zamknięciu ustawień", options)
    field["value"] = chosen
    return field


def settings_payload() -> dict:
    cpu = os.cpu_count() or 2
    whisper = [("small", "Small – szybki, wyraźnie mniej dokładny"), ("medium", "Medium – dobry kompromis dla polskiego"),
               ("large-v3-turbo", "Large v3 Turbo – ok. 2,5× szybszy od Medium"),
               ("large-v3", "Large v3 – najdokładniejszy, ok. 2,6× wolniejszy od Medium")]
    groups = [
        {"title": "Sztuczna inteligencja", "description": "Kto pisze kroniki i podpowiada, kim są mówcy.", "fields": [
            _field("ai.wylaczone", "Wyłącz AI (AI OFF)", "bool", False,
                   "Program działa bez zewnętrznych usług AI: znikają kroniki, skróty, cytaty, obrazki, pytania do "
                   "kronikarza itp. Transkrypcja i rozpoznawanie głosów działają dalej (lokalnie)"),
            _field("ai.dostawca", "Dostawca", "choice", LLM_PROVIDER, options=PROVIDERS),
            _field("ai.model_claude_code", "Model w Claude Code", "choice", CLAUDE_CODE_MODEL or "",
                   "Dotyczy tylko dostawcy Claude Code",
                   [("", "Domyślny dla konta"), ("sonnet", "Sonnet"), ("opus", "Opus"), ("haiku", "Haiku")]),
            _field("ai.propozycje_slownika", "Propozycje do słownika kampanii", "bool", GLOSSARY_PROPOSALS,
                   "Po każdej nowej kronice AI wypisuje nowe nazwy do zatwierdzenia"),
            _field("ai.skrot_kroniki", "Skrót kroniki", "bool", CHRONICLE_BRIEF,
                   "Po każdej nowej kronice AI streszcza ją w jednym akapicie"),
            _field("ai.cytaty", "Cytaty z sesji", "bool", CHRONICLE_QUOTES,
                   "Po cytacie każdej postaci i 2–3 najciekawsze wypowiedzi (PDF, Discord)"),
            _field("ai.kronika_etapami", "Kronika w dwóch krokach", "bool", CHRONICLE_TWO_STEP,
                   "Najpierw lista wydarzeń z każdych ~45 minut, potem kronika - mniej pominięć w długich sesjach"),
            _field("ai.pamiec_kampanii", "Pamięć kampanii", "bool", CAMPAIGN_MEMORY,
                   "Po każdej kronice AI aktualizuje stan kampanii (do zatwierdzenia w zakładce Kampanie)"),
        ]},
        {"title": "Transkrypcja", "description": "Zmiany obowiązują od następnej transkrypcji.", "fields": [
            _field("transkrypcja.model", "Model Whisper", "choice", MODEL_SIZE,
                   "Nowy model pobiera się przy pierwszym użyciu (do ok. 3 GB)", whisper),
            _field("transkrypcja.rozpoznawanie_glosow", "Rozpoznawanie głosów", "choice", DIARIZATION_ENGINE,
                   "ONNX jest nowy - porównaj podział na mówców, zanim przy nim zostaniesz",
                   [("pyannote", "pyannote – dotychczasowy"), ("onnx", "ONNX – ok. 6× szybszy (nowy)")]),
            _field("transkrypcja.watki", "Wątki procesora", "int", WHISPER_CPU_THREADS,
                   f"Zwykle najszybciej przy liczbie rdzeni fizycznych ({max(1, cpu // 2)})", None),
            _field("transkrypcja.pomijanie_ciszy", "Pomijanie ciszy", "bool", WHISPER_VAD,
                   "Szybciej przy długich przerwach; może uciąć bardzo ciche wypowiedzi"),
            _field("transkrypcja.podpowiedz_nazw", "Podpowiadaj nazwy z kampanii", "bool", WHISPER_NAME_HINTS,
                   "Whisper dostaje słownik kampanii i poprawniej zapisuje imiona"),
        ]},
        {"title": "Nagrywanie sesji", "description": "Nagrywanie w programie: + nad listą sesji → „Nagraj sesję…” (Ctrl+R).",
         "fields": [
             _microphone_field(),
             _field("nagrywanie.filtr", "Filtr po nagraniu", "text", RECORDING_FILTER,
                    "Filtr ffmpeg (-af) przed zapisem jako FLAC mono; pusty = bez filtra. Domyślnie: "
                    + RECORDING_FILTER_DEFAULT),
             _field("nagrywanie.wyslij_na_drive", "Wysyłaj nagranie na Google Drive", "bool",
                    RECORDING_UPLOAD,
                    "Po obróbce nagranie trafia do folderu nagrań na Drive (np. z laptopa do komputera z transkrypcją)"),
         ]},
        {"title": "Muzyka", "description": "Odtwarzacz mpv (sam dźwięk). Linki obsługiwane przez mpv - w tym YouTube, "
                                           "jeśli zainstalowano yt-dlp - i pliki z folderu muzyki.", "fields": [
            _field("muzyka.folder", "Folder muzyki", "text", music.default_folder(),
                   "Pliki w playlistach podawane względem tego folderu działają na każdym komputerze z takim samym folderem"),
            _field("muzyka.wyszukiwarka", "Wyszukiwarka linków", "text", music.SEARCH_DEFAULT,
                   "Adres, który „Szukaj → Link” otwiera w przeglądarce; {} = szukana fraza. Wpisz tu adres "
                   "wyszukiwania serwisu, z którego bierzesz muzykę"),
            _field("muzyka.slowa", "Tagi dopisywane do wyszukiwania", "tags", "",
                   "Dopisywane do frazy przy szukaniu linków w przeglądarce, np. „rpg music”, „ambient”. Wpisz i naciśnij "
                   "Enter; w okienku szukania można je jednorazowo usunąć"),
        ]},
        {"title": "PDF-y przy scenach", "description": "Zakładki do stron podręczników i przygód otwierane w Okularze "
                                                     "(albo Evince, SumatraPDF) na właściwej stronie.", "fields": [
            _field("pdf.folder", "Folder PDF-ów", "text", pdf_bookmarks.default_folder(),
                   "Zakładki z plikami z tego folderu działają na każdym komputerze z takim samym folderem "
                   "(PDF-ów program nie kopiuje na Drive)"),
        ]},
        {"title": "Kopie zapasowe kampanii", "description": "Dane kampanii (kampanie.toml, przygotowania, zdjęcia) z pełną "
                                                           "historią zmian w lokalnym repozytorium git. Przywracanie: "
                                                           "menu ☰ → „Kopie zapasowe kampanii…”.",
         "fields": [
             _field("kopie.wlaczone", "Kopia raz dziennie", "bool", True,
                    "Przed pierwszą synchronizacją dnia; tylko gdy coś się zmieniło"),
             _field("kopie.folder", "Folder kopii", "text", backup.default_folder(),
                    "Najbezpieczniej na innym dysku niż transkrypcje. Po zmianie folderu historia zaczyna się od nowa"),
         ]},
        {"title": "Foldery na dysku", "description": "Zmiana folderów działa po ponownym uruchomieniu programu.",
         "fields": [
             _field("foldery.nagrania", "Nagrania", "text", session_module.AUDIO_DIR),
             _field("foldery.transkrypcje", "Transkrypcje", "text", session_module.TXT_DIR),
             _field("foldery.podsumowania", "Kroniki", "text", session_module.SUMMARY_DIR),
         ]},
        {"title": "Google Drive (rclone)", "description": "Foldery zdalne w formacie remote:ścieżka.", "fields": [
            _field("google_drive.nagrania", "Nagrania", "text", RCLONE_AUDIO_REMOTE),
            _field("google_drive.transkrypcje", "Transkrypcje", "text", RCLONE_TXT_REMOTE),
            _field("google_drive.podsumowania", "Kroniki", "text", RCLONE_SUMMARY_REMOTE),
            _field("google_drive.synchronizuj_kampanie", "Synchronizuj kampanie przy starcie", "bool", True,
                   "Dane kampanii (kampanie.toml, przygotowania, zdjęcia) dwukierunkowo, z wykrywaniem konfliktów"),
        ]},
    ]
    saved = envfile.read()
    keys = [{"title": s.title, "description": s.description,
             "keys": [{"name": k.name, "title": k.title, "secret": k.secret, "set": bool(saved.get(k.name)),
                       "value": "" if k.secret else saved.get(k.name, "")} for k in s.keys],
             "links": [{"title": t, "hint": h, "url": u} for t, h, u in s.links]} for s in envfile.SERVICES]
    return {"groups": groups, "keys": keys, "env_path": str(envfile.path())}


def save_setting(key: str, value) -> dict:
    kind = settings.field_type(key)
    if kind is None:
        raise ValueError(f"Nieznane ustawienie: {key}")
    if kind is bool:
        value = bool(value)
    elif kind is int:
        value = int(value)
    else:
        value = str(value).strip()
        if key.startswith("google_drive.") and ":" not in value:
            raise ValueError("Podaj folder w formacie remote:ścieżka")
    settings.update({key: value})
    return {"ok": True}


def save_key(name: str, value: str) -> dict:
    known = {k.name: k for s in envfile.SERVICES for k in s.keys}
    if name not in known:
        raise ValueError(f"Nieznany klucz: {name}")
    value = envfile.clean(value)
    envfile.update({name: value})
    prefix = known[name].prefix
    warning = (f"{known[name].title} zwykle zaczyna się od „{prefix}” - sprawdź, czy to właściwy klucz"
               if value and prefix and not value.startswith(prefix) else "")
    return {"ok": True, "set": bool(value), "warning": warning}


def changelog_html() -> dict:
    return {"version": VERSION, "html": markdown_html(changelog() or "Brak listy nowości.")}


def openable(path: str) -> bool:
    """Okno otwiera w systemowym programie tylko pliki z folderów danych (PDF-y, encyklopedie…)."""
    real = os.path.realpath(path)
    return os.path.isfile(real) and any(
        os.path.commonpath([real, os.path.realpath(folder)]) == os.path.realpath(folder)
        for folder in (session_module.AUDIO_DIR, session_module.TXT_DIR, session_module.SUMMARY_DIR))
