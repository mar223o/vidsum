# Vidsumly 0.17.7: błędy i kolejka po restarcie, logowanie do Instagrama przez Firefoksa

## Kolejka i błędy zostają
- **Błędy** są zapisywane w `kolejka.json` (50 ostatnich, z treścią, tytułem i linkiem). Wracają po aktualizacji oraz po wyłączeniu i włączeniu programu. Zostają, dopóki nie klikniesz „Ponów” albo nowego przycisku **✕ (Usuń)** przy błędzie.
- **Oczekujące filmy** były zapisywane już wcześniej. Teraz program dodatkowo zapisuje kolejkę tuż przed instalacją aktualizacji.
- Pliki przeciągnięte do programu, które skończyły się błędem, nie są usuwane po dobie, póki błąd jest na liście. Dzięki temu „Ponów” dalej działa.

## Instagram: „empty media response” i „isn't available to everyone”
- Oba błędy znaczą, że Instagram pokazuje post tylko zalogowanym (drugi dotyczy treści z ograniczeniem: wiek, region, treści wrażliwe).
- Pod błędem jest teraz konkretna podpowiedź: zaloguj się w **Firefoksie** i w Ustawieniach → „Ciasteczka z przeglądarki” wybierz Firefox.
- Chrome (od wersji 127) i Edge na Windows nie oddają ciasteczek innym programom. yt-dlp zgłasza wtedy „Failed to decrypt with DPAPI” albo „Could not copy Chrome cookie database”, a program ma dla tych błędów osobną podpowiedź.
- W Ustawieniach Firefox jest pierwszy na liście, z dopiskiem „(zalecany)” i opisem.

## Testy
- `tests/test_0177.py`:
  - podpowiedzi dla 5 prawdziwych komunikatów;
  - kolejka i błędy po ponownym uruchomieniu, usuwanie błędu;
  - ponowienie przywróconego błędu.
- Całość: 367 testów przechodzi, 3 pominięte.
