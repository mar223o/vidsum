# Vidsumly 0.17.2: link do filmu w raporcie i w prompcie dla Claude

- **raport.md i raport.html:** na górze jest „Link do filmu”, czyli dokładnie ten adres, który został wklejony. W HTML link jest klikalny.
- **Prompt dla Claude:** w metadanych jest „link do filmu”. Jeśli przepis wyda się dziwny, Claude może wskazać, z którego filmu pochodzi.
- **Pobierz → Analizuj:** link z pobrania przechodzi do analizy. Zostaje też po ponownym uruchomieniu programu w trakcie kolejki.
- **Raport z zestawu (CLI):** każdy film ma swój link.
- **Starsze analizy:** link brany jest z wejścia (gdy było linkiem) albo z adresu podanego przez yt-dlp. Przy pliku z dysku raport pokazuje nazwę pliku.

## Testy
- `tests/test_0170.py`: 3 nowe testy.
- `test_vidsum::test_link_download_via_ytdlp`: pełny przebieg z linku sprawdza link w raport.md, w raport.html i w prompcie.
