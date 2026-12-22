# Vidsumly 0.17.6: posty ze zdjęciami i tekstem, czytelniejsze błędy

## Posty bez filmu (Instagram, TikTok, Reddit, X, Facebook…)
- **Kiedy:** link, który yt-dlp zna, ale w którym nie ma filmu („No video formats found”, „No media found”). Program sam przełącza się na analizę posta. Nowy kafelek nie jest potrzebny: wklejasz link jak zawsze.
- **Instagram, TikTok i inne:** podpis, autor i zdjęcia (także karuzela) z danych yt-dlp, bez pobierania filmu. Zapasowo: metadane strony posta.
- **Reddit:** tytuł, treść, zdjęcia (także galeria) i 8 najwyżej ocenianych komentarzy, z publicznych danych wpisu (`.json`).
- **Zdjęcia:** zapisywane w `techniczne/obrazy/`. Opisuje je model obrazu (ten sam co kadry) razem z napisami na zdjęciu. Opisy trafiają do treści, więc streszczenie uwzględnia też to, co jest na zdjęciach.
- **Raport** jak przy stronie: „Link do posta”, „Treść posta”, galeria zdjęć z opisami, a „Co trzeba zrobić” na samym dole, tylko gdy post to podaje. Pierwsze zdjęcie jest miniaturą.

## Błędy w kolejce
- Kliknięcie w błąd kopiuje go do schowka. Można też zaznaczyć fragment. Zaznaczenie nie znika już przy odświeżaniu kolejki co 1,5 s.
- Linki w treści błędu są klikalne.
- Gdy karta nie ma jeszcze tytułu, adres w miejscu tytułu jest klikalny.
- Pod błędem jest **„Prawdopodobna przyczyna”** z radą, co zrobić:
  - 429 (odczekaj, wyłącz lub zmień VPN, ciasteczka),
  - post bez filmu,
  - wymagane logowanie,
  - zwykła strona,
  - 403 i 404,
  - strona bez tekstu,
  - Ollama,
  - ffmpeg -22,
  - internet,
  - brak miejsca na dysku.

## Testy
- `tests/test_0176.py` (6):
  - rozpoznanie błędu, Instagram (zdjęcie, karuzela), Reddit (galeria, komentarze);
  - pełny przebieg ze zdjęciami;
  - przejście z analizy na post;
  - w przeglądarce: podpowiedź, kopiowanie, linki, trwałość zaznaczenia.
- Całość: 364 testy przechodzą, 3 pominięte.

## Czego nie przetestowałem
- Prawdziwych postów z Instagrama, TikToka i Reddita, bo sandbox nie ma do nich dostępu. Odpowiedzi yt-dlp i Reddita są odtworzone na lokalnym serwerze. Instagram często wymaga zalogowania do postów ze zdjęciami. Wtedy pomoże ustawienie „Ciasteczka z przeglądarki”.
