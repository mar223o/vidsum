"""0.16.0: strona główna z trzema kartami trybów (Analiza / Transkrypcja / Pobierz), pliki czekają do kliknięcia,
powiadomienia Windows po zakończeniu filmu (po każdym / po ostatnim z kolejki / wyłączone)."""
from __future__ import annotations

import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from vidsum import notify


def test_toast_xml_escapes_and_messages():
    x = notify.toast_xml('Gotowe: "Frytki" <&>', "Pełna")
    assert "&lt;&amp;&gt;" in x and "<text>Pełna</text>" in x
    assert notify.message([]) is None
    assert notify.message([{"tytul": "Frytki", "ok": True, "tryb": "Analiza pełna"}]) == ("Gotowe: Frytki", "Analiza pełna")
    t, b = notify.message([{"tytul": "Zły link", "ok": False, "blad": "Film prywatny"}])
    assert t == "Nie udało się: Zły link" and b == "Film prywatny"
    t, b = notify.message([{"tytul": "A", "ok": True}, {"tytul": "B", "ok": True}, {"tytul": "C", "ok": False}])
    assert t == "Gotowe: 2 z 3" and b == "A, B · nie udało się: 1"
    assert notify.message([{"tytul": str(i), "ok": True} for i in range(5)])[0] == "Gotowe: 5 filmów"
    assert notify.message([{"tytul": str(i), "ok": True} for i in range(3)])[0] == "Gotowe: 3 filmy"


def test_toast_is_noop_outside_windows(monkeypatch):
    monkeypatch.setattr(notify.sys, "platform", "linux")
    assert notify.toast("a", "b") is False


class _J:
    def __init__(self, title, status="gotowe", mode="pelna", conv=None, error=None):
        self.status, self.error, self.conv, self.label = status, error, conv, title
        self.opt = type("O", (), {"mode": mode})()
        self._title = title

    def to_dict(self):
        return {"card": {"tytul": self._title}, "konwersja": None, "tytul_filmu": None}


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    from vidsum.gui import App
    a = App(tmp_path / "wyniki", "tok")
    sent: list[tuple] = []
    monkeypatch.setattr(notify, "toast", lambda t, b: sent.append((t, b)) or True)
    a.sent = sent
    return a


def _wait(pred, s=3):
    end = time.time() + s
    while time.time() < end and not pred():
        time.sleep(0.02)
    return pred()


def test_notifications_each_last_and_off(app, monkeypatch):
    assert app.settings["powiadomienia"] == "kazdy"
    app.job_ended(_J("Frytki"))
    app.job_ended(_J("Wykład", mode="mowa"))
    assert _wait(lambda: len(app.sent) == 2)
    assert app.sent == [("Gotowe: Frytki", "Analiza pełna"), ("Gotowe: Wykład", "Transkrypcja z omówieniem")]
    # „po ostatnim”: dopóki coś trwa albo czeka — cisza; potem jedno zbiorcze
    app.sent.clear()
    app.save_settings({"powiadomienia": "ostatni"})
    busy = {"v": True}
    monkeypatch.setattr(app.worker, "idle", lambda: not busy["v"])
    app.job_ended(_J("A"))
    app.job_ended(_J("B", status="blad", error="RuntimeError: Film prywatny"))
    time.sleep(0.2)
    assert app.sent == []
    busy["v"] = False
    app.job_ended(_J("C", conv={"format": "mp3"}))
    assert _wait(lambda: len(app.sent) == 1)
    assert app.sent[0] == ("Gotowe: 2 z 3", "A, C · nie udało się: 1")
    # wyłączone — nic
    app.sent.clear()
    app.save_settings({"powiadomienia": "wylaczone"})
    app.job_ended(_J("D"))
    time.sleep(0.2)
    assert app.sent == []


def test_worker_calls_on_end_after_error(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    from vidsum import gui
    from vidsum.pipeline import Options
    monkeypatch.setattr(gui, "analyze", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("zły plik")))
    ended = []
    w = gui.Worker(None, None, None, ended.append)
    j = gui.Job("abcd0001", "x.mp4", "x.mp4", Options(out_root=tmp_path), None)
    w.submit(j)
    assert _wait(lambda: ended, 5)
    assert ended[0] is j and j.status == "blad" and w.idle()


@pytest.fixture()
def ui(tmp_path, monkeypatch):
    pytest.importorskip("playwright.sync_api")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:9")
    from vidsum import gui
    monkeypatch.setattr(gui, "analyze", lambda *a, **k: time.sleep(30))     # nic nie liczymy naprawdę
    app = gui.App(tmp_path / "wyniki", "tok")
    srv = ThreadingHTTPServer(("127.0.0.1", 0), gui.make_handler(app))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1366, "height": 900})
        errors: list[str] = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        yield f"http://127.0.0.1:{srv.server_address[1]}", app, pg, errors
        b.close()
    srv.shutdown()


def test_ui_three_mode_cards_map_to_settings(ui):
    base, app, pg, errors = ui
    pg.goto(base + "/?t=tok#/")
    pg.wait_for_selector("#kinds")
    assert pg.locator("#kinds .mhead b").all_inner_texts() == ["Analiza", "Transkrypcja", "Pobierz", "Strona"]   # 0.17.3: czwarty kafelek
    assert pg.locator(".mcard.on").get_attribute("data-kind") == "an" and pg.inner_text("#go") == "Analizuj"
    pg.click('.mcard[data-kind="an"] [data-opt="szybki"]')
    assert _wait(lambda: app.settings["tryb"] == "szybki" and app.settings["tryb_an"] == "szybki")
    pg.click('.mcard[data-kind="tr"] [data-opt="transkrypcja"]')
    assert pg.inner_text("#go") == "Transkrybuj"
    assert _wait(lambda: app.settings["tryb"] == "transkrypcja" and app.settings["tryb_tr"] == "transkrypcja")
    pg.click('.mcard[data-kind="tr"] [data-opt="mowa"]')
    assert pg.inner_text("#go") == "Transkrybuj i omów"
    # każdy tryb pamięta swoją opcję: powrót do Analizy przywraca „Szybka”
    pg.click('.mcard[data-kind="an"] .mhead')
    assert _wait(lambda: app.settings["tryb"] == "szybki")
    assert pg.locator('.mcard[data-kind="an"] [data-opt="szybki"]').get_attribute("aria-pressed") == "true"
    assert pg.locator('.mcard[data-kind="tr"] [data-opt="mowa"]').get_attribute("aria-pressed") == "false"   # nieaktywna karta
    pg.click('.mcard[data-kind="dl"] .mhead')
    assert pg.inner_text("#go") in ("Pobierz MP4", "Pobierz MP3")
    assert _wait(lambda: app.settings["tryb_aplikacji"] == "konwersja")
    assert pg.evaluate("document.documentElement.scrollWidth <= innerWidth + 1")
    assert not errors, errors


def test_ui_files_wait_until_click(ui):
    base, app, pg, errors = ui
    pg.goto(base + "/?t=tok#/")
    pg.wait_for_selector("#kinds")
    pg.click('.mcard[data-kind="tr"] [data-opt="transkrypcja"]')
    files = [{"name": n, "mimeType": "video/mp4", "buffer": b"x" * 2048} for n in ("a.mp4", "b.mp4", "c.mp4")]
    pg.set_input_files("#pick", files=files)
    pg.wait_for_selector("#staged .sn")
    assert pg.locator("#staged .sn").all_inner_texts() == ["a.mp4", "b.mp4", "c.mp4"]
    assert "kliknij przycisk" in pg.inner_text("#staged")
    pg.set_input_files("#pick", files=files[:1])                         # ten sam plik drugi raz — bez dubla
    assert pg.locator("#staged .sn").count() == 3
    pg.click('#staged [data-unstage="1"]')                               # usuń „b.mp4” z listy
    assert pg.locator("#staged .sn").all_inner_texts() == ["a.mp4", "c.mp4"]
    pg.wait_for_timeout(800)
    assert not app.worker.jobs                                           # nic nie poszło przed kliknięciem
    pg.click("#go")
    assert _wait(lambda: len(app.worker.jobs) == 2, 8)
    assert sorted(j.label for j in app.worker.jobs.values()) == ["a.mp4", "c.mp4"]
    assert {j.opt.mode for j in app.worker.jobs.values()} == {"transkrypcja"}   # tryb z karty
    assert pg.locator("#staged .sn").count() == 0
    assert not errors, errors


def test_ui_notification_setting(ui):
    base, app, pg, errors = ui
    pg.goto(base + "/?t=tok#/ustawienia")
    pg.click('.setnav [data-sec="notif"]')                              # 0.16.1: osobna zakładka
    assert pg.locator("#s_powiadomienia option").all_inner_texts() == ["Po każdym filmie", "Po ostatnim filmie z kolejki", "Wyłączone"]
    pg.select_option("#s_powiadomienia", "ostatni")
    assert _wait(lambda: app.settings["powiadomienia"] == "ostatni")
    assert not errors, errors
