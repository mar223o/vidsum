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
import time  # noqa: E402
t0 = time.time()
print("ciepły PowerShell gotowy:", notify.warm_up(), f"({time.time() - t0:.1f} s)")
for i in range(2):
    t0 = time.time()
    ok = notify.toast(f"Ciepłe powiadomienie {i + 1}", "Vidsumly 0.17.1")
    dt = time.time() - t0
    print(f"ciepłe powiadomienie {i + 1}: {ok}, {dt:.2f} s")
    assert ok and dt < 1.0, "ciepłe powiadomienie powinno być natychmiast"
assert notify._warm.proc is not None and notify._warm.proc.poll() is None, "ciepły PowerShell nie działa"
print("powiadomienia: ok")
