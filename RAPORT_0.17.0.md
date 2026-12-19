# Vidsumly 0.17.0: porządek w folderze wyniku, pełny raport, miniatura, analiza po pobraniu

## Folder wyniku (analiza i transkrypcja)
Na wierzchu jest tylko to, co potrzebne człowiekowi:
- **film** (pobrany z linku albo przeciągnięty plik),
- **raport.html** do czytania w przeglądarce: okładka, link do filmu, zdjęcia kadrów z opisami,
- **raport.md** do wklejenia do Claude albo do importu,
- **miniatura.jpg**: okładka filmu z YouTube, TikToka albo Instagrama; przy pliku z dysku najlepszy kadr z około 1/4 filmu,
- folder **techniczne/**: analiza.json, transkrypcja .srt, kadry, przebieg.log, raport techniczny i prompt dla Claude.

Starsze wyniki (sprzed 0.17.0) nadal działają w Bibliotece, w czacie, w raporcie i w usuwaniu.

## Raport: wszystko w jednym, kroki na samym dole
- W raporcie są: streszczenie, najważniejsze punkty, cytaty, opis autora, pełna transkrypcja z numerami linii, napisy z ekranu i opisy kadrów (w HTML ze zdjęciami).
- Sekcja **„Co trzeba zrobić (według filmu)”** (składniki, kroki, ćwiczenia, wskazówki, błędy) jest na samym końcu.
- Ta sekcja pojawia się tylko wtedy, gdy film coś takiego zawiera. Przy dokumencie albo wykładzie bez instrukcji jej nie ma.

## Prompt dla Claude dopiero po kliknięciu
- Program nie tworzy już sam pliku `prompt_dla_claude.md`. Tekst czeka w analiza.json.
- Plik powstaje w `techniczne/` dopiero po kliknięciu „Kopiuj prompt” albo „Pobierz”.

## Po pobraniu MP3/MP4: „Analizuj” / „Transkrybuj”
- Przy gotowym pobraniu w kolejce są przyciski **Analizuj** i **Transkrybuj** (albo „Transkrybuj i omów”, zależnie od opcji w karcie Transkrypcja). Ten sam plik od razu trafia do kolejki.
- Pobrany plik zostaje w folderze Konwersje i nie jest kopiowany do folderu wyniku.

## Testy
- `tests/test_0170.py`:
  - kolejność sekcji w raporcie i brak kroków przy dokumencie,
  - HTML ze zdjęciami i escapowaniem,
  - wybór miniatury,
  - Biblioteka ze starym i nowym układem,
  - prompt na żądanie,
  - usuwanie całego folderu,
  - przyciski po pobraniu.
- Zaktualizowane: `test_vidsum` (pełny przebieg sprawdza zawartość folderu), `test_gui`, `test_0120`, `test_0130`.

## Czego nie przetestowałem
- Pobrania prawdziwej okładki z YouTube, TikToka i Instagrama. Sandbox nie ma dostępu do tych stron, a yt-dlp w testach pobiera z lokalnego serwera bez okładki.
- Wyglądu raport.html w Twojej przeglądarce na Windowsie.
