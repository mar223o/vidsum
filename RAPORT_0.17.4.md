# Vidsumly 0.17.4: link w złym kafelku trafia do właściwego

- **Strona w złym kafelku.** Link do zwykłej strony (artykuł, przepis) wklejony w Analizę, Transkrypcję albo Pobierz nie kończy się już błędem „Unsupported URL”. Program pokazuje komunikat „To nie film, tylko strona internetowa — dodałem ją do kafelka Strona” i streszcza stronę.
- **Film w kafelku Strona.** Link do filmu (YouTube, Instagram, TikTok, Facebook, X, Vimeo… czyli serwisy, które zna yt-dlp) wklejony w kafelek Strona trafia do Analizy, w trybie wybranym w karcie Analiza, z komunikatem „To film, nie strona — dodałem go do Analizy”.
- **Jak to rozpoznaje:** lista serwisów yt-dlp (ponad 1700, sprawdzana bez łączenia z siecią) plus końcówka pliku (.mp4, .mp3…). Sprawdzenie trwa ok. 0,25 s przy pierwszym linku, potem kilka ms.
- **Testy:** `tests/test_0174.py` (15).
