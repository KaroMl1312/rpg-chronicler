"""Synchronizacja z Google Drive przez rclone."""
import os
import subprocess

from . import campaign_sync

from ..config import (
    AUDIO_DIR,
    RCLONE_AUDIO_REMOTE,
    RCLONE_SUMMARY_REMOTE,
    RCLONE_TXT_REMOTE,
    SUMMARY_DIR,
    TXT_DIR,
)


# dane kampanii synchronizuje storage/campaign_sync (dwukierunkowo, z konfliktami) - zwykła kopia je pomija
CAMPAIGN_EXCLUDES = ("--exclude", "/kampanie.toml", "--exclude", "/kampanie/**", "--exclude", "/obrazy/**")


def rclone_copy(src: str, dst: str, quiet: bool = False, extra: tuple[str, ...] = ()) -> None:
    """Kopiuje pliki rclone'em; rzuca CalledProcessError przy niepowodzeniu."""
    subprocess.run(["rclone", "copy", src, dst, "--quiet" if quiet else "-P", *extra], check=True)


def sync_from_gdrive():
    print("--- Pobieranie nowych plików z Google Drive ---")
    for path in (AUDIO_DIR, TXT_DIR, SUMMARY_DIR):
        os.makedirs(path, exist_ok=True)

    # Pobieramy też gotowe transkrypcje (z .mowcy.json) i podsumowania, żeby wiedzieć co już zostało zrobione
    for remote, local in ((RCLONE_TXT_REMOTE, TXT_DIR), (RCLONE_SUMMARY_REMOTE, SUMMARY_DIR)):
        try:
            # --update: nie nadpisujemy nowszych plików zmienionych lokalnie (mówcy) starszymi z Drive
            extra = ("--update", *CAMPAIGN_EXCLUDES) if local == TXT_DIR else ("--update",)
            rclone_copy(remote, local, quiet=True, extra=extra)
        except Exception as e:
            print(f"[OSTRZEŻENIE] Nie udało się pobrać {remote}: {e}")

    campaign_sync.run_and_print()

    try:
        # --ignore-existing: nie nadpisujemy lokalnych nagrań (np. przyciętych) oryginałami z Drive
        rclone_copy(RCLONE_AUDIO_REMOTE, AUDIO_DIR, extra=("--ignore-existing",))
        print("Pobieranie zakończone z sukcesem.")
    except Exception as e:
        print(f"[OSTRZEŻENIE] Błąd podczas pobierania rclone: {e}")


def upload_to_gdrive():
    print("\n--- Wysyłanie plików na Google Drive ---")

    print("Wysyłanie transkrypcji...")
    try:
        rclone_copy(TXT_DIR, RCLONE_TXT_REMOTE, extra=("--update", *CAMPAIGN_EXCLUDES))
        print("Transkrypcje wysłane z sukcesem.")
    except Exception as e:
        print(f"[BŁĄD] Nie udało się wysłać transkrypcji: {e}")
    campaign_sync.run_and_print()

    print("Wysyłanie podsumowań AI...")
    try:
        rclone_copy(SUMMARY_DIR, RCLONE_SUMMARY_REMOTE, extra=("--update",))
        print("Podsumowania wysłane z sukcesem.")
    except Exception as e:
        print(f"[BŁĄD] Nie udało się wysłać podsumowań: {e}")

    upload_pending_recordings()


def pending_recordings() -> list[str]:
    """Nagrania sesji, które nie mają jeszcze transkrypcji ani notatek (np. nagrane w trybie sesji bez wysyłki) -
    nazwy plików w AUDIO_DIR. Starszych nagrań z transkrypcją nie ruszamy (mogły zostać celowo usunięte z Drive)."""
    from ..session import list_sessions

    return sorted(os.path.basename(s.audio_path) for s in list_sessions() if s.audio_path and not s.has_source)


def upload_pending_recordings() -> None:
    """Wysyła nagrania bez transkrypcji, których nie ma jeszcze na Drive (`--ignore-existing`: przycięte lokalnie
    nie zastępują oryginału na Drive). Błąd tylko ostrzega - reszta wysyłki już przeszła."""
    import tempfile

    files = pending_recordings()
    if not files:
        return
    print(f"Wysyłanie nagrań bez transkrypcji ({len(files)}): {', '.join(files)}...")
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False) as lst:
        lst.write("\n".join(files) + "\n")
    try:
        rclone_copy(AUDIO_DIR, RCLONE_AUDIO_REMOTE, extra=("--files-from-raw", lst.name, "--ignore-existing"))
        print("Nagrania wysłane z sukcesem.")
    except Exception as e:
        print(f"[BŁĄD] Nie udało się wysłać nagrań: {e}")
    finally:
        os.unlink(lst.name)


def archive_on_gdrive(name: str, dry_run: bool = False) -> int:
    """Przenosi pliki sesji na Drive do podfolderu archiwum/ (inaczej `sync` pobrałby je z powrotem).

    Zwraca liczbę przeniesionych (w podglądzie: znalezionych) plików.
    """
    import tempfile

    from ..maintenance.archive import ARCHIVE_DIR_NAME, remote_files

    total = 0
    for remote, in_summary in ((RCLONE_AUDIO_REMOTE, False), (RCLONE_TXT_REMOTE, False),
                               (RCLONE_SUMMARY_REMOTE, True)):
        listing = subprocess.run(["rclone", "lsf", remote, "--files-only"], check=True,
                                 capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.splitlines()
        files = remote_files(listing, name, in_summary)
        for f in files:
            print(f"  {'[PODGLĄD] ' if dry_run else ''}{remote}/{f} -> {ARCHIVE_DIR_NAME}/")
        total += len(files)
        if dry_run or not files:
            continue
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False) as lst:
            lst.write("\n".join(files) + "\n")
        try:
            subprocess.run(["rclone", "move", remote, f"{remote.rstrip('/')}/{ARCHIVE_DIR_NAME}",
                            "--files-from-raw", lst.name, "--quiet"], check=True)
        finally:
            os.unlink(lst.name)
    return total


def delete_on_gdrive(name: str, plan, dry_run: bool = False) -> int:
    """Usuwa pliki sesji z Drive wg zakresu `plan` (deletion.Plan) - do kosza Google Drive (30 dni).

    Tylko pliki z głównych folderów (bez archiwum/). Zwraca liczbę usuniętych (w podglądzie: znalezionych).
    """
    import tempfile

    from ..maintenance.archive import remote_files

    remotes = {"audio": (RCLONE_AUDIO_REMOTE, False), "txt": (RCLONE_TXT_REMOTE, False),
               "summary": (RCLONE_SUMMARY_REMOTE, True)}
    total = 0
    for kind in plan.remote_kinds:
        remote, in_summary = remotes[kind]
        listing = subprocess.run(["rclone", "lsf", remote, "--files-only"], check=True,
                                 capture_output=True, text=True, encoding="utf-8", errors="replace").stdout.splitlines()
        files = remote_files(listing, name, in_summary)
        for f in files:
            print(f"  {'[PODGLĄD] ' if dry_run else ''}{remote}/{f} -> kosz Google Drive")
        total += len(files)
        if dry_run or not files:
            continue
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False) as lst:
            lst.write("\n".join(files) + "\n")
        try:
            subprocess.run(["rclone", "delete", remote, "--files-from-raw", lst.name, "--drive-use-trash=true",
                            "--quiet"], check=True)
        finally:
            os.unlink(lst.name)
    return total


def upload_recording(path: str) -> None:
    """Nagrana w programie sesja → folder nagrań na Drive (np. z laptopa przy stole do komputera z transkrypcją)."""
    print(f"Wysyłanie nagrania {os.path.basename(path)} na {RCLONE_AUDIO_REMOTE}...")
    rclone_copy(path, RCLONE_AUDIO_REMOTE)
