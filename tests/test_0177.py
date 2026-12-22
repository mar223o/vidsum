"""0.17.7: podpowiedzi przy błędach Instagrama wymagających logowania (pusta odpowiedź, post z ograniczeniem)
i przy nieudanym odczycie ciasteczek z Chrome/Edge (Windows: szyfrowanie App-Bound) — zalecany Firefox."""
from __future__ import annotations

import pytest

from tests.test_0173_strona import app  # noqa: F401  (fiksura)

CASES = [
    ("DownloadError: ERROR: [Instagram] De-uotaT1-V: Instagram sent an empty media response. Check if this post is "
     "accessible in your browser without being logged-in. If it is not, then use --cookies-from-browser or --cookies",
     "nie pokazuje tego posta bez zalogowania"),
    ("DownloadError: ERROR: [Instagram] DeuUTFDoeuR: This content isn't available to everyone: It can't be seen by "
     "certain audiences.", "post z ograniczeniem"),
    ("ERROR: Failed to decrypt with DPAPI. See https://github.com/yt-dlp/yt-dlp/issues/10927 for more info",
     "nie mógł odczytać ciasteczek"),
    ("ERROR: Could not copy Chrome cookie database. See https://github.com/yt-dlp/yt-dlp/issues/7271", "Zainstaluj Firefoksa"),
    ("DownloadError: ERROR: [Instagram] DAu_yl8onH1: Unable to download webpage: HTTP Error 429: Too Many Requests", "Odczekaj"),
]


def test_hints_for_login_errors(app):  # noqa: F811
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.goto(app.base + "/?t=tok#/")
        pg.wait_for_function("typeof errHint === 'function'")
        for err, want in CASES:
            assert want in pg.evaluate("e => errHint(e)", err), err
        pg.goto(app.base + "/?t=tok#/ustawienia")
        pg.wait_for_selector("#s_ciasteczka_z", state="attached")
        opts = pg.locator("#s_ciasteczka_z option").all_inner_texts()
        assert opts[1] == "Firefox (zalecany)" and "Chrome i Edge na Windows" in pg.text_content("body")
        b.close()


def test_errors_and_queue_survive_restart(tmp_path, monkeypatch):
    """0.17.7: po aktualizacji albo wyłączeniu i włączeniu programu kolejka i błędy zostają."""
    import time
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:9")
    from vidsum import gui
    from vidsum.gui import Job

    def boom(src, opt, log):
        opt.on_partial("meta", {"tytul": "Owsianka z jabłkiem"}) if opt.on_partial else None
        raise RuntimeError("DownloadError: ERROR: [Instagram] X: HTTP Error 429: Too Many Requests")
    monkeypatch.setattr(gui, "analyze", boom)
    a1 = gui.App(tmp_path / "wyniki", "tok")
    s = {**a1.job_settings(None), "tryb": "pelna"}
    bad = Job("bad00001", "https://www.instagram.com/reel/AAA/", "x", a1.options(s), None)
    bad.settings = s
    a1.worker.submit(bad)
    for _ in range(200):
        if bad.status == "blad":
            break
        time.sleep(0.02)
    assert bad.status == "blad"
    time.sleep(0.1)
    a1.worker.set_paused(True)
    wait = Job("wait0001", "https://youtu.be/bbbbbbbbbbb", "y", a1.options(s), None)
    wait.settings = s
    a1.worker.submit(wait)

    a2 = gui.App(tmp_path / "wyniki", "tok")                    # „po restarcie / po aktualizacji”
    r = a2.worker.jobs["bad00001"]
    assert r.status == "blad" and "429" in r.error and r.finished
    assert r.to_dict()["tytul_filmu"] == "Owsianka z jabłkiem" and r.link() == "https://www.instagram.com/reel/AAA/"
    assert [j.id for j in a2.worker.pending] == ["wait0001"] and a2.worker.paused
    assert a2.worker.remove("bad00001") and "bad00001" not in a2.worker.jobs
    a3 = gui.App(tmp_path / "wyniki", "tok")
    assert "bad00001" not in a3.worker.jobs                       # usunięty błąd nie wraca
    assert "wait0001" in a3.worker.jobs


def test_restored_error_can_be_retried(tmp_path, monkeypatch):
    import json
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    from vidsum import gui
    from vidsum.gui import app_dir
    app_dir().mkdir(parents=True, exist_ok=True)
    (app_dir() / "kolejka.json").write_text(json.dumps({"wersja": 1, "wstrzymana": False, "zadania": [], "bledy": [
        {"id": "old00001", "zrodlo": "https://youtu.be/ccccccccccc", "nazwa": "x", "ustawienia": {"tryb": "szybki"},
         "stan": "blad", "blad": "HTTP Error 429", "start": 1.0, "koniec": 2.0}]}), encoding="utf-8")
    started = []
    monkeypatch.setattr(gui, "analyze", lambda src, opt, log: started.append(opt.mode) or None)
    a = gui.App(tmp_path / "wyniki", "tok")
    j = a.worker.jobs["old00001"]
    assert j.status == "blad" and not a.worker.paused
    assert a.worker.retry("old00001")
    for _ in range(200):
        if started:
            break
        __import__("time").sleep(0.02)
    assert started == ["szybki"]
