# CLAUDE.md — rpg-chronicler

Opis projektu dla modelu AI pracującego w tym repozytorium. Kod, komentarze, komunikaty CLI i commity są **po polsku** — trzymaj się tego.

Tu jest tylko to, co potrzebne w każdej sesji. Szczegóły modułów (jak działają, decyzje użytkownika, wnioski z prób) są w regułach `.claude/rules/` - spis niżej.

## Cel aplikacji

`rpg-chronicler` to narzędzie Mistrza Gry do całej pracy wokół sesji RPG (okno + CLI):
- **przed sesją:** plany sesji ze scenami, karty postaci/BN-ów/przeciwników/potworów z szablonów kampanii, muzyka, słownik i pamięć kampanii, „Poprzednio…”, pomysły i notatki MG; dane przygotowań synchronizowane między komputerami przez Drive;
- **przy stole:** tryb sesji (dotyk, Surface), okno walki z mapką, notatki z czasem nagrania, muzyka w mpv, nagrywanie z mikrofonu;
- **po sesji** (pierwotny rdzeń):
1. pobiera nagrania sesji RPG z Google Drive (przez `rclone`),
2. transkrybuje je lokalnie na CPU (faster-whisper, model `medium`, język `pl`) z rozpoznawaniem mówców (pyannote),
3. pozwala przypisać etykietom `SPEAKER_XX` imiona/role (z podpowiedzią LLM),
4. generuje klimatyczne „kroniki sesji” przez LLM (Claude Code / API Anthropic / Gemini) - z planem i notatkami z gry,
5. wysyła transkrypcje i podsumowania z powrotem na Google Drive.

Ma też okno (HTML w WebKit/WebView, serwer w `.venv`) — reguła `okno`.

## Uruchamianie i testy

Projekt ma własne środowisko `.venv` na **Pythonie 3.11** (systemowy `python` to 3.15, a dla niego nie ma `onnxruntime`, którego wymaga faster-whisper). Torch, torchaudio i **torchcodec** muszą być w wersji **CPU** z indeksu PyTorch — zwykły `pip install` ściąga wersje z CUDA (~4 GB więcej), a torchcodec z PyPI wymaga bibliotek CUDA (`libnvrtc`) i bez nich pyannote nie odczyta plików. Zawsze używaj `.venv/bin/...`:

```bash
./sprawdz-srodowisko                     # sprawdza okno, .venv, narzędzia i konfigurację (np. po aktualizacji Fedory)
./sprawdz-srodowisko --napraw            # odtwarza .venv: python3.11, torch/torchaudio/torchcodec CPU, potem -e .[dev,anthropic,gemini]
.venv/bin/rpg-chronicler                 # = rpg-chronicler run (sync → transkrypcja → podsumowania → upload)
.venv/bin/python -m rpg_chronicler status
.venv/bin/python -m pytest               # testy (szybkie, bez modeli i sieci)
./rpg-chronicler-okno                    # okno programu (--przegladarka: w przeglądarce)
./rpg-chronicler-okno --instaluj         # wpis w menu aplikacji (~/.local/share); --pulpit dodaje skrót na pulpicie; --odinstaluj usuwa
```

Komendy CLI: `rpg-chronicler --help`, opcje w `cli/parser.py`. Bez komendy = `run`. Większość przyjmuje opcjonalną listę nazw sesji; `--provider` wybiera LLM; `--interactive/--no-interactive` (domyślnie: czy stdin to TTY — dla crona tryb nieinteraktywny).

## Reguły modułów

Reguła wczytuje się sama po odczycie albo edycji pasującego pliku. Samo przeszukanie kodu (`grep`, `sed -n`) może jej nie wczytać, więc **przed zmianą w module przeczytaj jego regułę**.

| Reguła | Czego dotyczy |
|---|---|
| [okno](.claude/rules/okno.md) | całe `web/`: serwer, moduły JS, okno GTK, sprawdzanie w przeglądarce |
| [plany-i-tryb-sesji](.claude/rules/plany-i-tryb-sesji.md) | plany, sceny, notatki z sesji, ekran trybu sesji |
| [karty-i-walka](.claude/rules/karty-i-walka.md) | karty postaci/BN-ów/potworów i ich szablony, okno walki z mapką |
| [mapa](.claude/rules/mapa.md) | mapy kampanii, punkty, trasa drużyny |
| [muzyka](.claude/rules/muzyka.md) | playlisty, odtwarzacz mpv, szukanie utworów |
| [pdf-przy-scenach](.claude/rules/pdf-przy-scenach.md) | zakładki do stron PDF, otwieranie w Okularze |
| [kampanie](.claude/rules/kampanie.md) | `kampanie.toml`, słownik, opisy haseł, pamięć kampanii, zakładka Kampanie |
| [narzedzia-kampanii](.claude/rules/narzedzia-kampanii.md) | obrazki AI, „Poprzednio…”, pomysły, notatki MG, imiona, pytania, encyklopedia, dzienniki |
| [synchronizacja-i-kopie](.claude/rules/synchronizacja-i-kopie.md) | Google Drive, synchronizacja danych kampanii z konfliktami, kopie zapasowe |
| [porzadki](.claude/rules/porzadki.md) | „Uzupełnij brakujące”, archiwum, zakończenie kampanii, usuwanie |
| [kronika](.claude/rules/kronika.md) | pisanie kroniki, skrót, cytaty, poprawki, wyszukiwarka, PDF, Discord, sesje z notatek |
| [transkrypcja-i-glosy](.claude/rules/transkrypcja-i-glosy.md) | Whisper, diaryzacja, odciski głosu, kontrola jakości, statystyki |
| [nagrania](.claude/rules/nagrania.md) | nagrywanie z mikrofonu, filtr, przycinanie ciszy |
| [ai-i-ustawienia](.claude/rules/ai-i-ustawienia.md) | dostawcy LLM, prompty i ich cache, ustawienia, klucze API, AI OFF |
| [windows-i-ci](.claude/rules/windows-i-ci.md) | instalator Windows, GitHub Actions, `.venv`, `sprawdz-srodowisko` |

**Nowy moduł albo zmiana działania → opis do reguły (w `paths` dopisz pliki), tutaj najwyżej wiersz w spisie.** Rozmiaru tego pliku, spisu i ścieżek pilnuje `tests/test_claude_md.py`.

## Struktura

```
src/rpg_chronicler/       # moduły podstawowe; opis każdego w jego docstringu
  config.py               #   WSZYSTKIE stałe: ścieżki, remote'y rclone, modele, wątki, retry; własny loader .env
  session.py, transcript.py  # Session (nazwa + ścieżki, list_sessions), Transcript (JSON ⇄ .txt)
  cli/                    # komendy: parser (argparse), sessions (przebieg), audio, chronicles, campaigns, common
  web/                    # okno: server.py, *_api.py, text.py (logika bez HTTP), static/ (moduły ES)
  llm/, prompts/          # dostawcy LLM; szablony promptów .md
  transcription/          # faster-whisper, diaryzacja (pyannote albo ONNX), odciski głosu
  campaign_tools/         # funkcje kampanii (zakładka Kampanie); __init__ bez importów
  maintenance/            # archiwum, usuwanie, kopie, uzupełnianie; __init__ bez importów
  storage/                # drive.py (pliki sesji), campaign_sync.py (dane kampanii, z konfliktami)
tests/                    # pytest; conftest.py: HOME/XDG_* zawsze w tmp (autouse), fixture `workspace`
windows/, instaluj-windows.bat   # instalator i konsola na Windowsa
kampanie.przyklad.toml    # przykład formatu; właściwy plik kampanii jest w TXT_DIR
.env / .env.example       # sekrety: HUGGINGFACE_TOKEN, GEMINI_API_KEY, ANTHROPIC_API_KEY, LLM_PROVIDER, CLOUDFLARE_*
```

Funkcja okna ma zwykle trzy części: moduł (`music.py`), API (`web/music_api.py`) i skrypt (`web/static/muzyka.js`).

## Model danych i konwencje plików

**Sesja** = jedno nagranie identyfikowane nazwą pliku bez rozszerzenia, np. `Warhammer_261015`. Prefiks przed pierwszym `_` to klucz kampanii w `kampanie.toml` (brak sekcji → system = prefiks; brak `_` → system „RPG”).

Pliki (katalogi lokalne z `config.py`, domyślnie w `~/Documents/`):

| Plik | Katalog | Opis |
|---|---|---|
| `<nazwa>.m4a/.mp3/.wav/.flac/.ogg` | `AUDIO_DIR` | nagranie |
| `<nazwa>.transkrypcja.json` | `TXT_DIR` | **źródło prawdy** transkrypcji (`Transcript.to_dict`, `version=1`) |
| `<nazwa>.txt` | `TXT_DIR` | wersja do czytania, generowana z JSON; starsze sesje mają tylko .txt |
| `<nazwa>.mowcy.json` | `TXT_DIR` | mapowanie `{"SPEAKER_00": "MG", ...}` |
| `<nazwa>.notatki.md` | `TXT_DIR` | sesja bez nagrania: notatki MG zamiast transkrypcji; 1. linia opcjonalnie `<!-- obecni: A, B -->` |
| `<nazwa>.mowcy-sugestia.md` | `TXT_DIR` | ostatnia sugestia AI co do mówców (`.md`, żeby nie była brana za transkrypcję) |
| `<nazwa>_podsumowanie.txt` | `SUMMARY_DIR` | kronika wygenerowana przez LLM |
| `<nazwa>.glosy.json` | `TXT_DIR` | odciski głosu mówców (wektory wespeaker) do rozpoznawania graczy |
| `<nazwa>_skrot.txt` | `SUMMARY_DIR` | skrót kroniki: jeden akapit opowieści o najważniejszych wydarzeniach (AI) |
| `<nazwa>_cytaty.txt` | `SUMMARY_DIR` | cytaty z sesji (po jednym na postać + 2–3 najciekawsze), linie `[0:05:34–0:05:44] „cytat” — Postać` (czas = fragment nagrania do odsłuchu, opcjonalny; AI, można poprawiać ręcznie) |
| `<nazwa>_zapowiedz.txt`, `_kronika.pdf`, `_discord.json` | `SUMMARY_DIR` | zapowiedź na Discord, PDF kroniki, kiedy wysłano (`recznie: true` = oznaczone bez wysyłania) |
| `stan-kampanii-<kampania>.md` | `TXT_DIR` | pamięć kampanii (zatwierdzona), 1. linia `<!-- po sesji: NAZWA -->` |
| `<nazwa>_wydarzenia.md` | `SUMMARY_DIR` | lista wydarzeń z części transkrypcji (krok pośredni kroniki w dwóch krokach) |
| `encyklopedia-<kampania>.md`, `.pdf` | `SUMMARY_DIR` | encyklopedia kampanii (komenda `encyclopedia`, przycisk w zakładce Kampanie) |
| `dziennik-<kampania>-<postać>.md`, `.pdf` | `SUMMARY_DIR` | dziennik postaci (komenda `diary`, zakładka Kampanie); spacje w imieniu → `_` |
| `poprzednio-<kampania>.md` | `SUMMARY_DIR` | „Poprzednio w kampanii…” (`recap`), 1. linia `<!-- po sesji: NAZWA -->` |
| `pomysly-<kampania>.md` | `SUMMARY_DIR` | pomysły na wydarzenia najbliższej sesji (`ideas`), nagłówek jak wyżej; tylko dla MG |
| `notatki-mg-<kampania>.md`, `.pdf` | `SUMMARY_DIR` | notatki MG przed sesją (`gm-notes`), nagłówek jak wyżej; nie trafiają na Discord |
| `kampanie.toml` | `TXT_DIR` | kampanie: system, opis świata, postacie graczy, słownik nazw, próg rozdzielania głosów, opisy haseł `[K.opisy]` (synchronizowany z Drive) |
| `obrazy/<kampania>/<nazwa>.jpg/.png/.webp` | `TXT_DIR` | zdjęcia haseł (postacie, BN-i, miejsca…); nazwa pliku = nazwa hasła małymi literami, `_` zamiast spacji |

Format linii .txt: `[SPEAKER_00] [12.34s -> 15.67s] tekst` lub (stare, bez mówców) `[12.34s -> 15.67s] tekst`. `load_transcript` preferuje JSON, a w razie braku parsuje .txt. Komenda `migrate` tworzy JSON z .txt, nie ruszając .txt.

Stan przetwarzania wynika **wyłącznie z istnienia plików** (`Session.has_*`) — nie ma bazy danych. Każdy krok pomija sesje już przetworzone (chyba że `--force`). `sync` pobiera też gotowe transkrypcje/podsumowania z Drive, żeby nie powtarzać pracy.

Dane przygotowań kampanii (plany, karty, mapy, muzyka, PDF-y, imiona) to małe osobne pliki w `TXT_DIR/kampanie/<Kampania>/`, edytowane na kilku komputerach.

## Zasady przy zmianach

- **Wersja i nowości przy każdym commicie:** 1.000 = pierwsze wydanie publiczne (2026-11-22). Każdy commit podbija `VERSION` w `version.py` o 0.001 (1.001, 1.002…) i dopisuje na górze `src/rpg_chronicler/nowosci.md` sekcję `## WERSJA – RRRR-MM-DD` z punktami po polsku dla użytkownika (co dodano / poprawiono, bez szczegółów technicznych). `tests/test_version.py` pilnuje zgodności i kolejności. Pakiet pip normalizuje wersję (1.001 → 1.1) - to nic.
- **Bez treści z podręczników i z kampanii użytkownika w repozytorium:** żadnych statystyk/zasad systemów RPG, nazw z ich światów ani imion postaci z kampanii użytkownika (repo jest publiczne). W testach, przykładach i promptach - zwykłe polskie imiona i nazwy (Jan Kowalski, Pan Tomasz, Krzysztof, Lublin, Radom).
- Licencja: PolyForm Noncommercial 1.0.0 (`LICENSE`, linia `Required Notice` musi zostać). `README.md` jest dla obcych użytkowników (instalacja, wymagania) - aktualizuj go przy nowych wymaganiach i większych funkcjach. Do repozytorium nie trafiają dane sesji ani prawdziwe imiona graczy.
- Nowe ustawienia → stała w `config.py` i klucz w `settings.FIELDS`; sekrety tylko z `.env` (nigdy w kodzie, `.env` jest w `.gitignore`).
- Komunikaty dla użytkownika: `print` z prefiksami `[SUKCES]`, `[BŁĄD]`, `[OSTRZEŻENIE]`, `[INFO]`, `[POMINIĘTO]`, `[PORAŻKA]`. Błąd pojedynczej sesji nie przerywa całego przebiegu.
- Ciężkie biblioteki (torch, faster-whisper, pyannote) importuj tylko w `transcription/` i leniwie z komend w `cli/`, żeby `status`, testy itp. działały szybko i bez nich.
- `doctor.py`, `desktop.py` i `web/okno_gtk.py` działają na systemowym Pythonie, nie w `.venv` - tylko stdlib (`okno_gtk.py` także GTK/WebKit), bez importów z `.venv`.
- **Windows:** każdy `open`/`read_text`/`write_text` i `subprocess` z `text=True` musi mieć `encoding="utf-8"`; kod tylko dla Linuksa - `skipif(sys.platform == "win32")` w testach.
- Testy: używaj fixture `workspace` (monkeypatch ścieżek w `session`, `FakeLLM` zamiast `llm.get_client`; ustawienia dodatków w `after_chronicle`, dwóch kroków w `chronicle_events`). Testy nie mogą wymagać modeli, sieci, `rclone` ani `claude`.
- **Po każdej zmianie JS** uruchom `.venv/bin/python -m rpg_chronicler.web.static_imports`; nowy widok → kroki w `tests/test_web_browser.py`.
- **AI:** zapytania przez `llm.generate(client, prompt, prefix)`, prompty w `prompts/*.md` (dosłowne klamry podwojone).
- **Każda zmiana korzystająca z AI musi dać się wyłączyć przełącznikiem AI OFF** (`ai.wylaczone`): przy wyłączonym AI program nie wysyła żadnych zapytań do zewnętrznych usług AI (LLM, obrazki), a reszta funkcji działa dalej. Nowa komenda → `cli.AI_COMMANDS` (komenda mieszana pomija tylko część z AI), nowy klient usługi → odmowa przy `config.AI_ENABLED = False`, nowy przycisk w oknie → warunek `aiOn()`, do tego test w `tests/test_ai_off.py`. Szczegóły: reguła `ai-i-ustawienia`.
- **Nowe dane przygotowań** → małe osobne pliki w `kampanie/<Kampania>/`, zapis ze sprawdzeniem wersji (`session_plans._write`, `VersionConflict`), bo synchronizacja w tle mogła podmienić plik.
- Zapisy transkrypcji przez `_write_atomic` (plik `.part` + `os.replace`).
- Nowy długi etap w CLI → wołaj `progress.report(etap, sesja, zrobione, razem)`; bez zmiennej środowiskowej nic nie wypisuje.

## Zależności zewnętrzne

- `ffmpeg`/`ffprobe` (przycinanie ciszy, nagrywanie).
- Opcjonalnie `git` (kopie zapasowe kampanii), Okular (PDF-y przy scenach na stronie; też Evince/SumatraPDF), `mpv` (muzyka na sesji), `yt-dlp` (linki z serwisów wideo w mpv) i `pdftoppm`/`pdfinfo` z poppler-utils (mapa z PDF-a).
- `rclone` z remote'em `gdrive:` (foldery: `Audio_sesje_rpg`, `Transkrypcje_rpg`, `Podsumowania_rpg`).
- Token HuggingFace z akceptacją licencji `pyannote/speaker-diarization-3.1`.
- Dla `claude-code`: zainstalowane i zalogowane CLI `claude`.
- Python ≥ 3.11 (`tomllib`).
