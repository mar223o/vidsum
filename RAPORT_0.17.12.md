# Vidsumly 0.17.12: układ wyniku „Raport” i poprawiony „Zbalansowany”

## Nowy układ „Raport”
- Czwarty przycisk obok „Wideo”, „Zbalansowany” i „Czytaj”. Pokazuje wynik jak dokument, w jednej kolumnie: ten sam raport co `raport.html`, z kadrami, streszczeniem, transkrypcją i sekcją „Co trzeba zrobić” na końcu.
- Linki w raporcie otwierają się w przeglądarce.
- Wybór układu jest zapamiętywany jak dotąd.

## „Zbalansowany”: poprawki
- Streszczenie mniejszą czcionką (15 px), więc nie robi się z niego ściana tekstu.
- Zakładki w jednym przewijanym rzędzie zamiast trzech.
- Odtwarzacz ma najwyżej ~42–46% wysokości okna. Pionowe rolki nie zjadają już całej środkowej kolumny i widać czat pod spodem.
- Proporcje kolumn: streszczenie, film z czatem, rozbiór (najszerszy).

## Raport HTML
- Bez miniatury nagłówek nie jest już ściśnięty w wąskiej kolumnie.

## Testy
- `tests/test_01712.py`: endpoint raportu (kadry z tokenem) oraz w przeglądarce: przycisk „Raport”, raport w ramce, zakładki w jednym rzędzie, wysokość odtwarzacza i rozmiar czcionki.
- Całość: 389 testów przechodzi, 3 pominięte.
