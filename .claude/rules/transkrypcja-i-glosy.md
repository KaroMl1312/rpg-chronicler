---
paths:
  - "src/rpg_chronicler/transcription/**/*.py"
  - "src/rpg_chronicler/transcript.py"
  - "src/rpg_chronicler/voices.py"
  - "src/rpg_chronicler/speakers.py"
  - "src/rpg_chronicler/quality.py"
  - "src/rpg_chronicler/stats.py"
  - "src/rpg_chronicler/web/static/glosy.js"
  - "tests/test_transcript.py"
  - "tests/test_voices.py"
  - "tests/test_quality.py"
  - "tests/test_stats.py"
  - "tests/test_onnx_diarization.py"
  - "tests/test_merge.py"
  - "tests/test_compare.py"
  - "tests/test_audio_blocks.py"
---

# Transkrypcja, rozpoznawanie głosów, jakość i statystyki

`transcription/runner.py`: `load_whisper`/`load_diarization`/`diarize`/`transcribe_audio`, `transcribe_sessions()`. `transcription/merge.py`: `assign_speakers()` - segment → mówca o największym pokryciu (wskaźnik przesuwny). `speakers.py`: `identify_speakers()` - sugestia LLM + `input()` użytkownika.

## Whisper

- Transkrypcja działa tylko na CPU (`device="cpu"`, `int8`); strojenie przez `WHISPER_CPU_THREADS`, `WHISPER_VAD`, `WHISPER_BATCH_SIZE` i komendę `benchmark`.
- Nazwy z kampanii (`Campaign.all_names()`) idą jako `hotwords` (ustawienie `transkrypcja.podpowiedz_nazw`): `compare.fit_hotwords` przycina ją całymi nazwami do `HOTWORDS_MAX_TOKENS` = 150 tokenów - faster-whisper 1.2 dokleja do podpowiedzi do 223 tokenów poprzedniego tekstu, a przy dłuższej podpowiedzi prompt przekraczał 448 tokenów modelu: „The maximum decoding length must be > 0”.
- **Modele Whispera** (`benchmark SESJA --whisper-models medium large-v3-turbo --offset 1800 --save-text DIR`, pomiar 2026-11 na `Warhammer_261105`, 6 wątków): `medium` 0,25× czasu nagrania; `large-v3-turbo` 0,12× (ok. 2,5× szybciej) przy podobnej liczbie słów i jakości tekstu, ale z dłuższymi segmentami (8 segmentów ≥ 25 s na 10 min wobec 0 w medium - gorzej dla przypisania mówców). `large-v3` 0,65× (ok. 2,6× wolniej od medium, ~1 h 20 min na 2 h nagrania): najwięcej tekstu (1356 słów wobec 1137) i najmniej przekręceń zwykłych słów („kawałki stodoły”, „do strzyżenia owieczek”), ale imię „Pan Tomasz” zapisał źle, a medium dobrze. Turbo **musi** działać z `condition_on_previous_text=False` (`transcription/compare.uses_previous_text`), inaczej zapętla się („Tak?” ×34 zamiast monologu MG); z VAD i warunkowaniem jest jeszcze gorzej (241 słów). Domyślnie zostaje `medium`.

## Rozpoznawanie głosów (diaryzacja)

Dwa silniki (`transkrypcja.rozpoznawanie_glosow`, `transcribe/run --glosy`, `config.DIARIZATION_ENGINE`; wybór w `runner.load_diarizer`): `pyannote` (domyślny) i `onnx` - do czasu decyzji użytkownika, który zostaje (docelowo `onnx` pozwoliłby usunąć torch/pyannote: `.venv` ~2 GB → ~0,6 GB). Odciski głosu (`voiceprints.py`) liczy ta sama sieć wybranym silnikiem: `pyannote_embedder` albo `onnx_embedder` (`Models.embed_whole`, w `transcribe` te same modele co rozpoznawanie głosów); odciski obu są porównywalne (to samo pole `model` w `.glosy.json`). **Ścieżka `onnx` nie importuje torcha, torchaudio, torchcodec ani pyannote** (od 1.031): nagranie dekoduje PyAV z faster-whisper (`onnx_diarization.load_audio`), `transcription/audio.py` i pyannote są importowane tylko dla silnika `pyannote`; pilnuje tego `test_onnx_engine_works_without_torch` (blokada importów). Próba 2026-12: odciski ONNX a zapisane z pyannote - cosinus średnio 0,99 (min. 0,97); rozpoznawanie graczy „każda sesja na podstawie pozostałych” (7 sesji, 81 etykiet) bez różnicy (pewne 18/28 wobec 17/27); diaryzacja ONNX na dźwięku z PyAV a z torchaudio: raz lepiej, raz gorzej (Fallout 86,9% wobec 79,3%, Dragonbane 86,5% wobec 88,8%) - to wrażliwość grupowania, nie dekoder (różnica próbek rms 0,0003).
- **`pyannote`:** całe nagranie przepróbkowuje naraz, a torch pada na tensorze > 2 GB („could not create a primitive”, przy 48 kHz od ok. 3 h 6 min), więc `audio.load_for_diarization` podaje dłuższe nagrania jako gotowy dźwięk 16 kHz przeliczony po 10 min z zapasem (wynik identyczny co do próbki); krótsze idą ścieżką jak dotąd. Dekodowanie zakresów (`get_samples_played_in_range`) **nie** nadaje się do kawałków: po przewinięciu AAC jest przesunięte o kilkaset próbek.
- **`onnx`:** te same sieci (segmentation-3.0, WeSpeaker ResNet34-LM) i kroki co pyannote 3.1, ResNet raz na okno zamiast raz na mówcę. Modele bez tokenu w `~/.cache/rpg-chronicler/modele/` (przypięte wersje i SHA-256). Próba 2026-11 na 11 sesjach: średnio 91,9% zgodności z imionami użytkownika (81–98%; odniesienie pochodzi z etykiet pyannote), 0,07–0,09× czasu nagrania (pyannote ok. 0,45×), do 3,8 GB RAM; na tym samym dźwięku 97–99% zgodne z pyannote. Grupowanie jest wrażliwe na drobne różnice dźwięku (dotyczy też pyannote); zmiana progu ani grupowanie średnią tego nie poprawiły. Sherpa-onnx odpadła (57–77% zgodności z pyannote).
- **Próg rozdzielania głosów** (`config.DIARIZATION_THRESHOLD` = 0,7046 jak w pyannote 3.1; kampania: `prog_glosow` w `kampanie.toml` / `Campaign.voice_threshold`, pole w Kampanie → Ogólne nowego okna; jednorazowo `transcribe/run --prog-glosow`; `runner.session_threshold`, pyannote przez `pipeline.instantiate`). Niższy = więcej osobnych głosów. Próba 2026-11 (ONNX, 3 nazwane sesje): 0,65 podniosło Warhammera z 85% do 96% zgodności (podobne głosy Jana i Krzysztofa sklejały się w jeden), ale obniżyło Fallout (87% → 77%) i Dragonbane (86% → 85%) - dlatego próg per kampania, nie globalnie. Rozdzielanie z pomocą profili głosów kampanii (pojedyncze okna albo podgrupy) dawało w Fallout i Dragonbane 2–3 razy więcej głosów albo niższą zgodność - odrzucone.

## Rozpoznawanie graczy po głosie

Po transkrypcji (`transcribe_sessions`) liczą się odciski głosu każdego `SPEAKER_XX` (średnia ważona odcisków jego najdłuższych wypowiedzi, do 120 s mowy; ~10 s na sesję); dla starszych sesji `voices`. Profile głosów kampanii (`voices.campaign_profiles`) powstają na bieżąco z sesji tej kampanii, które mają `.mowcy.json` i `.glosy.json` — nie ma osobnego magazynu, więc poprawki imion od razu zmieniają profile. `NameResolver` ujednolica nazwy (wielkość liter, literówki ≥ 0.85 podobieństwa, gracz z `postacie_graczy` → jego postać). Kilka etykiet może dostać to samo imię (diaryzacja dzieli osoby).

**Poprawki profili** (1.032, zakładka Kampanie → „Głosy”, `static/glosy.js`, `/api/voices` w `campaign_api.voice_profiles`/`voice_action`): profil to każda nazwa z mapowań mówców, więc trafiały tam imiona graczy i literówki, a podpowiedzi dawały je zamiast postaci. `kampanie/<K>/glosy.toml` (`voices.load_overrides`, zapis z wersją przez `session_plans._write`, ponowienie przy konflikcie): `[nazwy]` nazwa z sesji (po `NameResolver`) → nazwa profilu (`rename_profile` przepina też łańcuchy, `restore_names` = „Rozdziel”) i `pomijane` (`set_hidden`: lista je pokazuje, `campaign_profiles` pomija). Pliki `.mowcy.json` sesji zostają bez zmian; statystyki, cytaty i dzienniki poprawek nie widzą. Uszkodzony plik = brak poprawek.

Progi w `voices.py` dobrano testem „każda sesja na podstawie pozostałych” na nazwanych sesjach użytkownika (Warhammer + Fallout, 65 etykiet): „pewne” (najbliższy odcisk ≥ 0.65 i przewaga ≥ 0.10) ~96% trafnych przy ~40% etykiet; „możliwe” (miara łączona ≥ 0.5) ~78%. Zmieniając progi, powtórz taki test. GUI wpisuje pewne rozpoznania w pustej sesji, ale zapisuje je dopiero po zatwierdzeniu (bez autozapisu); terminalowe `speakers` przyjmuje pewną podpowiedź Enterem.

## Jakość i statystyki

**Kontrola jakości** (`quality.py`): `status` pokazuje `!` przy podejrzanych transkrypcjach, `check` podaje szczegóły (z długością nagrania z ffprobe), GUI — ikona ostrzeżenia nad transkrypcją. Progi dobrane na sesjach użytkownika: zwykle 82–107 słów/min i przerwy ≤ 3 min; pętla Whispera = ≥ 8 identycznych wypowiedzi (≥ 3 słowa) pod rząd (krótkie „nie, nie” powtarzają się naturalnie); kopia sesji = ta sama treść tekstu. `fix-loops` (GUI: „Usuń powtórzenia” w okienku uwag) zostawia z każdej pętli pierwszą wypowiedź; kopia .txt/.json trafia do `~/.cache/rpg-chronicler/transkrypcje-poprzednie/<sesja>/<czas>/` (lokalnie), `--undo` / „Przywróć” ją odtwarza (sesja tylko z .txt wraca do samego .txt).

- **Statystyki** (`stats`, przycisk „Statystyki” nad transkrypcją): `stats.session_stats` liczy z segmentów i mapowania mówców (imiona ujednolicone `NameResolver`, gracz → postać) czas mówienia, wypowiedzi (ciągi segmentów jednego mówcy) i słowa; udział MG a graczy; przerwy = ≥ 3 min bez wypowiedzi (`BREAK_SECONDS`), czas gry = od pierwszej do ostatniej wypowiedzi bez przerw. Nagrania użytkownika są zwykle przycięte z ciszy, więc przerw zwykle nie ma. `--campaign K` dodaje sumę (`merge_stats`).
