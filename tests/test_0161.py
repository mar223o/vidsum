"""0.16.1: aktualizacje sprawdzane także w trakcie pracy (bez ponownego uruchamiania), powiadomienie Windows o nowej
wersji, osobna zakładka „Powiadomienia” w Ustawieniach."""
from __future__ import annotations

import json
import threading
import time
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from vidsum import notify


@pytest.fixture()
def srv(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:9")
    from vidsum import gui, update
    calls = {"n": 0, "ver": "0.16.0"}

    def fake_check(token=None):
        calls["n"] += 1
        newer = calls["ver"] != gui.__version__
        return {"aktualna": gui.__version__, "najnowsza": calls["ver"], "jest_nowsza": newer,
                "rodzaj": "kod" if newer else None, "rozmiar_mb": 0.6, "strona": "https://example.com"}
    monkeypatch.setattr(update, "check", fake_check)
    sent = []
    monkeypatch.setattr(notify, "toast", lambda t, b: sent.append((t, b)) or True)
    app = gui.App(tmp_path / "wyniki", "tok")
    s = ThreadingHTTPServer(("127.0.0.1", 0), gui.make_handler(app))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{s.server_address[1]}"
    yield base, app, calls, sent
    s.shutdown()


def _get(base, path):
    req = urllib.request.Request(base + path, headers={"X-Token": "tok"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def _wait(pred, s=3):
    end = time.time() + s
    while time.time() < end and not pred():
        time.sleep(0.02)
    return pred()


def test_live_check_uses_shorter_cache_and_notifies_once(srv):
    base, app, calls, sent = srv
    calls["ver"] = app_ver = __import__("vidsum").__version__            # na razie brak nowej wersji
    assert _get(base, "/api/aktualizacja?auto=1")["jest_nowsza"] is False and calls["n"] == 1
    calls["ver"] = "9.9.9"                                                # wychodzi nowa wersja
    assert _get(base, "/api/aktualizacja?auto=1")["jest_nowsza"] is False # przy starcie: wynik pamiętany 6 h
    app.update_at -= 3601                                                 # minęła godzina
    assert _get(base, "/api/aktualizacja?auto=1")["jest_nowsza"] is False # start-owe pytanie: nadal z pamięci
    u = _get(base, "/api/aktualizacja?auto=1&wiek=3600")                  # w trakcie pracy: co godzinę → świeże
    assert u["jest_nowsza"] is True and u["najnowsza"] == "9.9.9" and calls["n"] == 2
    assert _wait(lambda: sent == [("Nowa wersja Vidsumly: 9.9.9", "Kliknij „Zaktualizuj teraz” na stronie głównej programu.")])
    app.update_at -= 3601
    _get(base, "/api/aktualizacja?auto=1&wiek=3600")
    time.sleep(0.2)
    assert len(sent) == 1                                                 # raz na wersję
    assert app_ver


def test_live_check_can_be_turned_off(srv):
    base, app, calls, sent = srv
    app.save_settings({"aktualizacje_w_trakcie": False})
    assert _get(base, "/api/aktualizacja?auto=1&wiek=3600") == {"wylaczone": True}
    assert calls["n"] == 0
    app.save_settings({"aktualizacje_w_trakcie": True, "powiadom_aktualizacja": False})
    calls["ver"] = "9.9.9"
    assert _get(base, "/api/aktualizacja?auto=1&wiek=3600")["jest_nowsza"] is True
    time.sleep(0.2)
    assert sent == []                                                     # powiadomienie o wersji wyłączone


def test_ui_bar_appears_without_restart_and_notifications_tab(srv):
    pytest.importorskip("playwright.sync_api")
    base, app, calls, sent = srv
    from playwright.sync_api import sync_playwright
    calls["ver"] = __import__("vidsum").__version__
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1366, "height": 900})
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(base + "/?t=tok#/")
        pg.wait_for_selector("#kinds")
        pg.wait_for_timeout(500)
        assert pg.inner_text("#updbar") == ""
        calls["ver"] = "9.9.9"
        app.update_at -= 3601
        pg.evaluate("checkUpdatesNow()")                                  # to samo robi zegar co 10 min
        pg.wait_for_selector("#updbar .updbar")
        assert "9.9.9" in pg.inner_text("#updbar") and "9.9.9" in pg.inner_text("#toast")
        # Ustawienia: osobna zakładka „Powiadomienia”
        pg.click('nav a[data-nav="set"]')
        pg.click('.setnav [data-sec="notif"]')
        sec = pg.locator('section.sets[data-sec="notif"]')
        assert sec.locator("h2").inner_text() == "Powiadomienia"
        for k in ("#s_powiadomienia", "#s_powiadom_aktualizacja", "#s_dzwieki"):
            assert sec.locator(k).count() == 1, k
        assert pg.locator('section.sets[data-sec="ui"] #s_dzwieki').count() == 0
        pg.select_option("#s_powiadom_aktualizacja", "false")
        assert _wait(lambda: app.settings["powiadom_aktualizacja"] is False)
        pg.click('.setnav [data-sec="upd"]')
        pg.select_option("#s_aktualizacje_w_trakcie", "false")
        assert _wait(lambda: app.settings["aktualizacje_w_trakcie"] is False)
        assert not errors, errors
        b.close()
