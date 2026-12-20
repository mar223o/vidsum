# Vidsumly 0.17.5: streszczanie stron, które mają tekst, a program go nie widział

Zgłoszenie: dietetycy.org.pl/platki-owsiane-na-super-sniadanie/ dawało błąd „Na stronie prawie nie ma tekstu”, choć artykuł ma pełną treść.

## Poprawki w wyciąganiu treści (`vidsum/webpage.py`)
- **Klasy na `<body>`, `<main>` i `<article>`** (WordPress daje np. `has-sidebar header-sticky`) nie są już traktowane jak menu albo sidebar. Wcześniej filtr wycinał przez nie całą stronę.
- **Druga, łagodniejsza próba**, gdy pierwsza znajdzie prawie nic (poniżej 200 znaków):
  1. tekst wpisany prosto w `<div>`, bez `<p>` (np. Elementor);
  2. jeśli dalej za mało, bez filtrowania po klasach.
- **Trzecie źródło:** treść artykułu z danych strukturalnych (`articleBody`), gdy strona wczytuje tekst skryptem.
- **Odpowiedź skompresowana** (gzip, deflate) jest teraz rozpakowywana.
- **Diagnostyka:** gdy mimo to tekstu nie ma, program zapisuje pobraną stronę do `wyniki/_diagnostyka/` i podaje ścieżkę w komunikacie błędu.

## Testy
- `tests/test_0175.py`: 5 przypadków. Wszystkie padały na 0.17.4, a na 0.17.5 przechodzą.
- Całość: 358 testów przechodzi, 3 pominięte.

## Czego nie przetestowałem
- Prawdziwej strony dietetycy.org.pl, bo sandbox nie ma do niej dostępu. Testy odtwarzają najbardziej prawdopodobne przyczyny, ale nie mam pewności, która z nich była u Ciebie.
