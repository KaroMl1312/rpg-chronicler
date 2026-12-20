---
paths:
  - "src/rpg_chronicler/maintenance/archive.py"
  - "src/rpg_chronicler/maintenance/backfill.py"
  - "src/rpg_chronicler/maintenance/campaign_end.py"
  - "src/rpg_chronicler/maintenance/deletion.py"
  - "tests/test_archive.py"
  - "tests/test_campaign_end.py"
  - "tests/test_deletion.py"
  - "tests/test_cleanup.py"
---

# Porządki: uzupełnianie, archiwizacja, zakończenie kampanii, usuwanie

**Uzupełnij brakujące** (`backfill`, menu GUI „Uzupełnij brakujące…” z planem do potwierdzenia): `backfill.plan` wylicza z plików brakujące/nieaktualne skróty i cytaty, PDF-y (nieaktualne albo zmieniane przez nowy skrót/cytaty), encyklopedie każdej kampanii z kronikami (brak albo starsza niż kronika, skrót lub stan kampanii) i **tylko istniejące** dzienniki postaci starsze niż kronika kampanii. Wykonanie w kolejności skróty → cytaty → PDF-y → encyklopedie → dzienniki; błąd jednego kroku nie przerywa reszty, chyba że AI jest niedostępne (`LLMError(retryable=False)`).

**Archiwizacja** (`archive`): pliki sesji (`<nazwa>.*` w folderach nagrań/transkrypcji, `<nazwa>_<rodzaj>.*` w kronikach) trafiają do podfolderu `archiwum/` lokalnie i `<Kampania>/archiwum/` na Drive (`rclone move --files-from-raw`) — inaczej `sync` pobrałby je z powrotem. `list_sessions` nie widzi podfolderów.

**Zakończenie kampanii** (`end-campaign`, `maintenance/campaign_end.py`, GUI: Kampanie → Ogólne → „Zakończ kampanię…” / „Wznów kampanię”, grupa „Zakończone” na liście kampanii): pliki kampanii z głównych folderów (sesje i pliki kampanii wg `drive.campaign_folder`) → lokalnie `archiwum/`, na Drive `<K>/archiwum/` (najpierw Drive; błąd = nic lokalnie, `--offline` tylko lokalnie), potem `zakonczona = "RRRR-MM-DD"` w `kampanie.toml` (`Campaign.ended`) i synchronizacja kampanii. Przygotowania (`kampanie/<K>/`, `obrazy/<K>/`) i wpis w `kampanie.toml` zostają; plany zakończonej kampanii nie są w „Zaplanowanych”. Wznowienie (`--wznow`) przywraca tylko pliki o nazwach kampanii (`<K>_…`, prefiksy plików kampanii) - stare kopie „BEZ_<K>_…” i tak zostają w archiwum. Inne komputery: `sync` i `upload` (ten najpierw synchronizuje kampanie) przenoszą lokalne kopie plików zakończonych kampanii do archiwum (`archive_ended_locally`; gdy w archiwum już jest plik - zostaje nowszy), a `organize_remote` przenosi na Drive pliki zakończonej kampanii wysłane do `<K>/` do `<K>/archiwum/`. Testy: `tests/test_campaign_end.py`.

**Usuwanie** (`delete`, GUI: menu „⋯” w nagłówku sesji): zakresy `kronika` (pliki `<nazwa>_*` w kronikach: kronika, skrót, cytaty, PDF, zapowiedź, `_discord.json`, lista wydarzeń - transkrypcja/notatki zostają), `od-nowa` (do tego `<nazwa>.*` w transkrypcjach - zostaje tylko nagranie; odmowa bez nagrania) i `sesja` (do tego nagranie i `oryginaly/<nazwa>.*`; CLI pyta o wpisanie nazwy albo wymaga `--yes`, GUI - zaznaczenia „Rozumiem…”). Najpierw Drive (`storage/drive.delete_on_gdrive`: `rclone delete --files-from-raw` do **kosza Google Drive**), a gdy się nie uda - nic lokalnie (inaczej `sync` pobrałby pliki z powrotem; `--offline` świadomie tylko lokalnie). Lokalnie pliki idą do kosza aplikacji `~/.local/share/rpg-chronicler/kosz/<nazwa>__<czas>/` z `usuniete.json` (oryginalne ścieżki); `--undo` przywraca najnowsze usunięcie, wpisy starsze niż 30 dni czyści każde kolejne usuwanie. Pamięć podręczna sesji (wydarzenia, poprzednie wersje kroniki i transkrypcji, analiza ciszy) jest kasowana. Encyklopedii, dzienników ani stanu kampanii usuwanie nie zmienia - `deletion.campaign_warnings` podpowiada, co odświeżyć.
