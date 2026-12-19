# Vidsumly 0.16.0: trzy tryby, pliki czekają na kliknięcie, powiadomienia Windows

## Strona główna (połączone warianty 2 i 8)
- Po lewej jest pole „upuść tutaj” z trzema kartami trybów. Opcje są w środku każdej karty:
  - **Analiza** → Szybka / Pełna
  - **Transkrypcja** → Sama transkrypcja / Z omówieniem
  - **Pobierz** → MP3 / MP4
- Pod kartami jest pole linku, a niżej żywe logo. Po prawej są kolejka i „Ostatnie”, które są teraz domyślnie rozwinięte.
- Każdy tryb pamięta swoją opcję. Przejście z Transkrypcji z powrotem do Analizy przywraca np. „Szybka”.
- Przycisk mówi, co zrobi: „Analizuj”, „Transkrybuj”, „Transkrybuj i omów”, „Pobierz MP3”.
- „Wstępne streszczenie” widać tylko przy Analizie pełnej.
- Silnik analizy się nie zmienił. Szybka to dawny tryb „Mowa + szybki obraz”, Z omówieniem to „Tylko mowa”, a Sama transkrypcja to „Sama transkrypcja”.

## Pliki czekają do kliknięcia
- Przeciągnięty albo wybrany plik trafia na listę w polu (nazwa, rozmiar, przycisk ×) i nic się nie dzieje.
- Wysyłka i analiza startują dopiero po kliknięciu przycisku, w trybie wybranym w tym momencie.
- Ten sam plik dodany drugi raz nie dubluje się na liście.

## Powiadomienia Windows (Ustawienia → Interfejs → Powiadomienia Windows)
- **Po każdym filmie** (domyślnie): „Gotowe: <tytuł>” i tryb, np. „Analiza pełna” albo „Pobrano MP3”.
- **Po ostatnim filmie z kolejki**: jedno powiadomienie, gdy kolejka się opróżni, np. „Gotowe: 3 filmy” albo „Gotowe: 2 z 3 · nie udało się: 1”.
- **Wyłączone**.
- Błąd też daje powiadomienie: „Nie udało się: <tytuł>”.
- Powiadomienie wysyła PowerShell, który jest w każdym Windows 10/11, przez systemowe Windows.UI.Notifications, pod identyfikatorem aplikacji Vidsumly ze skrótu instalatora. Nie trzeba żadnej dodatkowej biblioteki.

## Testy
- `tests/test_0160.py`:
  - treść powiadomień,
  - „po każdym” / „po ostatnim” / „wyłączone”,
  - zdarzenie końca w kolejce,
  - karty trybów i zapisywanie ustawień,
  - pliki czekające do kliknięcia,
  - ustawienie powiadomień.
- `tests/win_notify_check.py`: prawdziwe powiadomienie na Windowsie w CI z zainstalowanego programu.
- Zaktualizowane: `test_0120`, `test_0130`, `test_0140`, `test_0150`, `test_0151`, `test_ui_app`.

## Czego nie przetestowałem
- Czy powiadomienie wygląda dobrze i ma ikonę Vidsumly na Twoim Windowsie. CI sprawdza tylko, że Windows przyjął je bez błędu.
- Kliknięcie w powiadomienie nie otwiera wyniku. Tego jeszcze nie ma.
- W trybie „Nie przeszkadzać” albo przy wyłączonych powiadomieniach dla Vidsumly Windows je ukryje. To normalne.
