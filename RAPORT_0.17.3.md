# Vidsumly 0.17.3: kadry z rolek, powiadomienia na telefon, komputer nie zasypia, porządek w kolejce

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
