# Vidsumly 0.17.8: wklejanie ze schowka i samodzielna aktualizacja yt-dlp

## Wklejanie
- **Przycisk „Wklej”** (ikona schowka) obok pola na linki. Drugi wklejony link trafia do nowej linii.
- **Prawy przycisk** w każdym polu tekstowym otwiera menu: Wklej, Wytnij, Kopiuj, Zaznacz wszystko. Okno programu (WebView2 w pywebview) nie ma domyślnego menu kontekstowego.
- **Schowek** czytany jest najpierw przez stronę, a gdy okno na to nie pozwoli, przez sam program (`/api/schowek`, Windows API). Tylko po Twoim kliknięciu.

## yt-dlp aktualizuje się sam
- **Problem:** aktualizacje „tylko kod” nie zmieniały bibliotek, więc yt-dlp był w wersji z dnia instalacji pełnego instalatora. Instagram, TikTok i YouTube często się zmieniają, a poprawki w yt-dlp wychodzą co kilka tygodni.
- **Co robi teraz:** raz na dobę program sprawdza wersję na PyPI, pobiera paczkę .whl, sprawdza sumę sha256 z PyPI i rozpakowuje sam `yt_dlp` do folderu danych programu (`yt-dlp\<wersja>`). Ta wersja ma pierwszeństwo przed wbudowaną.
- **Bezpieczeństwo:** wbudowana wersja zostaje nietknięta. Zła suma kontrolna oznacza brak instalacji, a ścieżki z „..” w paczce są pomijane.
- **Ustawienia → Aktualizacje:** „Aktualizuj yt-dlp samodzielnie” (domyślnie włączone), obecna wersja i przycisk „Sprawdź teraz”.
- **Działa tylko w programie z instalatora** (testy i tryb deweloperski nie łączą się z PyPI).

## smdownloader.com
- Według samej strony obsługuje wyłącznie posty publiczne, dostępne bez logowania, i pobiera je na swoich serwerach.
- Nie podpinam Vidsumly pod jej nieudokumentowane API: Twoje linki szłyby na cudzy serwer, wbrew zasadzie „wszystko lokalnie”.
- Dla postów publicznych pomaga świeży yt-dlp. Dla postów z ograniczeniem pomaga logowanie przez Firefoksa (0.17.7).

## Testy
- `tests/test_0178.py` (6):
  - instalacja z udawanego PyPI, limit raz na dobę, odrzucona zła suma, odrzucone ścieżki „..”;
  - użycie nowej wersji przy starcie;
  - pominięcie starszej niż wbudowana;
  - schowek przez program;
  - przycisk „Wklej”, drugi link w nowej linii, menu pod prawym przyciskiem, zapas przez program.
- Całość: 373 testy przechodzą, 3 pominięte.
