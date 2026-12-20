---
paths:
  - "src/rpg_chronicler/storage/**/*.py"
  - "src/rpg_chronicler/maintenance/backup.py"
  - "src/rpg_chronicler/web/sync_api.py"
  - "src/rpg_chronicler/web/backup_api.py"
  - "src/rpg_chronicler/web/static/synchronizacja.js"
  - "src/rpg_chronicler/web/static/kopie.js"
  - "tests/test_drive.py"
  - "tests/test_campaign_sync.py"
  - "tests/test_backup.py"
---

# Google Drive, synchronizacja danych kampanii i kopie zapasowe

`storage/drive.py` wysyła i pobiera pliki sesji (`rclone`), `storage/campaign_sync.py` - dane kampanii, w obie strony z konfliktami.

**Foldery kampanii na Drive** (`storage/drive.py`, od 1.026): na Drive pliki leżą w `<remote>/<Kampania>/` (archiwum sesji: `<Kampania>/archiwum/`), lokalnie płasko jak dotąd. Kampania pliku (`drive.campaign_folder`): pliki kampanii `stan-kampanii-`/`encyklopedia-`/`dziennik-`/`poprzednio-`/`pomysly-`/`notatki-mg-` + klucz (najdłuższy pasujący), a sesji - pierwszy człon nazwy przed `_`, który jest **znaną kampanią** (`known_campaigns`: `kampanie.toml` + prefiksy lokalnych sesji; dzięki temu „BEZ_Fallout_….txt” w archiwum idzie do `Fallout`); reszta zostaje w głównym folderze. Wysyłka/pobieranie: lista plików (`list_local` = folder + `archiwum/`; `list_remote` = `rclone lsf -R`), mapowanie ścieżek (`remote_path`/`local_path`, foldery `kampanie/`, `obrazy/` i `kampanie.toml` pomija - to `campaign_sync`) i `rclone copy --files-from-raw` po jednym wywołaniu na parę folderów (`_run_groups`). Przed pobraniem `download` przenosi pliki z głównego folderu i `archiwum/` do folderów kampanii (`organize_remote`, `rclone move --update` - nowsza wersja w folderze kampanii wygrywa); ręcznie: `drive-folders`. Archiwizacja i usuwanie szukają plików sesji w głównym folderze i folderach kampanii (`archive.remote_files`). Starsza wersja programu (płaska kopia `rclone copy` całego remote'a) pobrałaby foldery kampanii do lokalnych podfolderów - na wszystkich komputerach trzeba mieć ≥ 1.026.

Synchronizacja `TXT_DIR`/`SUMMARY_DIR` używa `rclone --update`, żeby starsza wersja z Drive nie nadpisała lokalnych zmian (kampanie, mówcy) i odwrotnie.

## Dane kampanii

Dane kampanii (`kampanie.toml`, `kampanie/` - przygotowania: plany, karty, mapy, muzyka - i `obrazy/`, wszystko w `TXT_DIR` / `RCLONE_TXT_REMOTE`) edytuje się na kilku komputerach (stacjonarny + Surface), więc **nie** idą zwykłym `rclone copy --update` (`drive.remote_path`/`local_path` je pomijają), tylko przez `storage/campaign_sync.py`: stan z ostatniej synchronizacji (MD5 każdego pliku) w `~/.local/share/rpg-chronicler/synchronizacja/<klucz>.json` - osobno na każdym komputerze. Zmiana po jednej stronie → kopia na drugą; usunięcie → usunięcie po drugiej (Drive: kosz, lokalnie: `kosz-synchronizacji/`); zmiana po obu → **konflikt** (obie wersje zostają, wersja z Drive w `~/.cache/rpg-chronicler/konflikty/`, rozstrzyga użytkownik: moja / z Drive / obie - „obie” zapisuje wersję z Drive obok jako `nazwa (z Drive RRRR-MM-DD).ext`); zmiana wygrywa z usunięciem. Bezpieczniki: brak sieci = nic się nie zmienia; ≥ 4 usunięcia i ponad połowa znanych plików = przerwanie (`--force`); blokada plikiem `.lock` (okno i zadanie CLI naraz). Lista z Drive: `rclone lsjson --hash md5`, kopiowanie partiami (`--files-from-raw`, `--checksum`). Uruchamiają ją `sync`, `upload` (więc i `run`), `sync-campaigns` i okno (w tle przy starcie - `google_drive.synchronizuj_kampanie`, menu ☰, pasek konfliktów i okno rozstrzygania). **Nowe dane przygotowań zapisuj jako małe osobne pliki w `kampanie/<Kampania>/`** - konflikt dotyczy wtedy jednego elementu, a nie całej kampanii; edytor w oknie powinien przy zapisie sprawdzać, czy plik nie zmienił się pod nim (synchronizacja w tle mogła go podmienić). Testy: `tests/test_campaign_sync.py` (`FolderRemote` zamiast Drive; prawdziwe polecenia rclone na lokalnych folderach, gdy rclone jest).

## Kopie zapasowe

`maintenance/backup.py` (1.036; `backup`, okno: menu ☰ → „Kopie zapasowe kampanii…”, `web/backup_api.py` + `static/kopie.js`): synchronizacja przenosi na drugi komputer także pomyłki, więc dane kampanii (te same pliki co `campaign_sync.local_files`) raz dziennie trafiają jako commit do **lokalnego repozytorium git** `<kopie.folder>/kampanie.git` (domyślnie `~/.local/share/rpg-chronicler/kopie-kampanii/`; git zamiast ZIP-ów - decyzja użytkownika: cała historia, a mapa 26 MB zapisana raz). Repozytorium jest „bare” i poza `TXT_DIR` (`.git` w środku trafiłby na Drive), program nigdzie go nie wysyła. Kopia dzienna (`daily`) powstaje **przed** synchronizacją: w `campaign_sync.run_and_print` (CLI), w wątku `sync_api` i co godzinę w oknie (`backup_api.start`, bo okno bywa otwarte kilka dni); bez zmian nie ma commita, brak danych (odłączony folder) też go nie tworzy. Polecenia gita idą przez `_git`: bez konfiguracji użytkownika (podpisywanie, hooki, autocrlf) i bez zmiennych `GIT_*`, na **tymczasowym indeksie** (`update-index` → `write-tree` → `commit-tree` → `update-ref` ze starą wartością), więc przerwany proces nie zostawia `index.lock`, a `.gitignore` nie działa. Przywracanie (`restore`, całość albo kampania: `kampanie/<K>/`, `obrazy/<K>/` i jej wpis w `kampanie.toml`): najpierw kopia obecnego stanu, potem tylko różniące się pliki; pliki dodane później zostają. Wołać wewnątrz `CampaignSync.locked()`. Okno po przywróceniu wczytuje się od nowa. Brak gita albo błąd nie przerywa synchronizacji (ostrzeżenie w CLI, toast i okno kopii). Testy: `tests/test_backup.py`.
