"""Sprawdzenie na prawdziwym Windows (CI): powiadomienie Windows (toast) z instalacji Vidsumly.
Instalator utworzył skrót w menu Start z AppUserModelID „Vidsumly.Aplikacja”, więc powiadomienie idzie jako Vidsumly.
Uruchomienie: python tests/win_notify_check.py <folder instalacji>"""
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.path.insert(0, sys.argv[1])
from vidsum import notify  # noqa: E402

print("skrót z AUMID Vidsumly:", notify.registered())
assert notify.registered(), "instalator nie utworzył skrótu Vidsumly w menu Start"
title, body = notify.message([{"tytul": 'Test "żółć" <&>', "ok": True, "tryb": "Analiza pełna"}])
ok = notify.toast(title, body)
print("powiadomienie:", ok)
assert ok, "PowerShell nie pokazał powiadomienia (Windows.UI.Notifications)"
print("powiadomienia: ok")
