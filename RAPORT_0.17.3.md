# Vidsumly 0.17.3: streszczanie stron, kadry z rolek, powiadomienia na telefon, komputer nie zasypia, porządek w kolejce

## Nowy, czwarty kafelek: „Strona”
- Wklejasz link do artykułu, przepisu albo poradnika i dostajesz streszczenie. Folder wyniku jak przy filmach:
  - na wierzchu `raport.md`, `raport.html` i `miniatura.jpg` (obrazek strony);
  - w `techniczne/`: zapisana strona, tekst, `analiza.json`.
- **Treść:** program bierze tekst strony bez menu, stopki, komentarzy, banerów cookies i bloków reklamowych. Bloki ma ponumerowane [A1], [A2]…, a streszczenie się do nich odwołuje.
- **Przepis:** jeśli strona ma w kodzie dane przepisu (schema.org/Recipe), składniki, kroki, czas, porcje i kalorie trafiają do raportu **dokładnie**, bez zgadywania przez model. Kroki z modelu są wtedy zastępowane krokami ze strony.
- **Kolejność w raporcie:** W skrócie → Najważniejsze → Szczera ocena → Treść strony → na samym dole „Co trzeba zrobić (według strony)”, tylko gdy strona to podaje.
- **Streszczenie** robi ten sam model co przy filmach (gemma3:4b w Ollamie) albo Claude, gdy wybrany jest silnik Claude. Gdy model nie działa, raport i tak powstaje, z pełną treścią strony.
- **Link w kafelku Analiza:** jeśli wkleisz tam link do zwykłej strony (yt-dlp: „Unsupported URL”), program sam przełącza się na streszczenie strony.
- **W programie:** osobny widok wyniku (tytuł, klikalny link, kopiuj raport, pobierz `raport.md`, kopiuj prompt dla Claude, otwórz folder) i raport pod spodem. Wynik jest też w Bibliotece, z miniaturą.
- **Bez nowych bibliotek:** aktualizacja zostaje „tylko kod” (ok. 0,7 MB), a nie pełny instalator.
- **Testy:** `tests/test_0173_strona.py`, 13 testów:
  - parser (menu, reklamy, komentarze),
  - przepis z JSON-LD,
  - pełny przebieg, brak modelu, błędy 403 i pusta strona,
  - API, przejście z analizy, raport w programie,
  - kafelek w przeglądarce.


## Błąd ffmpeg -22 („Could not open encoder before EOF”)
- **Przyczyna:** w części rolek dźwięk trwa dłużej niż obraz. Program prosił o kadr z chwili, w której obrazu już nie było. Na Windowsie ffmpeg kończył się błędem -22, a na Linuksie po cichu nie zapisywał pliku. W obu przypadkach cała analiza padała.
- **Zmiana:** gdy kadru nie ma, program bierze ostatnią klatkę obrazu.
- **Test:** odtworzone na pliku z 2 s obrazu i 6 s dźwięku. Przed poprawką analiza padała, po poprawce przechodzi (`tests/test_0173.py`).

## Powiadomienia na telefon (ntfy)
- Ustawienia → Powiadomienia → „Na telefon”:
  - kiedy: po każdym filmie, po ostatnim filmie z kolejki albo wyłączone, niezależnie od powiadomień Windows;
  - czy pokazywać tytuł filmu;
  - nazwa kanału (przycisk „Wylosuj”) i przycisk „Wyślij testowe”.
- Na telefon trafia tylko tytuł i stan (gotowe albo błąd), przez serwer ntfy.sh. Filmy i raporty zostają na komputerze.

## Komputer nie zasypia, gdy program pracuje
- Dotyczy analizy, pobierania i konwersji. Ustawienie: Analiza → „Nie usypiaj komputera podczas pracy” (domyślnie włączone).
- Używa `SetThreadExecutionState(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)`, a blokadę zdejmuje, gdy kolejka się opróżni albo zostanie wstrzymana.
- Ekran może się wyłączać.
- Ręczne uśpienie (przycisk, klapa, menu Start) i wyłączenie działają jak zwykle, bo Windows nie pozwala programom ich blokować.

## Kolejka
- Długie linki i błędy nie wychodzą poza kartę i nie najeżdżają na przyciski.
- Gdy tytuł jest znany:
  - po lewej pojawia się okładka z serwisu (już w trakcie analizy), a po analizie `miniatura.jpg`;
  - pod tytułem jest klikalny link.

## Drobne
- Opis „Sprawdzaj też w trakcie pracy” mówi teraz „co 5 minut” (od 0.17.1), a nie „co godzinę”.
