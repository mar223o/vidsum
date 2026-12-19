"""0.16.0: powiadomienia Windows („toast”) po zakończeniu filmu.

Bez dodatkowych bibliotek: Windows PowerShell 5.1 (jest w każdym Windows 10/11) ładuje Windows.UI.Notifications
i pokazuje powiadomienie pod identyfikatorem aplikacji Vidsumly (AppUserModelID ze skrótu w menu Start, który
ustawia instalator). Bez instalatora — np. uruchomienie z kodu — Windows nie zna tego identyfikatora i odrzuca
powiadomienie po cichu, więc wtedy używamy identyfikatora samego PowerShella (powiadomienie przyjdzie „od PowerShell”).

Treść idzie do PowerShella przez zmienną środowiskową (już jako XML z escapowaniem), nie przez wiersz poleceń —
tytuł filmu z cudzysłowami albo znakami specjalnymi niczego nie zepsuje.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path
from xml.sax.saxutils import escape

from .winicon import APP_ID as AUMID

POWERSHELL_AUMID = r"{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe"

SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null
$x = New-Object Windows.Data.Xml.Dom.XmlDocument
$x.LoadXml($env:VS_TOAST_XML)
$t = New-Object Windows.UI.Notifications.ToastNotification $x
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($env:VS_TOAST_APP).Show($t)
"""


def toast_xml(title: str, body: str) -> str:
    return ("<toast><visual><binding template=\"ToastGeneric\">"
            f"<text>{escape(title[:120])}</text><text>{escape(body[:240])}</text>"
            "</binding></visual></toast>")


def registered() -> bool:
    """Czy skrót Vidsumly z naszym AppUserModelID istnieje (instalacja z instalatora)."""
    appdata = Path(os.environ.get("APPDATA", ""))      # instalator (PrivilegesRequired=lowest) kładzie skrót tutaj
    return (appdata / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Vidsumly" / "Vidsumly.lnk").is_file()


def toast(title: str, body: str, timeout: float = 20) -> bool:
    """Pokazuje powiadomienie. Zwraca True, gdy PowerShell zakończył się bez błędu (Windows mógł je i tak ukryć,
    np. w trybie „Nie przeszkadzać”). Poza Windows nic nie robi i zwraca False."""
    if sys.platform != "win32":
        return False
    env = dict(os.environ, VS_TOAST_XML=toast_xml(title, body),
               VS_TOAST_APP=AUMID if registered() else POWERSHELL_AUMID)
    try:
        r = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
                            "-WindowStyle", "Hidden", "-Command", SCRIPT],
                           env=env, capture_output=True, timeout=timeout,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode == 0
    except Exception:
        return False


def message(done: list[dict]) -> tuple[str, str] | None:
    """Tytuł i treść powiadomienia dla zakończonych zadań: [{"tytul", "ok", "tryb", "blad"}, …]."""
    if not done:
        return None
    ok = [d for d in done if d.get("ok")]
    bad = [d for d in done if not d.get("ok")]
    if len(done) == 1:
        d = done[0]
        if d.get("ok"):
            return f"Gotowe: {d.get('tytul') or 'film'}", d.get("tryb") or "Wynik czeka w Vidsumly."
        return f"Nie udało się: {d.get('tytul') or 'film'}", (d.get("blad") or "Szczegóły w Vidsumly.")
    title = f"Gotowe: {len(ok)} z {len(done)}" if bad else f"Gotowe: {len(ok)} " + ("filmy" if 2 <= len(ok) % 10 <= 4 and not 12 <= len(ok) % 100 <= 14 else "filmów")
    names = ", ".join(d.get("tytul") or "film" for d in ok[:3]) + ("…" if len(ok) > 3 else "")
    body = names + (f" · nie udało się: {len(bad)}" if bad else "")
    return title, body
