"""0.17.1: powiadomienie Windows bez opóźnienia (ciepły PowerShell) i szybsze wykrywanie nowej wersji w trakcie pracy."""
from __future__ import annotations

import base64
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

from vidsum import notify
from tests.test_0161 import _get, srv  # noqa: F401  (fixture)

# Zastępca PowerShella mówiący tym samym protokołem co WARM_SCRIPT (base64(AUMID) spacja base64(XML) → ok/blad)
FAKE_PS = r"""
import base64, sys
print("gotowe", flush=True)
for l in sys.stdin:
    a, x = l.split()
    app, xml = base64.b64decode(a).decode(), base64.b64decode(x).decode()
    open(sys.argv[1], "a", encoding="utf-8").write(app + "|" + xml + "\n")
    print("ok" if xml.startswith("<toast>") else "blad", flush=True)
"""


@pytest.fixture()
def fake_ps(tmp_path, monkeypatch):
    log = tmp_path / "toasty.txt"
    script = tmp_path / "fake_ps.py"
    script.write_text(FAKE_PS, encoding="utf-8")
    real = subprocess.Popen
    started = []

    def popen(cmd, **kw):
        assert cmd[0] == "powershell.exe" and "-Command" in cmd and notify.WARM_SCRIPT in cmd
        started.append(cmd)
        return real([sys.executable, str(script), str(log)], **kw)
    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(notify, "_warm", notify._Warm())
    yield log, started
    notify._warm.stop()


def test_warm_process_started_once_and_reused(fake_ps):
    log, started = fake_ps
    assert notify.warm_up() is True
    t0 = time.time()
    assert notify.toast('Gotowe: "żółć" <&>', "Analiza pełna") is True
    assert notify.toast("Drugie", "x") is True
    assert time.time() - t0 < 2
    assert len(started) == 1                                   # jeden proces na cały czas pracy programu
    lines = log.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2 and lines[0].split("|")[0] == notify.POWERSHELL_AUMID   # bez skrótu w menu Start
    assert "Gotowe: &quot;żółć&quot; &lt;&amp;&gt;" in lines[0] or "Gotowe: \"żółć\" &lt;&amp;&gt;" in lines[0]


def test_warm_process_restarts_after_it_dies(fake_ps):
    log, started = fake_ps
    assert notify.toast("A", "b") is True
    notify._warm.proc.kill(); notify._warm.proc.wait()
    assert notify.toast("C", "d") is True
    assert len(started) == 2 and len(log.read_text(encoding="utf-8").splitlines()) == 2


def test_falls_back_to_cold_powershell_when_warm_fails(monkeypatch):
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(notify, "_warm", notify._Warm())

    def no_popen(*a, **k):
        raise OSError("brak powershell.exe")
    monkeypatch.setattr(subprocess, "Popen", no_popen)
    runs = []
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kw: runs.append(kw["env"]["VS_TOAST_APP"]) or
                        subprocess.CompletedProcess(cmd, 0))
    assert notify.toast("A", "b") is True and runs == [notify.POWERSHELL_AUMID]


def test_not_windows_does_nothing():
    if sys.platform == "win32":
        pytest.skip("tylko poza Windows")
    assert notify.warm_up() is False and notify.toast("a", "b") is False


def test_new_version_seen_within_five_minutes(srv):  # noqa: F811
    base, app, calls, sent = srv
    calls["ver"] = __import__("vidsum").__version__
    _get(base, "/api/aktualizacja?auto=1")
    calls["ver"] = "9.9.9"
    app.update_at -= 200
    assert _get(base, "/api/aktualizacja?auto=1&wiek=300")["jest_nowsza"] is False   # 3 min: z pamięci
    app.update_at -= 120
    assert _get(base, "/api/aktualizacja?auto=1&wiek=300")["jest_nowsza"] is True    # po 5 min: świeże z GitHuba
    assert calls["n"] == 2


def test_ui_checks_every_5_minutes_and_on_focus():
    html = (Path(__file__).parent.parent / "vidsum" / "web" / "index.html").read_text(encoding="utf-8")
    assert "/api/aktualizacja?auto=1&wiek=300" in html and "wiek=3600" not in html
    assert "setInterval(checkUpdatesNow, 5 * 60 * 1000)" in html
    assert re.search(r'addEventListener\("focus", checkUpdatesNow\)', html)
    assert "visibilitychange" in html
