# Vidsumly 0.16.1: aktualizacje bez ponownego uruchamiania, zakładka „Powiadomienia”

## Sprawdzanie aktualizacji w trakcie pracy
- Program sam sprawdza nowe wersje także wtedy, gdy jest długo otwarty. Strona pyta co 10 minut, a GitHub jest odpytywany najwyżej raz na godzinę.
- Gdy wyjdzie nowa wersja, pasek „Dostępna nowa wersja” pojawia się na stronie głównej bez ponownego uruchamiania. Na dole ekranu pokazuje się też jednorazowa informacja, na każdej stronie.
- Przy starcie działa jak dotąd: jedno sprawdzenie, wynik pamiętany 6 godzin.
- Ustawienia → Aktualizacje → **„Sprawdzaj też w trakcie pracy”** (domyślnie włączone).

## Powiadomienie Windows o nowej wersji
- „Nowa wersja Vidsumly: X” pojawia się raz na wersję.
- Wyłączysz je w Ustawienia → Powiadomienia → **„Powiadom o nowej wersji”**. Wyłącza je też ustawienie powiadomień „Wyłączone”.

## Ustawienia → nowa zakładka „Powiadomienia”
- W jednym miejscu: powiadomienia Windows po filmie (po każdym / po ostatnim z kolejki / wyłączone), powiadomienie o nowej wersji i dźwięki.
- Jest tam też podpowiedź, gdzie w Windows włączyć powiadomienia, jeśli się nie pokazują.
- Zakładka „Interfejs” ma teraz tylko język i motyw.

## Testy
- `tests/test_0161.py`:
  - pamięć wyniku przy starcie (6 h) i w trakcie pracy (1 h),
  - powiadomienie o wersji raz na wersję,
  - wyłączniki,
  - pasek pojawiający się bez przeładowania strony,
  - zakładka „Powiadomienia”.

## Czego nie przetestowałem
- Prawdziwego wydania wykrytego w trakcie pracy. Testy podmieniają odpowiedź GitHuba. Pierwszy prawdziwy przypadek będzie przy kolejnym wydaniu.
