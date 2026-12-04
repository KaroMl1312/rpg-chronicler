"""Synchronizacja z Google Drive przez rclone.

Na Drive pliki sesji i kampanii leżą w podfolderach kampanii (`Transkrypcje_rpg/Warhammer/...`, archiwum sesji
w `<Kampania>/archiwum/`), a lokalnie - płasko jak dotąd. Kampania pliku = prefiks nazwy sesji przed `_` albo
klucz z nazwy pliku kampanii (`encyklopedia-Warhammer.md`), o ile to znana kampania (`known_campaigns`); reszta
zostaje w głównym folderze. `sync` pobiera z obu układów i sam przenosi pliki z głównego folderu do folderów
kampanii (np. wysłane starszą wersją programu z innego komputera) - `organize_gdrive`.
"""
import os
import subprocess
import tempfile
from collections import defaultdict

from . import campaign_sync

from ..config import (
    AUDIO_DIR,
    RCLONE_AUDIO_REMOTE,
    RCLONE_SUMMARY_REMOTE,
    RCLONE_TXT_REMOTE,
    SUMMARY_DIR,
    TXT_DIR,
)


# dane kampanii (kampanie.toml, kampanie/, obrazy/) synchronizuje storage/campaign_sync - tu są pomijane
ARCHIVE_DIR = "archiwum"
# pliki całej kampanii: <prefiks><Kampania>.<rozszerzenie> albo <prefiks><Kampania>-<postać>.<rozszerzenie>
CAMPAIGN_FILE_PREFIXES = ("stan-kampanii-", "encyklopedia-", "dziennik-", "poprzednio-", "pomysly-", "notatki-mg-")
# foldery w głównym folderze Drive, które nie są folderami kampanii
SPECIAL_DIRS = (ARCHIVE_DIR, *campaign_sync.SYNCED_DIRS)


def known_campaigns() -> set[str]:
    """Kampanie z kampanie.toml i z nazw lokalnych sesji - tylko one dostają foldery na Drive."""
    from ..campaigns import campaign_key, load_campaigns
    from ..session import list_sessions

    keys = set(load_campaigns()) | {campaign_key(s.name) for s in list_sessions()}
    return {k for k in keys if k and k not in SPECIAL_DIRS and "/" not in k and not k.startswith(".")}


def campaign_folder(filename: str, keys) -> str | None:
    """Folder kampanii na Drive dla pliku (nazwa bez ścieżki); None = główny folder."""
    for prefix in CAMPAIGN_FILE_PREFIXES:
        if filename.startswith(prefix):
            rest = filename[len(prefix):]
            for key in sorted(keys, key=len, reverse=True):
                if rest.startswith(key) and rest[len(key):len(key) + 1] in (".", "-"):
                    return key
            return None
    # sesja: prefiks przed „_”; stare kopie w archiwum („BEZ_Fallout_260930.txt”) - pierwszy człon, który jest kampanią
    return next((part for part in filename.split("_")[:-1] if part in keys), None)


def remote_path(local_rel: str, keys) -> str:
    """Ścieżka lokalna (względna: „plik” albo „archiwum/plik”) → ścieżka na Drive."""
    folder = campaign_folder(local_rel.rsplit("/", 1)[-1], keys)
    return f"{folder}/{local_rel}" if folder else local_rel


def local_path(remote_rel: str) -> str | None:
    """Ścieżka na Drive → lokalna (bez folderu kampanii); None = dane kampanii (osobna synchronizacja)."""
    parts = remote_rel.split("/")
    if remote_rel in campaign_sync.SYNCED_FILES or (len(parts) > 1 and parts[0] in campaign_sync.SYNCED_DIRS):
        return None
    if len(parts) > 1 and parts[0] != ARCHIVE_DIR:
        parts = parts[1:]
    if any(p.startswith(".") for p in parts):
        return None
    return "/".join(parts)


def _join(root: str, sub: str) -> str:
    if not sub:
        return root
    return f"{root.rstrip('/')}/{sub}" if ":" in root and not os.path.isabs(root) else os.path.join(root, sub)


def _run_groups(verb: str, src_root: str, dst_root: str | None, pairs, extra=(), quiet=True) -> None:
    """rclone `verb` (copy/move/delete) dla par (ścieżka źródłowa, docelowa) - po jednym wywołaniu na parę folderów."""
    groups = defaultdict(list)
    for src, dst in pairs:
        src_dir, _, name = src.rpartition("/")
        dst_dir = dst.rpartition("/")[0] if dst is not None else ""
        groups[(src_dir, dst_dir)].append(name)
    for (src_dir, dst_dir), names in sorted(groups.items()):
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", suffix=".txt", delete=False) as lst:
            lst.write("\n".join(sorted(names)) + "\n")
        try:
            target = [_join(dst_root, dst_dir)] if dst_root is not None else []
            subprocess.run(["rclone", verb, _join(src_root, src_dir), *target, "--files-from-raw", lst.name,
                            "--quiet" if quiet else "-P", *extra], check=True)
        finally:
            os.unlink(lst.name)


def list_remote(remote: str) -> list[str]:
    """Wszystkie pliki na Drive (ścieżki względne, z podfolderami)."""
    proc = subprocess.run(["rclone", "lsf", "-R", "--files-only", remote], check=True, capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    return [line for line in proc.stdout.splitlines() if line.strip()]


def list_local(directory: str) -> list[str]:
    """Pliki do wysłania: z folderu i z jego archiwum/ (bez ukrytych i danych kampanii)."""
    result = []
    for sub in ("", ARCHIVE_DIR):
        path = os.path.join(directory, sub)
        try:
            entries = sorted(os.listdir(path))
        except (FileNotFoundError, NotADirectoryError):
            continue
        for name in entries:
            if name.startswith(".") or name.endswith((".part", ".partial")) or not os.path.isfile(os.path.join(path, name)):
                continue
            rel = f"{sub}/{name}" if sub else name
            if rel not in campaign_sync.SYNCED_FILES:
                result.append(rel)
    return result


def ended_campaigns() -> set[str]:
    """Kampanie zakończone (`zakonczona` w kampanie.toml) - ich pliki należą do archiwum."""
    from ..campaigns import load_campaigns

    return {key for key, campaign in load_campaigns().items() if campaign.ended}


def misplaced(listing: list[str], keys, ended=()) -> list[tuple[str, str]]:
    """Pliki na Drive, które powinny leżeć gdzie indziej: (obecna ścieżka, docelowa). Z głównego folderu
    i archiwum/ - do folderu kampanii; pliki zakończonych kampanii (`ended`) - do `<Kampania>/archiwum/`."""
    moves = []
    for path in listing:
        local = local_path(path)
        if local is None:
            continue
        name = local.rsplit("/", 1)[-1]
        folder = campaign_folder(name, keys)
        if folder and folder in ended and "/" not in local:
            target = f"{folder}/{ARCHIVE_DIR}/{name}"
        elif local == path:
            target = remote_path(local, keys)
        else:
            continue            # już w folderze kampanii
        if target != path:
            moves.append((path, target))
    return moves


REMOTES = (("Nagrania", "RCLONE_AUDIO_REMOTE"), ("Transkrypcje", "RCLONE_TXT_REMOTE"),
           ("Kroniki", "RCLONE_SUMMARY_REMOTE"))


def _remotes() -> list[tuple[str, str]]:
    return [(label, globals()[name]) for label, name in REMOTES]


def organize_remote(remote: str, keys, listing: list[str] | None = None, dry_run: bool = False,
                    ended=None) -> list[str]:
    """Przenosi pliki z głównego folderu (i archiwum/) do folderów kampanii, a pliki zakończonych kampanii do ich
    archiwum. Zwraca listing po zmianach."""
    listing = list_remote(remote) if listing is None else listing
    moves = misplaced(listing, keys, ended_campaigns() if ended is None else ended)
    if not moves:
        return listing
    if dry_run:
        for src, dst in moves:
            print(f"  [PODGLĄD] {remote}/{src} -> {dst}")
        return listing
    print(f"Porządkowanie {remote}: {len(moves)} plików do folderów kampanii...")
    # --update: gdy w folderze kampanii jest już nowsza wersja, zostaje ona, a starsza z głównego folderu znika
    _run_groups("move", remote, remote, moves, extra=("--update",))
    moved = dict(moves)
    return sorted({moved.get(path, path) for path in listing})


def organize_gdrive(dry_run: bool = False) -> int:
    """Porządkuje wszystkie trzy foldery na Drive; zwraca liczbę plików do przeniesienia."""
    keys, ended = known_campaigns(), ended_campaigns()
    total = 0
    for _label, remote in _remotes():
        listing = list_remote(remote)
        total += len(misplaced(listing, keys, ended))
        organize_remote(remote, keys, listing, dry_run=dry_run, ended=ended)
    return total


def download(remote: str, local: str, extra: tuple[str, ...] = (), quiet: bool = True) -> None:
    """Pobiera pliki z Drive (z folderów kampanii do płaskiego folderu lokalnego), wcześniej porządkując Drive."""
    keys = known_campaigns()
    listing = organize_remote(remote, keys)
    pairs = [(path, target) for path in listing if (target := local_path(path)) is not None]
    _run_groups("copy", remote, local, pairs, extra=extra, quiet=quiet)


def upload(local: str, remote: str, extra: tuple[str, ...] = ()) -> None:
    """Wysyła pliki z folderu lokalnego do folderów kampanii na Drive."""
    keys = known_campaigns()
    _run_groups("copy", local, remote, [(rel, remote_path(rel, keys)) for rel in list_local(local)], extra=extra)


def sync_from_gdrive():
    print("--- Pobieranie nowych plików z Google Drive ---")
    for path in (AUDIO_DIR, TXT_DIR, SUMMARY_DIR):
        os.makedirs(path, exist_ok=True)

    # Pobieramy też gotowe transkrypcje (z .mowcy.json) i podsumowania, żeby wiedzieć co już zostało zrobione
    for remote, local in ((RCLONE_TXT_REMOTE, TXT_DIR), (RCLONE_SUMMARY_REMOTE, SUMMARY_DIR)):
        try:
            # --update: nie nadpisujemy nowszych plików zmienionych lokalnie (mówcy) starszymi z Drive
            download(remote, local, extra=("--update",))
        except Exception as e:
            print(f"[OSTRZEŻENIE] Nie udało się pobrać {remote}: {e}")

    campaign_sync.run_and_print()
    _archive_ended()

    try:
        # --ignore-existing: nie nadpisujemy lokalnych nagrań (np. przyciętych) oryginałami z Drive
        download(RCLONE_AUDIO_REMOTE, AUDIO_DIR, extra=("--ignore-existing",), quiet=False)
        print("Pobieranie zakończone z sukcesem.")
    except Exception as e:
        print(f"[OSTRZEŻENIE] Błąd podczas pobierania rclone: {e}")


def upload_to_gdrive():
    print("\n--- Wysyłanie plików na Google Drive ---")
    # najpierw dane kampanii: kampania zakończona na innym komputerze - lokalne kopie jej plików idą do archiwum,
    # zanim wysyłka odłożyłaby je z powrotem do folderu kampanii
    campaign_sync.run_and_print()
    _archive_ended()

    print("Wysyłanie transkrypcji...")
    try:
        upload(TXT_DIR, RCLONE_TXT_REMOTE, extra=("--update",))
        print("Transkrypcje wysłane z sukcesem.")
    except Exception as e:
        print(f"[BŁĄD] Nie udało się wysłać transkrypcji: {e}")

    print("Wysyłanie podsumowań AI...")
    try:
        upload(SUMMARY_DIR, RCLONE_SUMMARY_REMOTE, extra=("--update",))
        print("Podsumowania wysłane z sukcesem.")
    except Exception as e:
        print(f"[BŁĄD] Nie udało się wysłać podsumowań: {e}")

    upload_pending_recordings()


def _archive_ended() -> None:
    from ..maintenance.campaign_end import archive_ended_locally

    try:
        archive_ended_locally()
    except OSError as e:
        print(f"[OSTRZEŻENIE] Nie udało się zarchiwizować plików zakończonych kampanii: {e}")


def pending_recordings() -> list[str]:
    """Nagrania sesji, które nie mają jeszcze transkrypcji ani notatek (np. nagrane w trybie sesji bez wysyłki) -
    nazwy plików w AUDIO_DIR. Starszych nagrań z transkrypcją nie ruszamy (mogły zostać celowo usunięte z Drive)."""
    from ..session import list_sessions

    return sorted(os.path.basename(s.audio_path) for s in list_sessions() if s.audio_path and not s.has_source)


def upload_pending_recordings() -> None:
    """Wysyła nagrania bez transkrypcji, których nie ma jeszcze na Drive (`--ignore-existing`: przycięte lokalnie
    nie zastępują oryginału na Drive). Błąd tylko ostrzega - reszta wysyłki już przeszła."""
    files = pending_recordings()
    if not files:
        return
    print(f"Wysyłanie nagrań bez transkrypcji ({len(files)}): {', '.join(files)}...")
    keys = known_campaigns()
    try:
        _run_groups("copy", AUDIO_DIR, RCLONE_AUDIO_REMOTE, [(f, remote_path(f, keys)) for f in files],
                    extra=("--ignore-existing",))
        print("Nagrania wysłane z sukcesem.")
    except Exception as e:
        print(f"[BŁĄD] Nie udało się wysłać nagrań: {e}")


def _session_remotes():
    from ..maintenance.archive import remote_files

    for kind, remote, in_summary in (("audio", RCLONE_AUDIO_REMOTE, False), ("txt", RCLONE_TXT_REMOTE, False),
                                     ("summary", RCLONE_SUMMARY_REMOTE, True)):
        yield kind, remote, lambda name, r=remote, s=in_summary: remote_files(list_remote(r), name, s)


def archive_on_gdrive(name: str, dry_run: bool = False) -> int:
    """Przenosi pliki sesji na Drive do `<Kampania>/archiwum/` (inaczej `sync` pobrałby je z powrotem).

    Zwraca liczbę przeniesionych (w podglądzie: znalezionych) plików.
    """
    keys = known_campaigns()
    total = 0
    for _kind, remote, files_of in _session_remotes():
        files = files_of(name)
        moves = [(f, remote_path(f"{ARCHIVE_DIR}/{f.rsplit('/', 1)[-1]}", keys)) for f in files]
        for src, dst in moves:
            print(f"  {'[PODGLĄD] ' if dry_run else ''}{remote}/{src} -> {dst}")
        total += len(moves)
        if not dry_run and moves:
            _run_groups("move", remote, remote, moves)
    return total


def delete_on_gdrive(name: str, plan, dry_run: bool = False) -> int:
    """Usuwa pliki sesji z Drive wg zakresu `plan` (deletion.Plan) - do kosza Google Drive (30 dni).

    Tylko pliki z głównych folderów i folderów kampanii (bez archiwum). Zwraca liczbę usuniętych
    (w podglądzie: znalezionych).
    """
    total = 0
    for kind, remote, files_of in _session_remotes():
        if kind not in plan.remote_kinds:
            continue
        files = files_of(name)
        for f in files:
            print(f"  {'[PODGLĄD] ' if dry_run else ''}{remote}/{f} -> kosz Google Drive")
        total += len(files)
        if not dry_run and files:
            _run_groups("delete", remote, None, [(f, None) for f in files], extra=("--drive-use-trash=true",))
    return total


def upload_recording(path: str) -> None:
    """Nagrana w programie sesja → folder kampanii w nagraniach na Drive (np. z laptopa do komputera z transkrypcją)."""
    folder = campaign_folder(os.path.basename(path), known_campaigns())
    target = _join(RCLONE_AUDIO_REMOTE, folder or "")
    print(f"Wysyłanie nagrania {os.path.basename(path)} na {target}...")
    rclone_copy(path, target)


def rclone_copy(src: str, dst: str, quiet: bool = False, extra: tuple[str, ...] = ()) -> None:
    """Kopiuje pliki rclone'em; rzuca CalledProcessError przy niepowodzeniu."""
    subprocess.run(["rclone", "copy", src, dst, "--quiet" if quiet else "-P", *extra], check=True)
