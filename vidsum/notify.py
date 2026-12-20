"""0.16.0: powiadomienia Windows („toast”) po zakończeniu filmu.

Bez dodatkowych bibliotek: Windows PowerShell 5.1 (jest w każdym Windows 10/11) ładuje Windows.UI.Notifications
i pokazuje powiadomienie pod identyfikatorem aplikacji Vidsumly (AppUserModelID ze skrótu w menu Start, który
ustawia instalator). Bez instalatora — np. uruchomienie z kodu — Windows nie zna tego identyfikatora i odrzuca
powiadomienie po cichu, więc wtedy używamy identyfikatora samego PowerShella (powiadomienie przyjdzie „od PowerShell”).

Treść idzie do PowerShella przez zmienną środowiskową (już jako XML z escapowaniem), nie przez wiersz poleceń —
tytuł filmu z cudzysłowami albo znakami specjalnymi niczego nie zepsuje.
"""
from __future__ import annotations

import base64
import json
import re
import urllib.error
import urllib.request
import os
import queue
import subprocess
import sys
import threading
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


# 0.17.1: „ciepły” PowerShell — uruchamiany raz (przy starcie programu), czeka na powiadomienia na wejściu.
# Zimny start PowerShella + ładowanie Windows.UI.Notifications to 1–3 s, przez co powiadomienie przychodziło
# wyraźnie po dźwięku z programu. Jedna linia na powiadomienie: base64(AUMID) spacja base64(XML), odpowiedź ok/blad.
WARM_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null
[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null
[Console]::Out.WriteLine('gotowe'); [Console]::Out.Flush()
while ($null -ne ($l = [Console]::In.ReadLine())) {
  try {
    $p = $l.Split(' ')
    $app = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($p[0]))
    $x = New-Object Windows.Data.Xml.Dom.XmlDocument
    $x.LoadXml([Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($p[1])))
    $t = New-Object Windows.UI.Notifications.ToastNotification $x
    [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show($t)
    [Console]::Out.WriteLine('ok')
  } catch { [Console]::Out.WriteLine('blad') }
  [Console]::Out.Flush()
}
"""


class _Warm:
    def __init__(self):
        self.proc = None
        self.lines: "queue.Queue[str]" = queue.Queue()
        self.lock = threading.Lock()

    def _read(self, proc):
        for raw in proc.stdout:
            self.lines.put(raw.decode("ascii", "replace").strip())
        self.lines.put("")                                   # koniec procesu

    def _start(self, timeout: float) -> bool:
        if self.proc and self.proc.poll() is None:
            return True
        self.lines = queue.Queue()
        self.proc = subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass",
             "-WindowStyle", "Hidden", "-Command", WARM_SCRIPT],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        threading.Thread(target=self._read, args=(self.proc,), daemon=True).start()
        try:
            ok = self.lines.get(timeout=timeout) == "gotowe"
        except queue.Empty:
            ok = False
        if not ok:
            self.stop()
        return ok

    def start(self, timeout: float = 30) -> bool:
        with self.lock:
            try:
                return self._start(timeout)
            except OSError:
                return False

    def show(self, app: str, xml: str, timeout: float = 10) -> bool | None:
        """True/False — odpowiedź ciepłego PowerShella; None — nie działa (wtedy zwykły, zimny start)."""
        with self.lock:
            try:
                if not self._start(30):
                    return None
                line = (base64.b64encode(app.encode()).decode() + " " + base64.b64encode(xml.encode()).decode() + "\n")
                self.proc.stdin.write(line.encode("ascii"))
                self.proc.stdin.flush()
                ans = self.lines.get(timeout=timeout)
            except (OSError, ValueError, queue.Empty):
                self.stop()
                return None
            if ans not in ("ok", "blad"):
                self.stop()
                return None
            return ans == "ok"

    def stop(self):
        p, self.proc = self.proc, None
        if p:
            try:
                p.kill()
            except OSError:
                pass


_warm = _Warm()


def warm_up() -> bool:
    """Uruchamia ciepły PowerShell zawczasu (program wywołuje to w tle przy starcie). Poza Windows: False."""
    return sys.platform == "win32" and _warm.start()


def toast(title: str, body: str, timeout: float = 20) -> bool:
    """Pokazuje powiadomienie. Zwraca True, gdy PowerShell nie zgłosił błędu (Windows mógł je i tak ukryć,
    np. w trybie „Nie przeszkadzać”). Poza Windows nic nie robi i zwraca False."""
    if sys.platform != "win32":
        return False
    app = AUMID if registered() else POWERSHELL_AUMID
    warm = _warm.show(app, toast_xml(title, body))
    if warm is not None:
        return warm
    env = dict(os.environ, VS_TOAST_XML=toast_xml(title, body), VS_TOAST_APP=app)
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


# ---- 0.17.3: powiadomienie na telefon przez ntfy (aplikacja ntfy na iPhone/Android, kanał = nazwa wybrana przez
# użytkownika). Publikacja JSON-em na adres serwera (docs.ntfy.sh/publish, „Publish as JSON”). Wysyłamy tylko tytuł
# i krótką treść — bez plików, transkrypcji, raportów. Nazwa kanału działa jak hasło (kto ją zna, widzi powiadomienia).
TOPIC_RE = re.compile(r"[A-Za-z0-9_-]{1,64}")
NTFY_SERVER = "https://ntfy.sh"


def valid_topic(topic: str) -> bool:
    return bool(TOPIC_RE.fullmatch(topic or ""))


def phone(topic: str, title: str, body: str, server: str = NTFY_SERVER, timeout: float = 15) -> tuple[bool, str]:
    """Wysyła powiadomienie na telefon. Zwraca (udało się, opis błędu)."""
    if not valid_topic(topic):
        return False, "Nazwa kanału: tylko litery, cyfry, - i _, najwyżej 64 znaki."
    server = (server or NTFY_SERVER).rstrip("/")
    if not re.match(r"https?://", server):
        return False, "Adres serwera ntfy musi zaczynać się od https://"
    data = json.dumps({"topic": topic, "title": title[:120], "message": body[:400] or title[:120],
                       "tags": ["film_projector"]}, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(server + "/", data=data, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "Vidsumly"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return 200 <= r.status < 300, ""
    except urllib.error.HTTPError as e:
        return False, f"Serwer ntfy odpowiedział błędem {e.code}."
    except (OSError, ValueError) as e:
        return False, f"Brak połączenia z serwerem ntfy ({type(e).__name__})."
