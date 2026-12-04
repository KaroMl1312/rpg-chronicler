"""Zakończenie kampanii: wszystkie jej pliki - sesje (nagrania, transkrypcje, kroniki), encyklopedia, dzienniki,
stan kampanii i materiały przed sesją - trafiają do archiwum: lokalnie do `archiwum/` w folderach nagrań,
transkrypcji i kronik, na Google Drive do `<Kampania>/archiwum/`. Kampania dostaje w kampanie.toml datę
zakończenia (`zakonczona`). Przygotowania (`kampanie/<K>/`, `obrazy/<K>/`) zostają na miejscu.

Wznowienie odwraca przeniesienie - tylko pliki o nazwach tej kampanii (`Kampania_…`, `encyklopedia-Kampania…`),
bez starych kopii w rodzaju „BEZ_Kampania_….txt”.

Inne komputery dowiadują się o zakończeniu z kampanie.toml (synchronizacja kampanii): `sync`/`upload` przenoszą
wtedy ich lokalne kopie do archiwum (`archive_ended_locally`), a pliki wysłane po staremu na Drive porządkuje
`drive.organize_remote`. Tylko stdlib + rclone.
"""
import datetime
import os
import shutil
from dataclasses import dataclass, replace

from .. import campaigns as _campaigns
from .. import session as _session
from ..storage import drive

ARCHIVE = drive.ARCHIVE_DIR


class CampaignEndError(Exception):
    pass


@dataclass(frozen=True)
class Move:
    src: str
    dst: str


def _dirs() -> list[str]:
    return [_session.AUDIO_DIR, _session.TXT_DIR, _session.SUMMARY_DIR]


def _keys(key: str) -> set[str]:
    return drive.known_campaigns() | {key}


def belongs(filename: str, key: str, keys, strict: bool = False) -> bool:
    """Czy plik należy do kampanii; `strict` - tylko nazwy zaczynające się od kampanii (wznowienie)."""
    if filename.startswith(".") or filename.endswith((".part", ".partial")):
        return False
    if drive.campaign_folder(filename, keys) != key:
        return False
    return not strict or filename.startswith((f"{key}_", *drive.CAMPAIGN_FILE_PREFIXES))


def _files(directory: str, key: str, keys, strict: bool = False) -> list[str]:
    try:
        names = sorted(os.listdir(directory))
    except FileNotFoundError:
        return []
    return [n for n in names if os.path.isfile(os.path.join(directory, n)) and belongs(n, key, keys, strict)]


def end_moves(key: str, keys=None) -> list[Move]:
    keys = _keys(key) if keys is None else keys
    return [Move(os.path.join(d, n), os.path.join(d, ARCHIVE, n)) for d in _dirs() for n in _files(d, key, keys)]


def resume_moves(key: str, keys=None) -> list[Move]:
    keys = _keys(key) if keys is None else keys
    return [Move(os.path.join(d, ARCHIVE, n), os.path.join(d, n))
            for d in _dirs() for n in _files(os.path.join(d, ARCHIVE), key, keys, strict=True)]


def apply(moves: list[Move]) -> None:
    """Przenosi pliki; gdy cel już jest (np. kopia pobrana z archiwum na Drive), zostaje nowsza wersja."""
    for move in moves:
        os.makedirs(os.path.dirname(move.dst), exist_ok=True)
        if os.path.exists(move.dst) and os.path.getmtime(move.dst) >= os.path.getmtime(move.src):
            os.remove(move.src)
        else:
            shutil.move(move.src, move.dst)


def _remote_resume(listing: list[str], key: str, keys) -> list[tuple[str, str]]:
    prefix = f"{key}/{ARCHIVE}/"
    return [(p, f"{key}/{p[len(prefix):]}") for p in listing
            if p.startswith(prefix) and "/" not in p[len(prefix):] and belongs(p[len(prefix):], key, keys, True)]


def _check_key(key: str) -> None:
    from ..session import list_sessions

    known = set(_campaigns.load_campaigns()) | {_campaigns.campaign_key(s.name) for s in list_sessions()}
    if key not in known:
        raise CampaignEndError(f"Nie ma kampanii {key}.")


def end_campaign(key: str, dry_run: bool = False, offline: bool = False, resume: bool = False) -> tuple[int, int]:
    """Kończy (albo wznawia) kampanię: Drive, potem lokalnie, potem znacznik w kampanie.toml.

    Najpierw Drive - gdy się nie uda, lokalnie nic się nie zmienia (inaczej `sync` pobrałby pliki z powrotem;
    `offline` świadomie tylko lokalnie). Zwraca liczbę plików (lokalnie, na Drive).
    """
    _check_key(key)
    campaign = _campaigns.load_campaigns().get(key) or _campaigns.default_campaign(key)
    if resume and not campaign.ended:
        raise CampaignEndError(f"Kampania {key} nie jest zakończona.")
    if not resume and campaign.ended and not dry_run:
        print(f"[INFO] Kampania {key} jest już zakończona ({campaign.ended}) - przenoszę do archiwum pozostałe pliki.")
    keys = _keys(key)
    local = resume_moves(key, keys) if resume else end_moves(key, keys)
    prefix = "[PODGLĄD] " if dry_run else ""
    remote_count = 0
    if not offline:
        for _label, remote in drive._remotes():
            listing = drive.list_remote(remote)
            if resume:
                moves = _remote_resume(listing, key, keys)
            else:
                moves = [m for m in drive.misplaced(listing, keys, {key})
                         if m[1].startswith(f"{key}/{ARCHIVE}/")]
            for src, dst in moves:
                print(f"  {prefix}{remote}/{src} -> {dst}")
            remote_count += len(moves)
            if moves and not dry_run:
                drive._run_groups("move", remote, remote, moves, extra=("--update",))
    for move in local:
        print(f"  {prefix}{move.src} -> {os.path.relpath(move.dst, os.path.dirname(move.src))}")
    if dry_run:
        return len(local), remote_count
    apply(local)
    ended = "" if resume else datetime.date.today().isoformat()
    if campaign.ended and not resume:
        ended = campaign.ended
    _campaigns.update_campaign(replace(campaign, ended=ended))
    if not offline:
        drive.campaign_sync.run_and_print()     # inne komputery od razu zobaczą zakończenie
    return len(local), remote_count


def archive_ended_locally() -> list[Move]:
    """Lokalne kopie plików zakończonych kampanii (np. zakończonych na innym komputerze) → archiwum/."""
    ended = drive.ended_campaigns()
    if not ended:
        return []
    keys = drive.known_campaigns()
    moves = [m for key in sorted(ended) for m in end_moves(key, keys | {key})]
    if moves:
        apply(moves)
        print(f"[INFO] Zakończone kampanie ({', '.join(sorted(ended))}): {len(moves)} plików przeniesiono do archiwum.")
    return moves
