# Vidsumly 0.17.1: powiadomienia bez opóźnienia, nowa wersja widoczna bez restartu

## Powiadomienie Windows razem z dźwiękiem
- **Przyczyna:** przy każdym powiadomieniu program uruchamiał PowerShell od zera i ładował moduł powiadomień, co trwało 1–3 s. Dlatego powiadomienie przychodziło po dźwięku z aplikacji.
- **Zmiana:** PowerShell startuje raz, w tle przy uruchomieniu programu, i czeka gotowy. Powiadomienie pokazuje się od razu.
- Gdy ciepły PowerShell nie działa, program pokazuje powiadomienie starym sposobem.

## Nowa wersja bez ponownego uruchamiania
- **Przyczyna:** strona pytała co 10 min, ale wynik z GitHuba był pamiętany przez godzinę. Nowa wersja mogła się więc pojawić dopiero po około 70 min, a po restarcie od razu.
- **Zmiana:** program pyta co 5 min i za każdym razem, gdy wracasz do okna. Wynik z GitHuba pamięta najwyżej 5 min.

## Testy
- `tests/test_0171.py`:
  - protokół ciepłego PowerShella (na zastępczym procesie),
  - restart po awarii,
  - powrót do starego sposobu,
  - wykrycie nowej wersji po 5 min,
  - pytanie przy powrocie do okna.
- Na Windows w CI: `tests/win_notify_check.py` mierzy czas ciepłego powiadomienia (musi być poniżej 1 s).
