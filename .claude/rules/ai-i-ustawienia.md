---
paths:
  - "src/rpg_chronicler/llm/**/*.py"
  - "src/rpg_chronicler/prompts/**/*"
  - "src/rpg_chronicler/config.py"
  - "src/rpg_chronicler/settings.py"
  - "src/rpg_chronicler/envfile.py"
  - ".env.example"
  - "src/rpg_chronicler/web/prompts_api.py"
  - "src/rpg_chronicler/web/static/prompty.js"
  - "tests/test_llm.py"
  - "tests/test_prompt_cache.py"
  - "tests/test_prompt_custom.py"
  - "tests/test_settings.py"
  - "tests/test_envfile.py"
  - "tests/test_ai_off.py"
---

# AI, prompty, klucze i ustawienia

## AI i prompty

`llm/`: `LLMClient` (Protocol), `LLMError(retryable)`, `with_retry`, `get_client(provider)`; `claude_code.py` - `claude -p` w podprocesie (plan Pro/Max), bez narzędzi i MCP; `anthropic_api.py` - SDK anthropic, streaming, effort, server-side fallback (beta); `gemini.py` - google-genai, wymuszony odstęp między zapytaniami. `prompts/`: szablony `.md` i `render(name, **pola)`.

Klient LLM tworzony leniwie (`llm.LazyClient`; w testach podmienia się `llm.get_client`), więc brak klucza API nie przeszkadza, gdy nic nie ma do zrobienia.

- Nowy dostawca LLM: klasa z atrybutem `name` i metodą `generate(prompt) -> str`, rzucająca `LLMError(retryable=...)`; dopisać w `llm/__init__.get_client` i w `cli/parser.PROVIDERS`. Import SDK wewnątrz modułu/konstruktora (zależności opcjonalne).
- Prompty edytuj w `prompts/*.md`; dosłowne `{`/`}` muszą być podwojone (`str.format`). Użytkownik może je zmieniać w oknie (menu ☰ → „Prompty AI”, `web/prompts_api.py` + `static/prompty.js`): zmienione leżą lokalnie w `<folder ustawień>/prompty/<nazwa>.md` (`prompts/custom.py`, `custom.template` zamiast pliku z pakietu), `zmiany.json` trzyma sha1 domyślnego z chwili zapisu (ostrzeżenie „nowa wersja”, gdy domyślny się zmienił). W edytorze klamry są pojedyncze: `to_template` podwaja wszystkie poza polami domyślnego szablonu. Zepsuty plik = domyślny z ostrzeżeniem. Nowy prompt → opis i pola w `prompts/catalog.py` (pilnuje `tests/test_prompt_custom.py`).
- **Cache promptów (API Anthropic):** zapytania wołaj przez `llm.generate(client, prompt, prefix)`. `prefix` to stały początek wspólny dla kilku zapytań z rzędu - w szablonie oddzielony linią `---8<---` (`prompts.render_split`) albo kroniki z `prompts.chronicle_blocks` (skrót, słownik i stan kampanii po nowej kronice zaczynają się od tego samego bloku). Klient z `caches_prefix = True` wysyła go jako osobny blok z `cache_control` (5 min), pozostali dostają sklejony tekst. Prefiks musi być **bajt w bajt** taki sam, inaczej cache nie zadziała (testy: `tests/test_prompt_cache.py`). Zmienną treść (numer części, czas, transkrypcja) trzymaj po znaczniku.
- `ClaudeCodeClient` uruchamia `claude` z `cwd=tempfile.gettempdir()`, żeby CLAUDE.md i reguły projektu nie trafiały do promptu kroniki.

## Ustawienia

`config.py` przy imporcie wczytuje `settings.load()`; klucze z pliku (np. `transkrypcja.watki`, `foldery.nagrania`, `ai.dostawca`) nadpisują wartości domyślne. Plik zawiera tylko zmienione klucze; lista dozwolonych kluczy i typów to `settings.FIELDS` (błędne wpisy są pomijane z ostrzeżeniem). `ai.dostawca` ma pierwszeństwo przed `LLM_PROVIDER` z `.env`, a `--provider` przed oboma. Ścieżkę pliku zmienia `RPG_CHRONICLER_SETTINGS` — `tests/conftest.py` ustawia ją na nieistniejący plik, żeby testy nie zależały od ustawień użytkownika.

Nowe ustawienie edytowalne z okna: klucz w `settings.FIELDS`, odczyt w `config.py` przez `_setting()`, pole w `web/api.settings_payload`. Procesy CLI czytają ustawienia przy starcie, więc działają od następnego zadania; foldery wymagają ponownego uruchomienia okna (serwer czyta je przy starcie).

**Klucze API** (`envfile.py`, okno ustawień → „Klucze API”): `envfile.SERVICES` opisuje usługi (Hugging Face, Anthropic, Gemini, Cloudflare) z linkami do stron, gdzie zakłada się klucz. Zapis zmienia w `.env` tylko podane klucze (reszta linii i komentarze zostają, plik 600, atomowo) i **aktualizuje `os.environ` procesu GUI** - komendy CLI dziedziczą środowisko GUI, a `load_into_environ` nie nadpisuje ustawionych zmiennych, więc bez tego dostałyby stary klucz. Kod GUI czyta klucze przez `envfile.get`, nie stałe z `config` (te są z chwili startu). Ścieżkę `.env` zmienia `RPG_CHRONICLER_ENV` (testy: nieistniejący plik). Nowy klucz: `Key` w `SERVICES`, odczyt w `config.py`.

**AI OFF** (1.033, `ai.wylaczone`; okno: Ustawienia → Sztuczna inteligencja, menu ☰ → „AI OFF”, znaczek `#ai-off-badge` obok menu = włączenie z powrotem): bez zapytań do zewnętrznych usług AI (LLM i obrazki Cloudflare); lokalna transkrypcja i rozpoznawanie głosów to nie „AI” w tym sensie i działają zawsze. Bezpieczniki: `llm.get_client` i `images.get_image_client` odmawiają (`config.AI_ENABLED`, `AI_OFF_MESSAGE`; `LLMError(retryable=False)`), a `cli.main` kończy komendy z `cli.needs_ai` (`AI_COMMANDS`, `revise` bez `--undo`, `memory --rebuild`, `recap` poza wysłaniem gotowego tekstu) z `[POMINIĘTO]` i kodem 1. Komendy mieszane: `run` pomija kroniki, `speakers` pyta o imiona bez sugestii AI (`--suggest-only` nic nie robi), `discord` wysyła zapowiedź wpisaną ręcznie (bez `--nowa-zapowiedz`), `encyclopedia` jak `--no-ai`, `backfill.plan(ai=False)` = tylko nieaktualne PDF-y. Okno czyta stan na bieżąco (`settings.ai_enabled()` → `/api/state` `ai`) i ukrywa przyciski AI przez `aiOn()` z `app.js` (`AI_OFF_TEXT` w miejscu pustego skrótu/cytatów/kroniki); gotowe teksty AI zostają widoczne. **Nowy przycisk uruchamiający AI → warunek `aiOn()`**, a nowa komenda AI → `AI_COMMANDS`. `popover` pomija pozycje `null`/`false`. Testy: `tests/test_ai_off.py`, `test_web_browser.py` przechodzi okno też z AI OFF.
