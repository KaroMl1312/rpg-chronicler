---
paths:
  - "src/rpg_chronicler/campaigns.py"
  - "src/rpg_chronicler/context.py"
  - "src/rpg_chronicler/campaign_tools/glossary.py"
  - "src/rpg_chronicler/campaign_tools/memory.py"
  - "src/rpg_chronicler/cli/campaigns.py"
  - "src/rpg_chronicler/web/campaign_api.py"
  - "src/rpg_chronicler/web/static/kampanie.js"
  - "kampanie.przyklad.toml"
  - "tests/test_campaigns.py"
  - "tests/test_glossary.py"
  - "tests/test_memory.py"
  - "tests/test_descriptions.py"
  - "tests/test_web_campaigns.py"
---

# Kampanie: plik, słownik, opisy haseł, pamięć

Obrazki, encyklopedia, dzienniki, „Przed sesją” i pytania do kronikarza: reguła `narzedzia-kampanii`. Profile głosów: `transkrypcja-i-glosy`.

Klucz kampanii = prefiks nazwy sesji przed `_`. Plik `TXT_DIR/kampanie.toml` (format: `kampanie.przyklad.toml`) leży w folderze transkrypcji, więc synchronizuje się z Drive; zapisuje go `campaigns.save_campaigns` (atomowo, komentarze ręczne nie są zachowywane). `load_campaigns()` ma pamięć podręczną unieważnianą po zmianie pliku (GUI działa długo). Kampania jest używana w:
- transkrypcji: `Campaign.all_names()` jako `hotwords` Whispera (ustawienie `transkrypcja.podpowiedz_nazw`; przycinanie do limitu: reguła `transkrypcja-i-glosy`),
- kronice: `context.campaign_context()` = `Campaign.prompt_info()` (opis, postacie graczy, słownik) + kronika poprzedniej sesji tej kampanii (`previous_session()` wg daty z nazwy: `RRMMDD` lub `DD_MM_RRRR`, `campaigns.session_date`),
- sugestii mówców: lista postaci graczy w prompcie; w GUI menu imion przy polach mówców.

Słownik budowany z AI: `glossary KAMPANIA` (wszystkie kroniki) i automatycznie po każdej nowej kronice (`ai.propozycje_slownika`). Propozycje nie trafiają od razu do pliku — czekają w cache (`glossary.load_proposals`/`pending_for`), aż użytkownik je zatwierdzi w zakładce „Kampanie”. Prompt prosi o nazwy w mianowniku i JSON; `parse_response` toleruje tekst wokół JSON-a. Synchronizacja `TXT_DIR`/`SUMMARY_DIR` używa `rclone --update`, żeby starsza wersja z Drive nie nadpisała lokalnych zmian (kampanie, mówcy) i odwrotnie.

**Opisy haseł** (`Campaign.descriptions`, `[Kampania.opisy]` w `kampanie.toml`, nazwa → krótki opis): każda postać gracza i nazwa ze słownika może mieć opis i zdjęcie (`campaigns.set_image`/`image_path`, folder `obrazy/` w `TXT_DIR` - `rclone copy` przenosi podfoldery, `list_sessions` ich nie widzi). Opisy nazw usuniętych ze słownika odpadają przy zapisie. Brakujące opisy uzupełnia `describe KAMPANIA` (GUI: „Uzupełnij z kronik”) i każda encyklopedia z AI - z **tej samej odpowiedzi AI co encyklopedia** (`encyclopedia.ai_entries`, cache), więc bez nowych kronik nic nie kosztuje; istniejących (np. poprawionych ręcznie) nie zmienia, a encyklopedia bierze opis z kampanii przed opisem AI. GUI (zakładka Kampanie): wiersz nazwy z podglądem opisu i miniaturą, dymek z pełnym opisem i zdjęciem (okno: `static/kampanie.js`), kliknięcie → strona hasła (opis zapisuje się przy wyjściu ze strony, zdjęcie od razu). Do promptów kronik opisy na razie nie trafiają.

## Pamięć kampanii

`memory.py`: zwięzły stan świata po ostatniej sesji (sekcje: Drużyna, Zasoby i ekwipunek, Gdzie jesteśmy, Otwarte wątki, Ważni BN-i, Zamknięte wątki; prompt `prompts/campaign_state.md`). Po każdej nowej kronice (`ai.pamiec_kampanii`) AI aktualizuje stan — gdy stanu nie ma, buduje go ze wszystkich kronik kampanii. Wynik to **propozycja** w cache; kolejne kroniki przed zatwierdzeniem aktualizują tę propozycję. Zatwierdza użytkownik (GUI: zakładka „Kampanie”, z możliwością poprawek; CLI: `memory KAMPANIA --accept`). Do kroniki sesji trafia (`context.campaign_context`) tylko stan sprzed tej sesji (`memory.is_before`; stan bez nagłówka = wpisany ręcznie, zawsze), a stan aktualizuje się tylko kroniką sesji nowszej niż ta, po której go zapisano — ponowne pisanie starszej kroniki nie cofa stanu. Gdy propozycja sprzed sesji czeka na zatwierdzenie (`memory.unaccepted_warning`), `summarize` wypisuje ostrzeżenie, a GUI przed generowaniem kroniki pyta („Otwórz Kampanie” / „Generuj mimo to”) - kronika dostałaby tylko stan zatwierdzony.
