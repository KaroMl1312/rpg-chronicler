# Nowości

## 1.037 – 2026-12-20

- Porządki w opisie projektu dla asystenta AI, który pomaga rozwijać program: krótki plik główny i osobne opisy modułów. W działaniu programu nic się nie zmienia.

## 1.036 – 2026-12-19

- **Kopie zapasowe kampanii:** raz dziennie, jeszcze przed synchronizacją z Google Drive, program zapisuje na tym komputerze stan wszystkich kampanii (słownik, plany, karty, mapy, muzyka, zdjęcia). Dzięki temu przypadkowo skasowana mapa albo nadpisana karta da się odzyskać, nawet gdy zmiana przeszła już na drugi komputer. Kopie to historia zmian w repozytorium git: zostają wszystkie wersje, a niezmienione mapy i zdjęcia nie zajmują miejsca drugi raz.
- Menu ☰ → „Kopie zapasowe kampanii…”: lista kopii, „Zrób kopię teraz” i przywracanie wszystkich kampanii albo tylko jednej, z listą plików, które się zmienią. Obecny stan zapisuje się wcześniej jako nowa kopia, więc przywrócenie można cofnąć; to, co dodano po zrobieniu kopii, zostaje.
- Kopie wymagają zainstalowanego programu git. Wyłączyć je albo wybrać inny folder (np. na drugim dysku) można w Ustawieniach → „Kopie zapasowe kampanii”.

## 1.035 – 2026-12-18

- **PDF-y przy scenach:** w planie sesji każda scena może mieć zakładki do stron podręcznika albo przygody („📖 PDF-y sceny”: opis, plik z folderu PDF-ów i numer strony; „▶” od razu sprawdza, czy to ta strona). W trybie sesji zakładki sceny są przyciskami pod jej opisem, a dotknięcie otwiera PDF w Okularze na właściwej stronie - w jednym oknie Okulara, żeby nie zajmować pamięci.
- Zakładki przydatne na każdej sesji (zasady, tabele, bestiariusz) dodaje się w zakładce Kampanie → Dokumenty; w trybie sesji są pod przyciskiem „📖 PDF” razem z zakładkami bieżącej sceny.
- Każda kampania może mieć własny folder z PDF-ami (Kampanie → Dokumenty → „Wybierz folder…”); bez niego program szuka w ogólnym folderze z ustawień (domyślnie Dokumenty). Folder pamięta każdy komputer osobno, a PDF-y zostają na dysku - program nie kopiuje ich na Google Drive. Brakujący plik jest wyszarzony.

## 1.034 – 2026-12-18

- Poprawiony test przełącznika AI OFF, który nie przechodził na komputerach bez bibliotek transkrypcji (automatyczne testy na GitHubie).

## 1.033 – 2026-12-17

- Nowy przełącznik **AI OFF** (menu ☰ → „Sztuczna inteligencja” albo Ustawienia → „Wyłącz AI”): program działa wtedy bez zewnętrznych usług AI. Znikają przyciski kronik, skrótów, cytatów, obrazków, poprawek, pytań do kronikarza, pomysłów, imion na poczekaniu i dzienników, a „Przetwórz wszystko” robi tylko transkrypcję i wysyłkę na Drive. Transkrypcja, rozpoznawanie głosów, plany sesji, karty, walka, mapy, muzyka i nagrywanie działają jak dotąd; teksty napisane wcześniej przez AI zostają. Gdy AI jest wyłączone, obok menu widać znaczek „AI OFF” - kliknięcie włącza je z powrotem.
- Przy wyłączonym AI kronikę można nadal wysłać na Discord z własną zapowiedzią, a mówców nazwać ręcznie (z podpowiedziami z rozpoznania głosu).

## 1.032 – 2026-12-17

- Nowa podzakładka **Kampanie → Głosy**: lista głosów, z których okno podpowiada mówców nowych sesji, z liczbą sesji i minut mowy. Jeśli głos zapisał się pod imieniem gracza albo z literówką, zmień jego nazwę na postać - głosy się połączą i podpowiedzi będą od razu właściwe. Niepotrzebny głos możesz przestać podpowiadać (da się go przywrócić), a „Rozdziel” cofa zmiany nazw. Nagrane sesje zostają bez zmian.
- Kroniki są pisane luźniej, bardziej jak opowieść niż raport: walki i wędrówki (lochy, labirynty, podróże) opisują ogólny przebieg i ważne momenty zamiast każdej rundy, ataku czy skrętu korytarza. Kluczowe wydarzenia, imiona, miejsca i łupy zostają. Zmiana dotyczy nowych kronik (i tych pisanych od nowa).
- Poprawione: „Popraw kronikę” i „Zapytaj kronikarza” w oknie kończyły się błędem (kod 2) zamiast wysłać polecenie do AI.

## 1.031 – 2026-12-12

- **Imiona na poczekaniu** (zakładka „Kampanie” → „Przed sesją”): AI przygotowuje imiona postaci, nazwy miejscowości i karczm w stylu Twojej kampanii, każde z krótką podpowiedzią (np. „praczka, plotkarka”). Nie potrzebuje kronik - wystarczy opis kampanii. Listę możesz przejrzeć i usunąć z niej nazwy, które nie pasują.
- W trybie sesji przycisk „🎲 Imię” nad notatkami: dotknij nazwy, a trafi do notatek z sesji (i zniknie z puli, żeby się nie powtórzyła). „📖” od razu dodaje ją do słownika kampanii z opisem, a „🎲 Losuj” wskazuje losową.
- Rozpoznawanie głosów silnikiem „onnx” (Ustawienia → Rozpoznawanie głosów) działa teraz w całości bez PyTorcha - także odczyt nagrania i odciski głosu do rozpoznawania graczy. Rozpoznawanie graczy po głosie daje takie same wyniki jak dotąd.

## 1.030 – 2026-12-12

- Pasek trybu sesji mieści się w jednym rzędzie także przy grającej muzyce i nagrywaniu: gdy brakuje miejsca, przyciski „Mapa”, „Walka” i „Notatki” pokazują same ikony, potem znika tytuł utworu, a długa nazwa sesji skraca się (pełna w dymku). Do drugiego rzędu pasek przechodzi dopiero w bardzo wąskim oknie.
- Porządki w kodzie okna programu (bez zmian w wyglądzie): skrypty okna mają jawne zależności, a każda zmiana jest sprawdzana automatycznie w przeglądarce - mniej ryzyka, że po aktualizacji przestanie działać jakiś przycisk.

## 1.029 – 2026-12-10

- Treść scen, planu, punktów mapy i notatki na kartach wyglądają w trybie sesji tak, jak je wpisano: każdy Enter to nowa linia, wcięcia (Tab, spacje) zostają, a lista („- punkt”, „1. punkt”) albo nagłówek („## Tytuł”) działa bez pustej linii przed nią. W polach tych notatek Tab wstawia wcięcie zamiast przeskakiwać do następnego pola.
- Dymek z opisem hasła w trybie sesji pojawia się obok hasła (pod nim, nad nim albo z boku - gdzie jest miejsce), a nie na nim, więc już nie miga.
- Odtwarzacz muzyki pokazuje nad przyciskami, ile utworu już minęło i jak jest długi (z paskiem postępu), i ma przycisk „🔁” - zapętla bieżący utwór, aż go wyłączysz albo zmienisz playlistę.

## 1.028 – 2026-12-04

- **Mapa kampanii** (zakładka „Kampanie” → „Mapa”, a w trybie sesji przycisk „🗺 Mapa”): wgraj obraz mapy, zaznacz, gdzie jest drużyna (znacznik ⚑ da się przeciągnąć, a przebyta droga zostaje jako trasa), i dodawaj punkty - miasta, lasy, lochy - z opisem. Do punktów przypinasz hasła ze słownika (BN-i, przedmioty, frakcje), a nowe nazwy od razu trafiają do słownika. Mapę przesuwasz i powiększasz myszą, kółkiem albo dwoma palcami; kampania może mieć kilka map. Obraz mapy: JPG, PNG, WebP albo PDF (z PDF-a z kilkoma stronami wybierasz stronę; potrzebny program pdftoppm z pakietu poppler-utils).
- Na stronie hasła ze słownika jest sekcja „Na mapie” z punktami, do których hasło przypięto - kliknięcie pokazuje punkt na mapie.

## 1.027 – 2026-12-04

- Automatyczne testy na Windowsie ponawiają instalację bibliotek, gdy serwer pakietów chwilowo nie odpowiada.

## 1.026 – 2026-12-04

- **Zakończenie kampanii** (zakładka „Kampanie” → „Ogólne” → „Zakończ kampanię…”): wszystkie pliki kampanii - sesje z nagraniami, transkrypcjami i kronikami, encyklopedia, dzienniki postaci, stan kampanii i materiały przed sesją - trafiają do archiwum na komputerze i na Google Drive (`<Kampania>/archiwum`), a sesje znikają z listy. Nic nie jest usuwane. Kampania przechodzi do grupy „Zakończone”, a jej opis, słownik, karty, plany i muzyka zostają. „Wznów kampanię” przywraca wszystko z archiwum. Drugi komputer po synchronizacji sam przenosi swoje kopie do archiwum.
- **Porządek na Google Drive:** nagrania, transkrypcje i kroniki leżą teraz w podfolderach kampanii (np. `Audio_sesje_rpg/Warhammer`, `Transkrypcje_rpg/Warhammer`), razem z encyklopedią, dziennikami i stanem kampanii. Zarchiwizowane sesje trafiają do `archiwum/` w folderze swojej kampanii. Na komputerze pliki zostają w tych samych folderach co dotąd.
- Pliki wysłane jeszcze po staremu (np. starszą wersją programu z innego komputera) program sam przenosi do folderów kampanii przy pobieraniu z Drive. Porządek można też zrobić od razu komendą `rpg-chronicler drive-folders` (`--dry-run` pokazuje, co zostanie przeniesione).

## 1.025 – 2026-12-04

- **„Nałóż filtr” dla nagrań zrobionych poza programem** (zakładka „Transkrypcja”, przed transkrypcją): ten sam filtr, który program nakłada po nagrywaniu z mikrofonu (ustawienia → Nagrywanie). Oryginał trafia do folderu `oryginaly/`, a nagranie dostaje znacznik, więc filtr nie nałoży się drugi raz - także na nagrania zrobione w programie.

## 1.024 – 2026-12-03

- **Wybór mikrofonu w ustawieniach** (☰ → Ustawienia → Nagrywanie sesji): lista mikrofonów dostępnych w systemie. Na początku „Domyślny mikrofon systemu” - nagrywa z tego, który jest ustawiony w systemie (tak jak Audacity), a mikrofon, który jest nim teraz, ma dopisek „domyślny w systemie”.
- **Próbka mikrofonu:** przycisk „Nagraj próbkę” nagrywa kilka sekund (z filtrem jak nagranie sesji) ze wskaźnikiem głośności i od razu ją odtwarza; ostrzega przy przesterowaniu i zbyt cichym sygnale. Próbka znika po zamknięciu ustawień.

## 1.023 – 2026-12-03

- **Poprawka:** zakładka „Transkrypcja” sesji z nagraniem, ale jeszcze bez transkrypcji, była pusta - wraca panel nagrania z wykrywaniem ciszy, przycinaniem i przyciskiem „Transkrybuj”.
- **„Wyślij na Google Drive” wysyła też nagrania sesji, które nie mają jeszcze transkrypcji** (np. nagranych w trybie sesji bez zaznaczonej wysyłki), jeśli nie ma ich na Drive - transkrypcję zrobisz potem na innym komputerze.
- **Poprawka:** transkrypcja kampanii z długim słownikiem nazw kończyła się błędem „The maximum decoding length must be > 0” - podpowiedź nazw dla Whispera jest teraz skracana (najpierw postacie graczy, potem słownik).

## 1.022 – 2026-12-02

- **Hasła sceny w trybie sesji jako same nazwy:** pod sceną widać tylko kafelki z nazwami (przeciwnicy na czerwono, nazwy spoza słownika z przerywaną ramką). Opis, zdjęcie i cała karta pokazują się w dymku po najechaniu myszą albo po dotknięciu (zamyka go dotknięcie obok); dotknięcie zdjęcia w dymku pokazuje je na cały ekran.

## 1.021 – 2026-12-01

- **Karty BN-ów i przeciwników jak bloki statystyk z podręcznika:** osobny szablon karty dla BN-ów i przeciwników (Kampanie → Ogólne → „Szablon karty BN-ów i przeciwników”) - własne pola (np. ruch, pancerz, wytrzymałość), a postacie graczy zostają przy szablonie głównym.
- Szablon włącza sekcje karty: **umiejętności** (nazwa i wartość, „+” dodaje kolejną), **zdolności** (nazwy), **broń** (nazwa, umiejętność, obrażenia), **wyposażenie** i **inne**. Opis jest na górze karty.
- **Modyfikator obrażeń:** pole wskazane w szablonie dolicza się do obrażeń każdej broni - karta, tryb sesji i okno walki pokazują np. „2k8+k4”.
- **„Kopiuj z karty…”** na karcie: przenosi statystyki i sekcje z innej karty (np. druga osoba z tej samej grupy przeciwników), potem poprawiasz różnice.
- **Okno walki:** przy uczestniku widać jego broń z obrażeniami i pola wybrane w szablonie (np. ruch, pancerz). Ikonka obok imienia pokazuje całą kartę - po najechaniu myszą albo po dotknięciu (zamyka ją dotknięcie obok).
- W trybie sesji karta hasła pokazuje broń od razu, a resztę („Cała karta”) po dotknięciu.
- **Potwory:** trzeci szablon karty („Szablon karty potworów” w Kampanie → Ogólne) i przełącznik „Rodzaj karty: BN / przeciwnik ↔ Potwór” na karcie. Potwór ma **tabelę ataków** (numer, nazwa, opis), pole **rozmiaru** zamieniane na wielkość znacznika na mapce (np. 2×2) i pole **liczby tur w rundzie** (liczba albo „PG-1 (min. 1)” - liczona z postaci graczy w walce).
- **W oknie walki potwór** ma kropki tur do odhaczania (odnawiają się co rundę) i przycisk „🎲 Atak”: losuje atak z tabeli (ten sam nie wypadnie dwa razy z rzędu) albo pozwala wybrać, pokazuje jego opis i zapisuje go w logu walki.
- Nowy opis programu w README - to już narzędzie do całej sesji: przygotowania, prowadzenia gry i kroniki.
- Program nie podpowiada już pól kart dla konkretnych systemów (Warhammer, Fallout, Dragonbane) - bez własnego szablonu kampania dostaje ogólne pola, a pola swojego systemu wpisujesz raz w Kampanie → Ogólne → „Szablon karty”. Kampanie, które korzystały z podpowiedzi, warto od razu zapisać jako własny szablon.

## 1.020 – 2026-11-30

- **Gumka na mapce bitewnej:** przycisk „🧽 Gumka” w oknie walki - przeciągnij palcem, piórem albo myszą po rysunku, a wymaże się tylko to, czego dotknie gumka (tło mapki i znaczniki zostają). Kółko pokazuje zasięg gumki.
- „↶ Cofnij” cofa teraz także wymazanie i „Wyczyść”, nie tylko ostatnią kreskę. Biały kolor jest zwykłym pisakiem (np. na ciemnych mapach).
- **Większe znaczniki na mapce:** przycisk „1×1” przy uczestniku walki zmienia wielkość jego krążka na 2×2 albo 3×3 - np. dla trolla czy smoka. „Inne…” pozwala wpisać szerokość i wysokość osobno (do 10 kratek): takie same liczby dają koło, różne - prostokąt (np. 1×4 na węża albo wóz).
- **Wybór utworu sceny w trakcie gry:** gdy scena ma kilka utworów, „♪ Muzyka sceny” pokazuje listę - wszystkie od początku albo wybrany utwór. Przycisk „🔍” obok (i „Szukaj nowego…” na liście) pozwala w trakcie sesji znaleźć nowy utwór (plik albo link); trafia do sceny i od razu gra.
- Utwory sceny mają opcjonalny tytuł (jak w playlistach) - na liście widać „Bitwa w lesie” zamiast samego linku.
- **Tagi przy szukaniu muzyki:** słowa dopisywane do wyszukiwania linków są teraz tagami - pojedynczymi słowami (np. „rpg” i „music”). W Ustawieniach → Muzyka spacja, przecinek albo Enter zamienia wpisane słowo w tag, a „×” usuwa cały tag. W okienku „Szukaj muzyki” pole szukania działa tak samo: spacja robi z wpisanego słowa kafelek, a w zakładce „Link” tagi domyślne (z przerywaną ramką) są już w środku - „×” usuwa je na to jedno szukanie, a przycisk „⚙ Tagi domyślne…” otwiera ustawienia.
- „Otwórz wyszukiwanie w przeglądarce” otwiera teraz stronę z okna programu, a nie z działającego w tle serwera - na Fedorze/KDE przeglądarka powinna dostać fokus także wtedy, gdy była już otwarta.
- W trybie sesji szerokość listy scen po lewej zmienisz, przeciągając uchwyt między listą a sceną (jak granicę notatek) - program ją pamięta.

## 1.019 – 2026-11-29

- **Szukanie muzyki:** przycisk „🔍 Szukaj” przy playliście i przy muzyce sceny. „Plik z folderu muzyki” pokazuje pasujące pliki z Twojego folderu muzyki - „Dodaj” przy każdym. „Link (przeglądarka)” otwiera wyszukiwanie w przeglądarce, a skopiowany adres utworu wklejasz i dodajesz. Okienko zostaje otwarte, więc można dodać kilka utworów po kolei.
- Adres wyszukiwarki ustawisz w Ustawieniach → Muzyka (`{}` = szukana fraza), np. wyszukiwanie w serwisie, z którego bierzesz muzykę. Tam też słowa dopisywane do każdego wyszukiwania linków, np. „rpg music”.

## 1.018 – 2026-11-29

- **Okno walki** w trybie sesji (przycisk „⚔ Walka”): uczestnicy z drużyny, ze sceny albo wpisani ręcznie (np. „Goblin × 3”) - punkty życia i inicjatywa przychodzą z kart haseł. Kolejność wg inicjatywy, „Następny ▶” prowadzi tury i liczy rundy.
- Punkty życia przyciskami −5 / −1 / +1 / +5 (dotknięcie liczby pozwala wpisać dokładną), stany (powalony, ogłuszony, krwawi…) jako znaczniki, kolor strony (drużyna, sojusznik, wróg) zmienia się dotknięciem kropki.
- **Mapka bitewna:** tło z obrazka sceny albo kratka, rysowanie palcem lub piórem w kilku kolorach (biały = gumka, „Cofnij”), okrągłe znaczniki uczestników do przesuwania; znacznik tego, kto ma turę, świeci.
- „Zakończ walkę” dopisuje log walki (obrażenia, stany, kto padł, PŻ po walce) do notatek sesji - trafi z nimi do AI przy kronice. Stan walki zapisuje się sam i przetrwa ponowne uruchomienie programu.
- **Scena w locie:** gdy gracze pójdą gdzie indziej niż w planie, „+ Scena w locie” pod listą scen w trybie sesji dodaje nową scenę zaraz za bieżącą i od razu ją otwiera; „✎” przy scenie poprawia jej tytuł i opis bez wychodzenia z sesji.
- Granicę między sceną (albo walką) a notatkami w trybie sesji można przeciągnąć - program pamięta wysokość notatek osobno dla sceny i dla walki.

## 1.017 – 2026-11-29

- **Notatki w trakcie sesji:** w trybie sesji pod sceną, na środku ekranu, jest pole na notatki robocze (przycisk „📝 Notatki” je chowa). Zapisują się same, synchronizują między komputerami, a po sesji są w planie pod scenami. Przycisk „⏱ Czas nagrania” wstawia czas z trwającego nagrania, żeby łatwo znaleźć ten moment później.
- **Notatki pomagają AI przy kronice:** imiona wymyślone na poczekaniu, obietnice czy łupy zapisane w trakcie gry AI uwzględni w kronice. Linię zaczętą od „!” (np. sekret MG) AI nie dostanie.
- Wyjście z trybu sesji zatrzymuje muzykę.

## 1.016 – 2026-11-29

- **Muzyka wpisana w scenę:** w planie sesji każda scena ma pole na link albo plik muzyki, a „+” dodaje kolejne utwory - bez zakładania playlisty. W trybie sesji wejście do sceny włącza jej muzykę w pętli, a przycisk „♪ Muzyka sceny” puszcza ją od początku. Playlistę kampanii nadal można wybrać zamiast tego.
- **Obrazki scen:** „Dodaj obrazek…” w scenie (mapy, listy, ilustracje). W trybie sesji są pod opisem sceny - dotknięcie pokazuje obrazek na cały ekran.
- **Nowe hasło przy przypinaniu:** gdy przypinasz do sceny nazwę, której nie ma w słowniku kampanii, otwiera się okienko: kategoria (BN, przeciwnik, miejsce…), opis i zdjęcie - hasło od razu trafia do słownika. Można też przypiąć samą nazwę, a później kliknąć ją, żeby dodać.

## 1.015 – 2026-11-29

- **Muzyka na sesji:** zakładka Kampanie → „Muzyka” z playlistami kampanii (tagi, zapętlenie, losowa kolejność). Utwór to plik z folderu muzyki albo link obsługiwany przez odtwarzacz mpv. Muzyka gra w tle bez obrazu, więc zajmuje mało pamięci.
- **Muzyka sceny:** w planie sesji przypnij playlistę do sceny - w trybie sesji wejście do sceny sama ją włączy, z płynnym wyciszeniem poprzedniej. Na górze ekranu sesji jest odtwarzacz: wybór playlisty, pauza, następny utwór, głośność.
- Wymaga programu mpv (Fedora: `sudo dnf install mpv yt-dlp`); `./sprawdz-srodowisko` sprawdza, czy jest.

## 1.014 – 2026-11-29

- **Przeciwnicy w słowniku kampanii:** nowa kategoria obok BN-ów, miejsc i przedmiotów - na potwory i wrogów, których przygotowujesz na sesję.
- **Karty ze statystykami** dla postaci graczy, BN-ów i przeciwników: na stronie hasła sekcja „Karta” z polami statystyk i notatkami (umiejętności, ataki, zachowanie). Zapisuje się sama i synchronizuje między komputerami.
- **Szablon karty kampanii** (Kampanie → Ogólne): program podpowiada pola dla Warhammera, Fallouta i Dragonbane - popraw je pod swoje wydanie podręcznika i wskaż pole punktów życia.
- **W trybie sesji** karty przypiętych BN-ów i przeciwników pokazują statystyki, a po dotknięciu „Notatki karty” - notatki.

## 1.013 – 2026-11-29

- **Plany sesji:** „+” nad listą sesji → „Zaplanuj sesję…”. Plan ma tytuł, cel i notatki oraz sceny - każda z opisem i przypiętymi hasłami kampanii (BN-i, miejsca, przedmioty). Sceny można przestawiać, a zmiany zapisują się same. Zaplanowane sesje są na górze listy sesji, a plan synchronizuje się między komputerami.
- **Tryb sesji** („Rozpocznij sesję” na planie): ekran do prowadzenia gry, wygodny na dotykowym ekranie - sceny po lewej, opis sceny i karty przypiętych BN-ów ze zdjęciami (dotknij, żeby powiększyć), oznaczanie rozegranych scen, nagrywanie jednym przyciskiem i „Zakończ sesję”, które zatrzymuje i przetwarza nagranie. W trakcie sesji program pyta, zanim uruchomi zadania AI czy transkrypcję, żeby nie spowolnić komputera.
- **Plan pomaga kronice:** AI piszące kronikę dostaje plan jako zamierzenia Mistrza Gry - lepiej rozumie sceny i poprawnie zapisuje imiona, ale opisuje tylko to, co naprawdę wydarzyło się na nagraniu.

## 1.012 – 2026-11-28

- **Dane kampanii synchronizują się między komputerami bez gubienia zmian:** kampanie (słownik, opisy, postacie), zdjęcia haseł i przygotowania. Zmiana z jednego komputera trafia na drugi, usunięcie też (do kosza). Gdy ten sam plik zmienisz na dwóch komputerach, program niczego nie nadpisze - pokaże obie wersje obok siebie i zapyta, którą zostawić.
- Synchronizacja rusza sama przy starcie programu (wyłączysz ją w ustawieniach, grupa „Google Drive”), jest też w menu: „Synchronizuj kampanie z Drive”. W konsoli: `rpg-chronicler sync-campaigns`.

## 1.011 – 2026-11-27

- **Nagrywanie sesji w programie:** „+” nad listą sesji → „Nagraj sesję…” (albo Ctrl+R). Wybierasz kampanię, datę i mikrofon, a wskaźnik głośności od razu pokazuje, czy mikrofon słyszy. W czasie nagrywania na górze okna widać czas, głośność i wolne miejsce na dysku, a komputer nie zaśnie (także po zamknięciu klapy laptopa).
- **Po zatrzymaniu nagranie samo przechodzi przez filtr** (wycięcie basów poniżej 80 Hz i kompresor - do zmiany w ustawieniach) i trafia jako FLAC do folderu nagrań, gotowe do przycięcia ciszy i transkrypcji. Surowe nagranie zostaje w podfolderze `oryginaly`. Opcjonalnie nagranie od razu jedzie na Google Drive.
- **Nagranie przetrwa awarię:** po zaniku prądu, odłączeniu mikrofonu czy zamknięciu programu to, co się nagrało, zostaje, a okno proponuje „Dokończ”.
- W konsoli: `rpg-chronicler record Kampania_RRMMDD` (`--mikrofony` pokazuje listę mikrofonów).

## 1.010 – 2026-11-27

- **Prompty AI do podglądu i edycji** (menu ☰ → „Prompty AI”): wszystkie prompty programu pogrupowane według zastosowania, z opisem, kiedy są używane, i z polami do wstawienia jednym kliknięciem. Zmienione zapisują się na tym komputerze, „Przywróć domyślny” cofa zmianę, a program ostrzega, gdy usuniesz potrzebne pole albo gdy nowa wersja programu zmieni domyślny prompt.
- **Zostało jedno okno programu:** stare okno (GTK) usunięte. Wpis w menu i skrót na pulpicie tworzy teraz `./rpg-chronicler-okno --instaluj` (`--pulpit` dodaje skrót).
- **Ostrzeżenie, gdy środowisko transkrypcji nie działa** (np. po aktualizacji systemu) - pasek na górze okna z instrukcją naprawy, a gdy nie da się uruchomić nawet okna, komunikat na ekranie.

## 1.009 – 2026-11-27

- **Nowe okno wykorzystuje całą szerokość:** transkrypcja, kronika i pozostałe widoki zaczynają się od lewej i rozciągają na całe okno, jak w poprzedniej wersji, zamiast wąskiej kolumny na środku.

## 1.008 – 2026-11-27

- **Drugi sposób rozpoznawania głosów do wyboru: ONNX.** Ok. 6 razy szybszy od dotychczasowego (w próbach 7–19 minut na sesję). Wybór jest w ustawieniach, w grupie „Transkrypcja”, albo przez `transcribe --glosy onnx`. Domyślnie zostaje pyannote - porównaj podział na mówców na swoich nagraniach, zanim zmienisz.
- **Mniej pobierania przy ONNX:** jego modele zajmują ok. 33 MB i nie wymagają tokenu Hugging Face (token jest na razie nadal potrzebny do odcisków głosu).
- **Próg rozdzielania głosów dla kampanii** (Kampanie → Ogólne): gdy dwóch graczy ma podobne głosy i program łączy ich w jeden, niższy próg (np. 0,65) rozdzieli ich, kosztem kilku dodatkowych krótkich głosów do nazwania. Jednorazowo: `transcribe --prog-glosow 0.65`.

## 1.007 – 2026-11-27

- **Naprawiono transkrypcję nagrań dłuższych niż ok. 3 godziny:** rozpoznawanie głosów kończyło się na nich błędem „could not create a primitive”.

## 1.006 – 2026-11-23

- **Nowe okno: panel nagrania przed transkrypcją.** Wykrywanie ciszy z osią czasu, odsłuch granic i fragmentów ciszy, przycinanie nagrania.
- **Nowe okno: uwagi do transkrypcji** z odsłuchem podejrzanych miejsc, usuwaniem powtórzeń i cofaniem.
- **Nowe okno: statystyki** sesji i całej kampanii (kto ile mówił, MG a gracze) oraz „Uzupełnij brakujące…” w menu.
- **Poprawiony czas transkrypcji w opisie programu:** README podawał zbyt krótki, bo nie liczył rozpoznawania mówców.

## 1.005 – 2026-11-23

- **Nowe okno: zakładka „Kampanie”.** Opis świata i styl obrazków, pamięć kampanii, kanał Discord, słownik z propozycjami AI, opisy i zdjęcia haseł (także obrazki od AI), „Poprzednio w kampanii…”, pomysły na sesję, notatki MG, „Zapytaj kronikarza”, encyklopedia i dzienniki postaci.
- **Naprawiono odsłuch w nowym oknie:** w wersji 1.004 przycisk ▶ nie odtwarzał nagrania.
- **Niezapisane teksty w nowym oknie nie przepadają:** imiona mówców zostają w polach, gdy w tle skończy się zadanie, a przed zamknięciem okna program zapisuje zmiany i pyta, gdy trwa zadanie (wcześniej po cichu je przerywał).
- **Bezpieczniejszy zapis kampanii w nowym oknie:** jeśli plik kampanii ma błąd po ręcznej edycji, program nie nadpisuje go, tylko pokazuje komunikat.

## 1.004 – 2026-11-23

- **Nowe okno: praca z sesją.** Doszły:
  - zakładka „Mówcy” z rozpoznawaniem graczy po głosie, sugestią AI i odsłuchem próbek głosu;
  - odsłuch cytatów;
  - „Popraw…” i cofanie poprawki kroniki;
  - wysyłka na Discord z zapowiedzią i cytatami, oznaczanie kroniki jako wysłanej;
  - sesje z notatek MG: dodawanie (Ctrl+N, przycisk „+”) i edycja notatek;
  - usuwanie kroniki albo sesji (menu „⋯” przy nazwie sesji);
  - wyszukiwarka w kronikach i transkrypcjach z odsłuchem fragmentu (Ctrl+F).

## 1.003 – 2026-11-23

- **Instalator na Windowsa (wersja testowa):** po pobraniu programu wystarczy kliknąć instaluj-windows.bat. Instalator sam pobiera Pythona, ffmpeg i biblioteki, pyta o klucze i tworzy skróty do okna programu i do konsoli z komendami. 
- **Nowe okno programu (wersja wstępna):** lekkie okno na Windowsa i Linuksa, które zastąpi dotychczasowe. Na razie ma listę sesji, transkrypcję, kronikę ze skrótem i cytatami, uruchamianie zadań z postępem, ustawienia z kluczami API i nowości. Mówcy, Discord, poprawki kroniki i zakładka Kampanie dojdą w kolejnych wersjach. Na Linuksie: ./rpg-chronicler-okno, na Windowsie: skrót „RPG Chronicles”.

## 1.002 – 2026-11-22

- **Przycinanie nagrań FLAC i WAV działa z każdą wersją ffmpeg:** w ffmpeg 8.0 (np. Ubuntu 26.04) przycinanie tych plików kończyło się błędem „Przycięte nagranie ma … zamiast …” i nagranie zostawało bez zmian. Teraz wszystkie formaty są cięte tym samym sposobem.
- **Pierwsze kroki w stronę Windowsa:** automatyczne testy sprawdzają program także na Windowsie. Polskie znaki, cudzysłowy i emoji nie psują już komunikacji z Claude Code, ffmpeg i rclone ani komunikatów programu na Windowsie. Samo okno programu (GUI) działa na razie tylko na Linuksie.

## 1.001 – 2026-11-22

- **Klucze API w ustawieniach:** nowa strona „Klucze API” w oknie ustawień. Przy każdej usłudze (Hugging Face, Claude API, Gemini, Cloudflare) są linki do stron, na których zakłada się klucz, i krótka instrukcja. Klucz zapisuje się w pliku .env i działa od razu, bez ponownego uruchamiania programu.
- **Lista nowości:** w menu jest pozycja „Nowości” z listą zmian w kolejnych wersjach.

## 1.000 – 2026-11-22

Pierwsza wersja publiczna.

- **Transkrypcja po polsku** na procesorze (faster-whisper) z rozpoznawaniem mówców (pyannote), przycinaniem ciszy i kontrolą jakości.
- **Rozpoznawanie graczy po głosie** na podstawie wcześniejszych sesji kampanii.
- **Kronika sesji od AI** (Claude Code, Claude API albo Gemini), a do tego skrót, cytaty z odsłuchem fragmentu nagrania, PDF i wysyłka na Discord ze znacznikiem, co już wysłano.
- **Kampanie:** słownik nazw z opisami i obrazkami od AI, pamięć kampanii, encyklopedia, dzienniki postaci.
- **Przed sesją:** „Poprzednio w kampanii…”, pomysły na następną sesję, notatki MG i „Zapytaj kronikarza”.
- **Sesje bez nagrania:** kronika z notatek MG.
- **Wyszukiwarka** po kronikach i transkrypcjach, statystyki sesji, poprawki kroniki poleceniem.
- **Google Drive** przez rclone: pobieranie nagrań i wysyłka gotowych plików, archiwizacja i usuwanie sesji z koszem.
