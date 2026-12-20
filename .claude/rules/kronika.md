---
paths:
  - "src/rpg_chronicler/summary.py"
  - "src/rpg_chronicler/context.py"
  - "src/rpg_chronicler/chronicle.py"
  - "src/rpg_chronicler/chronicle_events.py"
  - "src/rpg_chronicler/chronicle_pdf.py"
  - "src/rpg_chronicler/after_chronicle.py"
  - "src/rpg_chronicler/revision.py"
  - "src/rpg_chronicler/discord.py"
  - "src/rpg_chronicler/notes.py"
  - "src/rpg_chronicler/search.py"
  - "src/rpg_chronicler/textmatch.py"
  - "src/rpg_chronicler/cli/chronicles.py"
  - "src/rpg_chronicler/prompts/summary*.md"
  - "src/rpg_chronicler/prompts/events.md"
  - "src/rpg_chronicler/prompts/brief.md"
  - "src/rpg_chronicler/prompts/quotes.md"
  - "src/rpg_chronicler/prompts/revise.md"
  - "src/rpg_chronicler/prompts/teaser.md"
  - "tests/test_summary.py"
  - "tests/test_brief.py"
  - "tests/test_quotes.py"
  - "tests/test_revise.py"
  - "tests/test_discord.py"
  - "tests/test_notes.py"
  - "tests/test_search.py"
---

# Kronika: pisanie, skrót, cytaty, poprawki, PDF, Discord

## Przepływ podsumowania

`summarize_sessions` → dla sesji z transkrypcją bez podsumowania: wczytaj mapowanie mówców → jeśli brak i tryb interaktywny, zapytaj i wywołaj `identify_speakers`; jeśli nieinteraktywny i brak `--allow-unnamed`, pomiń → `chronicle_source()`: lista wydarzeń z części (kronika w dwóch krokach) albo `transcript.compact_for_llm(mapping)` (bez czasów, sklejone wypowiedzi — oszczędność tokenów) → `render("summary", ..., source=...)` → `with_retry(client.generate)` → zapis → `after_chronicle.run_all`: skrót, cytaty, propozycje słownika, propozycja stanu kampanii.

**Długość kroniki** (`prompts/summary.md`): zwięźle, ale wszystkie ważne wydarzenia; od 1.032 luźniej („opowieść, nie raport”) z sekcją „Poziom szczegółów” - walka = z kim, przełomowy moment, wynik i straty (bez rund i ataków), eksploracja = ogólna trasa + tylko miejsca, gdzie coś się stało (prośba użytkownika: kroniki były zbyt drobiazgowe; tak samo `prompts/events.md`, żeby lista wydarzeń nie podsuwała szczegółów); punkty tylko dla konkretów (łupy, pieniądze, ustalenia, transakcje, decyzje), nie dla każdej akcji graczy; zakaz pomijania imion, miejsc i przedmiotów zostaje (korzystają z nich słownik, encyklopedia, dziennik). **Nie dodawaj limitu słów ani liczby sekcji** - użytkownik miał je wcześniej i AI wycinało wtedy kawałki sesji. Typowa kronika ma 600–1000 słów (3–5 min czytania); za długie były te, w których AI wypunktowało każdą akcję (50–75 punktów).

## Kronika w dwóch krokach

Gdy `ai.kronika_etapami` (domyślnie włączone) i transkrypcja ma ponad ~1 h (`Transcript.split_parts`, części po `CHRONICLE_PART_SECONDS` = 45 min, cięcie przy zmianie mówcy, krótka końcówka dołącza do poprzedniej): z każdej części AI robi rzeczową listę wydarzeń z cytatami (`prompts/events.md`, z kontekstem: kampania, stan kampanii, wydarzenia poprzedniej części), a kronika (`prompts/summary.md`, pole `{source}`) powstaje z połączonych list zamiast z całej transkrypcji. Listy części są w `~/.cache/rpg-chronicler/wydarzenia/<sesja>/<sha1 promptu>.md` — przerwany przebieg ani `summarize --force` nie powtarzają zapytań, dopóki nie zmieni się transkrypcja, mówcy, kontekst ani prompt. Krótsze sesje idą jednym krokiem jak dawniej.

## Skrót

Po każdej nowej kronice (`ai.skrot_kroniki`, domyślnie włączone) AI pisze skrót z `prompts/brief.md`: **jeden akapit ciągłej opowieści** (6–10 zdań, ~1000 znaków), chronologicznie, z wydarzeniami łączonymi przyczyną i skutkiem, prostym językiem, kończący się tym, gdzie drużyna była na końcu sesji. Tak chce użytkownik — lista punktów („co się stało” w wyliczance) mu nie odpowiadała. Przykład stylu w prompcie jest celowo z wymyślonej kampanii, żeby AI nie przenosiło treści między kampaniami. Skrót jest nieaktualny, gdy kronika jest od niego nowsza (`chronicle.brief_is_current`); `brief` bez `--force` uzupełnia tylko brakujące/nieaktualne. W GUI przełącznik „Kronika / Skrót” w zakładce Kronika; w PDF ramka „W skrócie” na początku (PDF jest nieaktualny także, gdy skrót jest od niego nowszy).

## Cytaty

Po każdej nowej kronice (`ai.cytaty`, domyślnie włączone) AI wybiera wypowiedzi z gry (`prompts/quotes.md`, JSON z polem `czas`): co najmniej po jednej każdej postaci graczy obecnej na sesji (`after_chronicle.session_characters`: mapowanie mówców przez `NameResolver`, bez MG; bez mapowania - postacie z kampanii) plus 2–3 najciekawsze od kogokolwiek; najwyżej liczba postaci + 3 (bez postaci: 3–5). Źródło: sekcje „### Cytaty” z listy wydarzeń, jeśli mają czasy (`- [g:mm:ss] Postać: „…”`; kronika w dwóch krokach - tanio), a w przeciwnym razie transkrypcja z czasami (`Transcript.compact_for_llm(timestamps=True)`: wiersz `[g:mm:ss] MÓWCA: …`, długie wypowiedzi dzielone co 30 s). **Czas cytatu podaje AI, nie zgadujemy go dopasowaniem tekstu**; kod tylko zamienia go na fragment nagrania (`Transcript.line_span`: segment zaczynający się najbliżej, ≤ 2 s, plus kolejne segmenty tego mówcy do 30 s) i zapisuje `[początek–koniec]` (koniec w górę). Czas spoza transkrypcji jest pomijany - cytat zostaje bez odsłuchu. GUI: przycisk odsłuchu przy cytacie z czasem (z zapasem 1 s przed i 4 s po - czasy Whispera bywają za wczesne, lepiej dłużej niż uciąć). Kronika jest na początku promptu (ten sam prefiks co skrót, słownik i stan kampanii - cache w API). Cytaty trafiają na koniec PDF (sekcja „Cytaty sesji”; PDF jest nieaktualny, gdy cytaty są od niego nowsze) i pod zapowiedź na Discordzie (`discord.description_with_quotes`, cytaty, które nie mieszczą się w limicie 4000 znaków, odpadają; `--no-quotes` / przełącznik w oknie wysyłki). W GUI trzecia pozycja przełącznika „Kronika / Skrót / Cytaty”; pasek nad kroniką ma tylko „Popraw…”, „PDF”, „Wyślij na Discord”, reszta w menu „⋯” (pasek musi się mieścić w oknie 1024 px). Dla starszych sesji: `quotes`.

## Poprawka i wyszukiwarka

- **Poprawka poleceniem** (`revise`, „Popraw…” w zakładce Kronika): `revision.revise_chronicle` daje AI kronikę, materiał źródłowy (lista wydarzeń `_wydarzenia.md`, a gdy jej nie ma - transkrypcja) i polecenie (`prompts/revise.md`: zmień tylko to, czego dotyczy polecenie). Poprzednia wersja trafia do `~/.cache/rpg-chronicler/kroniki-poprzednie/<sesja>/` (lokalnie, nie na Drive); `--undo` / „Cofnij poprawkę” przywraca najnowszą. Odpowiedź krótsza niż 30% kroniki jest odrzucana (`RevisionError`). Po poprawce odświeża się skrót (`ai.skrot_kroniki`); słownika i stanu kampanii poprawka nie rusza.
- **Wyszukiwarka** (`search`, okno Ctrl+F): `textmatch` porównuje początki słów (min. 4 litery) z wariantem bez ruchomego „e” (kupiec → kupca, Marek → Marka); nieregularnej odmiany (ojciec → ojca) nie łapie. Zapytanie z kilku słów musi trafić w okno do 3 kolejnych wypowiedzi, zaczynające się od wypowiedzi z którymś ze słów. Wyniki od najstarszej sesji (w sesji: kronika, potem transkrypcja wg czasu). GUI trzyma transkrypcje w `TranscriptCache` (odświeżane po zmianie pliku).

## Udostępnianie (PDF, Discord)

Wysyłka jest ręczna (przycisk w zakładce Kronika albo `discord SESJA`): wiadomość = osadzenie z tytułem kroniki (pierwsza linia), zapowiedzią i stopką „system · data sesji” + PDF w załączniku. Zapowiedź pisze AI (`prompts/teaser.md`) tylko, gdy nie ma pliku zapowiedzi — GUI pozwala ją poprawić przed wysłaniem. Ponowna wysyłka wymaga `--force` (GUI dodaje go sam po potwierdzeniu w oknie). **Stan wysyłki** (`chronicle.discord_state`): nie wysłano / wysłano / na Discordzie starsza wersja (kronika zmieniona po dacie wysyłki - poprawka, nowa kronika); widać go na liście sesji (samolot przy sesji, ostrzegawczy przy starszej wersji), nad kroniką i w kolumnie DISCORD `status`. Discord nie pozwala webhookowi przejrzeć kanału, więc kroniki wysłane, zanim aplikacja zapisywała wysyłki (albo ręcznie), oznacza się samemu: menu „⋯” w zakładce Kronika → „Oznacz jako wysłaną na Discord” / `discord SESJA --oznacz` (`--odznacz` usuwa znacznik, wiadomość zostaje). Webhooki per kampania są w **lokalnych** ustawieniach (`[discord] Kampania = "url"`, `settings.DYNAMIC_SECTIONS`), nie w `kampanie.toml`, bo adres pozwala pisać na kanał, a plik kampanii trafia na Drive. Discord wymaga własnego `User-Agent` (`DiscordBot (...)`), domyślny z urllib bywa blokowany.

PDF: emoji są usuwane (`chronicle_pdf.strip_emoji`) — systemowa czcionka Noto Color Emoji jest w formacie COLRv1, którego poppler (przeglądarka PDF w GNOME) nie wyświetla, a jednokolorowa Noto Emoji też miała puste glify. WeasyPrint dzieli wyrazy po polsku (`lang="pl"`, `hyphens: auto`).

## Sesje bez nagrania

**Sesje bez nagrania** (`notes.py`, `add-session`, GUI: „+” nad listą sesji / Ctrl+N): `<nazwa>.notatki.md` w `TXT_DIR` (na Drive jak transkrypcje); `list_sessions` je widzi, `Session.has_notes`, `has_source` = transkrypcja albo notatki (`has_transcript` zostaje fałszywe - mówcy, statystyki, jakość, cytaty po prostu ich nie dotyczą). Nazwa `Kampania_RRMMDD` z kampanii i daty (`notes.session_name`, istniejąca sesja = odmowa). Kronika z promptu `prompts/summary_notes.md` (notatki to zwykle punkty MG: rozwiń w opowieść, **nie dopisuj zdarzeń**, długość wg ilości materiału), bez mówców i dwóch kroków; po niej skrót, słownik i stan kampanii, **bez cytatów** (też w `backfill`). Lista obecnych zastępuje mapowanie mówców (`after_chronicle.session_characters`, `diary.was_present`). Notatki są materiałem poprawki kroniki i wyszukiwarki (`KIND_NOTES`, razem z transkrypcjami). Kronika starsza od notatek = nieaktualna (`notes.chronicle_is_stale`, etap na liście i ostrzeżenie w GUI). PDF i stopka Discorda mają adnotację „spisana z notatek Mistrza Gry” (`notes.ANNOTATION`). W GUI zakładka „Transkrypcja” nazywa się wtedy „Notatki” (podgląd + „Edytuj notatki…”), a „Mówcy” jest ukryta.
