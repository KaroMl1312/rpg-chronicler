---
paths:
  - "src/rpg_chronicler/web/**/*"
  - "src/rpg_chronicler/progress.py"
  - "rpg-chronicler-okno"
  - "tests/test_web*.py"
  - "tests/test_progress.py"
---

# Okno programu (web/)

Okno to strona HTML w WebKit/WebView z lokalnym serwerem w `.venv`. HTML zamiast GTK, bo GTK z MSYS2 na Windowsie ważyłby ~1 GB (decyzja 2026-11). Moduły: `server.py` (`http.server` na 127.0.0.1, losowy port i klucz `X-Token`, sprawdzanie `Host`), `*_api.py` (dane jako JSON), `text.py` (logika bez HTTP), `tasks.py` (CLI w podprocesie, postęp), `environment.py` (baner „.venv nie działa”: import bibliotek transkrypcji w osobnym procesie przy starcie, okno pyta `/api/environment`), `__main__.py` (pywebview → `okno_gtk.py` → przeglądarka), `static/` (moduły ES). Funkcje mają własne reguły (plany, karty i walka, mapa, muzyka, PDF-y, nagrania, synchronizacja, kampanie).

## Zasady

- **Wpisany tekst nie może przepaść przy odświeżeniu widoku** (`refresh` po każdym zadaniu): pola z `data-draft` (`collectDrafts`/`restoreDrafts`), imiona mówców (`renderSpeakers` przenosi wpisy), opis hasła zapisuje się przy wyjściu (`leaveEntry`); funkcje zmieniające widok przerywają, gdy zapis się nie udał i użytkownik woli zostać.
- Zapis niezapisanych mówców (`static/sesja.js`) następuje przy zmianie sesji/zakładki i przed kroniką.
- Zamknięcie okna: `confirmClose()` w JS (woła `okno_gtk.py` i `__main__.closing_handler` dla pywebview).
- Zmiany `kampanie.toml` (`campaign_api.py`) idą przez jeden zamek i odmawiają zapisu do pliku z błędem składni (`load_campaigns` widzi go jako pusty); przyjęcie stanu kampanii sprawdza, czy propozycja nie została podmieniona. Zdjęcia haseł: `/api/image`, wczytywane z okna w base64.
- **Odsłuch** idzie przez `/api/audio` (zakresy bajtów, klucz w `?t=`, bo `<audio>` nie wysyła nagłówków). Odtwarzacz: adres nagrania ma `v=` przy każdym wczytaniu (przeglądarka trzyma stare nagranie mimo `no-store`), a zadania podmieniające nagranie (`trim`, `delete`, `archive`) najpierw je puszczają (`releasePlayer`; na Windowsie otwartego pliku nie da się zastąpić).
- Treść pisana przez MG (sceny, plan, punkty mapy, notatki kart) idzie przez `web/api.notes_html`, nie `markdown_html` (ten jest dla tekstu AI): `nl2br`, wcięcia linii zamienione na spacje „em”/twarde (inaczej Markdown robi z nich blok kodu), pusta linia dopisywana przed listą/nagłówkiem pod akapitem (`_keep_layout`); Tab w tych polach wstawia wcięcie (`TAB_AREAS` w `app.js`).
- Tekst od AI przed Markdownem ma escapowane `&` i `<` (bez wstrzykiwania HTML).
- **`replaceChildren` wypisuje `null` jako tekst** - listy dzieci z warunkami filtruj (`.filter(Boolean)`); `el()` puste dzieci pomija sam. `popover` pomija pozycje `null`/`false`.
- Przycisk uruchamiający AI → warunek `aiOn()` (AI OFF, reguła `ai-i-ustawienia`).
- **Linki zewnętrzne z okna GTK** (`okno_gtk.py`): nawigacja i `target=_blank` idą przez `decide-policy`, a `window.open()` przez sygnał `create` (nie przez `decide-policy`!) - oba otwierają `Gtk.UriLauncher` z oknem-rodzicem, bo tylko wtedy GTK przekazuje przeglądarce token aktywacji (Wayland/KDE: bez niego karta otwiera się w tle, fokus zostaje w programie). Dlatego strona otwiera adresy sama (`window.open`), a nie serwer (`webbrowser.open` w procesie bez okna) - wyjątek: pywebview (Windows). Strona ma `javascript-can-open-windows-automatically`, bo `window.open` po `await api(...)` traci gest użytkownika.
- **Dwa interpretery:** serwer okna działa w `.venv` (może importować wszystko), a samo okno na Linuksie to `web/okno_gtk.py` na systemowym `/usr/bin/python3` (GTK 4 + WebKit 6 z Fedory, bez importów z programu). Systemowym Pythonem działają też `doctor.py` (`./sprawdz-srodowisko`) i `desktop.py` (`--instaluj`) - tylko stdlib, żeby działały przy zepsutym `.venv`. Ciężką pracę (transkrypcja, LLM, rclone) okno zleca CLI w podprocesie z `--no-interactive` i `RPG_CHRONICLER_PROGRESS=json`.
- Interakcja z użytkownikiem w oknie zamiast `input()`: sugestia mówców przez `speakers --suggest-only` (zapis do `.mowcy-sugestia.md`), imiona zapisuje okno bezpośrednio (`save_speaker_mapping`).
- Nowy długi etap w CLI → wołaj `progress.report(etap, sesja, zrobione, razem)`; bez zmiennej środowiskowej nic nie wypisuje. Wynik `audio_trim.has_duration_header` (ffprobe) jest zapamiętywany per wersja pliku (ścieżka, rozmiar, data).
- **Skrypty okna to moduły ES** (od 1.030; `<script type="module">`, tryb ścisły): każda deklaracja na najwyższym poziomie ma `export`, a blok importów na początku pliku generuje `web/static_imports.py` (nazwa wyeksportowana przez inny plik, która pojawia się w tym pliku → import). **Po każdej zmianie JS uruchom `.venv/bin/python -m rpg_chronicler.web.static_imports`** - `tests/test_web_static.py` sprawdza aktualność importów, `export` i unikalność nazw. Kod spoza strony woła tylko `window.confirmClose` (ustawione w `app.js`). Typy plików statycznych są w `server.STATIC_TYPES` (Windows bierze `mimetypes` z rejestru, gdzie `.js` bywa `text/plain`, a moduł o złym typie przeglądarka odrzuca). Obrazki (`/api/image`, `/api/plan/image`, `/api/map/image`) idą przez `server.IMAGE_ROUTES`.
- Logikę, którą da się testować bez HTTP, umieszczaj w `web/text.py` (testy: `tests/test_web_text.py`) albo w `*_api.py` (testy `tests/test_web*.py`).
- Zmiana folderów w ustawieniach wymaga ponownego uruchomienia okna (do zrobienia: bez tego).

## Uruchamianie i sprawdzanie

- Uruchamianie: `./rpg-chronicler-okno` (Linux; gdy `.venv` nie działa, skrypt pokazuje komunikat przez `zenity`/`notify-send`), skrót „RPG Chronicles” (Windows: `.venv\Scripts\pythonw.exe -m rpg_chronicler.web`, pywebview z extra `okno`).
- Podgląd bez ekranu: `python -m rpg_chronicler.web.server` wypisuje adres, a `google-chrome --headless=new --screenshot=… "ADRES&s=SESJA&tab=kronika"` robi zrzut (`#s=`, `tab=`, `tryb=` otwierają sesję, `okno=szukaj|notatki|ustawienia|nowosci|discord|popraw|usun|statystyki|uzupelnij` - okno dialogowe, `kampania=KLUCZ&ktab=ogolne|slownik|przed-sesja|glosy|mapa|muzyka|dokumenty&haslo=NAZWA` - kampania; błędy JS: `--enable-logging=stderr`).
- **Same zrzuty nie wystarczą** (1.004 wyszła z niedziałającym odsłuchem): klikaj przez Chrome DevTools Protocol (`--remote-debugging-port`, `websockets` jest w `.venv`) na sztucznych danych (`HOME`, `XDG_*`, `RPG_CHRONICLER_SETTINGS`/`_ENV` w tmp, podmieniona komenda `TaskRunner`); okno `okno_gtk.py` bez ekranu: `dbus-run-session -- mutter --headless --wayland-display X --virtual-monitor 1368x900 -- …` (bez `--virtual-monitor` strona się nie wczytuje).
- Testy: `tests/test_web.py`, `tests/test_web_campaigns.py`, `tests/test_web_recording.py`; **`tests/test_web_browser.py`** - Chrome bez ekranu przez DevTools Protocol przechodzi widoki (sesja, okna dialogowe, zakładki kampanii, hasło, tryb sesji z mapą i walką) na sztucznych danych i nie przepuszcza błędów JS ani 404 (400 z API to obsłużony komunikat); bez Chrome albo `websockets` - pominięty. Dopisuj do niego kroki dla nowych widoków.
