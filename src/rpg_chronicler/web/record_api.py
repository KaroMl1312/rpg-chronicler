"""Nagrywanie sesji w oknie: mikrofony, podgląd głośności, start/stop. Obróbkę po nagraniu robi zadanie CLI
`record SESJA --dokoncz` (pasek zadań, postęp), więc okno zostaje responsywne."""
import datetime

from .. import notes, recording, settings
from ..campaigns import campaign_key, load_campaigns
from ..config import RECORDING_FILTER_DEFAULT
from ..session import list_sessions

recorder = recording.Recorder()


def _saved(key: str, default):
    return settings.load().get(key, default)   # z pliku, bo okno może zmienić je w trakcie pracy


def chosen_device(found: list[recording.Device]) -> str:
    """Mikrofon z ustawień; pusty albo odłączony = pierwszy z listy (na Linuksie: domyślny mikrofon systemu)."""
    chosen = _saved("nagrywanie.mikrofon", "")
    return chosen if chosen in {d.id for d in found} else (found[0].id if found else "")


def device_options() -> tuple[list[tuple[str, str]], str]:
    """Pole „Mikrofon” w ustawieniach: (id, opis) i wybrany; zapisany, ale niepodłączony mikrofon zostaje na liście."""
    found = recording.list_devices()
    options = [(d.id, d.label) for d in found]
    saved = _saved("nagrywanie.mikrofon", "")
    if saved and saved not in {d.id for d in found}:
        options.append((saved, f"{saved} (niepodłączony)"))
        return options, saved
    return options, chosen_device(found)


def devices() -> dict:
    found = recording.list_devices()
    chosen = chosen_device(found)
    campaigns = sorted(set(load_campaigns()) | {k for s in list_sessions() if (k := campaign_key(s.name))},
                       key=str.casefold)
    return {"devices": [{"id": d.id, "label": d.label} for d in found], "device": chosen, "campaigns": campaigns,
            "upload": bool(_saved("nagrywanie.wyslij_na_drive", False))}


def suggest_name(campaign: str, date: str) -> dict:
    try:
        name = notes.session_name(campaign, datetime.date.fromisoformat(date))
    except (ValueError, notes.NotesError) as e:
        return {"name": "", "error": str(e) if campaign.strip() else ""}
    try:
        recording.check_name(name)
    except recording.RecordingError as e:
        return {"name": name, "error": str(e)}
    return {"name": name, "error": ""}


def preview(device: str) -> dict:
    recorder.preview(device)
    return status()


def start(name: str, device: str, upload: bool) -> dict:
    recorder.start(name.strip(), device)
    settings.update({"nagrywanie.mikrofon": device, "nagrywanie.wyslij_na_drive": bool(upload)})
    return status()


def stop() -> dict:
    """Zatrzymuje nagrywanie albo podgląd; okno uruchamia potem obróbkę (`finish_args`)."""
    name = recorder.stop()
    return {**status(), "stopped": name}


def finish_args(name: str) -> list[str]:
    upload = bool(_saved("nagrywanie.wyslij_na_drive", False))
    return ["record", name, "--dokoncz", "--wyslij" if upload else "--nie-wysylaj"]


def status() -> dict:
    data = recorder.status()
    if data["name"] is None and data["recording"] is False and recorder.name and not recorder.active:
        data["interrupted"] = recorder.name   # ffmpeg zakończył się sam (np. odłączony mikrofon)
    return data


def sample(device: str) -> dict:
    """Próbka testowa mikrofonu (okno ustawień) z tym samym filtrem, co nagranie sesji."""
    device = device or chosen_device(recording.list_devices())
    recorder.sample(device, recording.sample_path(), recording.SAMPLE_SECONDS, audio_filter=_saved("nagrywanie.filtr", RECORDING_FILTER_DEFAULT))
    return {**status(), "seconds": recording.SAMPLE_SECONDS}


def sample_file() -> str:
    path = recording.sample_path()
    if recorder.status()["sampling"] or not path.is_file():
        raise ValueError("Brak próbki")
    return str(path)


def discard_sample() -> dict:
    """Wyjście z ustawień: przerwanie próbki i usunięcie pliku - próbka istnieje tylko na czas testu."""
    if recorder.sampling and not recorder.recording:
        recorder.stop()
    recording.sample_path().unlink(missing_ok=True)
    return {"ok": True}


def shutdown() -> None:
    """Zamknięcie okna: ffmpeg kończy plik porządnie; nagranie czeka na „Dokończ” przy następnym starcie."""
    recorder.stop()
    recording.sample_path().unlink(missing_ok=True)
