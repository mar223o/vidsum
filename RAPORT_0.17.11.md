# Vidsumly 0.17.11: ciasteczka tylko w razie potrzeby

- **Zawsze najpierw bez logowania.** Ciasteczka idą w ruch tylko wtedy, gdy serwis odpowie, że post wymaga zalogowania („empty media response”, „isn't available to everyone”, prywatne konto, ograniczenie wiekowe, „Sign in to confirm…”). Wtedy program robi **jedną** ponowną próbę z ciasteczkami z wybranej przeglądarki. Dotyczy filmów, konwersji MP3/MP4, postów i komentarzy.
- **Po użyciu nic nie zostaje.** Ciasteczka są czyszczone z pamięci, przy tym pobraniu yt-dlp nie zapisuje niczego w pamięci podręcznej na dysku i nie powstaje plik z ciasteczkami.
- **Widać, kiedy zostały użyte:** „z logowaniem” w kolejce i „Pobrane z logowaniem: tak” w raporcie.
- **Gdy nie uda się nawet z logowaniem:** jeden komunikat z oboma błędami i podpowiedź, co sprawdzić.
- **Ustawienia → Pliki i pobieranie:** „Ciasteczka z przeglądarki — tylko w razie potrzeby” z opisem, jak i kiedy to działa.
- **Testy:** `tests/test_01711.py` (13).
