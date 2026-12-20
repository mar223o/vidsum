"""0.17.4: link w złym kafelku trafia do właściwego (strona w Analizie/Transkrypcji/Pobierz → Strona; film w Stronie →
Analiza) z komunikatem, zamiast kończyć się błędem „Unsupported URL”."""
from __future__ import annotations

import json
import time
import urllib.request

import pytest

from tests.test_0173_strona import _post, _wait_done, app, fake_llm, site  # noqa: F401  (fiksury)
from vidsum.webpage import link_kind


@pytest.mark.parametrize("url,kind", [
    ("https://dietetycy.org.pl/platki-owsiane-na-super-sniadanie/", "strona"),
    ("https://www.kwestiasmaku.com/przepis/owsianka", "strona"),
    ("https://pl.wikipedia.org/wiki/Owsianka", "strona"),
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ", "film"), ("https://youtu.be/dQw4w9WgXcQ", "film"),
    ("https://www.instagram.com/reel/DAu_yl8onH1/?igsh=abc", "film"),
    ("https://www.tiktok.com/@user/video/7300000000000000000", "film"), ("https://vm.tiktok.com/ZMabc123/", "film"),
    ("https://example.com/nagranie.mp4", "film"), ("https://example.com/a/b.MP3?x=1", "film"),
    ("C:/Filmy/a.mp4", "inne"), ("przepis na owsiankę", "inne")])
def test_link_kind(url, kind):
    assert link_kind(url) == kind


def test_page_link_in_video_tiles_goes_to_page(app, site, fake_llm, monkeypatch):  # noqa: F811
    from vidsum import gui
    monkeypatch.setattr(gui, "analyze", lambda *a: (_ for _ in ()).throw(AssertionError("nie powinno być analizy filmu")))
    url = site + "/platki.html"
    assert link_kind(url) == "strona"
    pages = (site + "/platki.html", site + "/artykul.html", site + "/platki.html")
    for page, body in zip(pages, ({"tryb": "pelna"}, {"tryb": "transkrypcja"}, {"konwersja": "mp3"})):
        if body.get("konwersja"):
            _wait_done(app)                       # ten sam link po zakończeniu — nie jest dublem w kolejce
        j = _post(app.base, "/api/link", {"zrodlo": page, **body})
        assert j["przeniesiono"] == "strona" and j["tryb"] == "strona" and not j["konwersja"], body
    jobs = _wait_done(app)
    assert len(jobs) == 3 and all(x.status == "gotowe" and x.opt.mode == "strona" for x in jobs), [x.log[-2:] for x in jobs]
    assert app.settings.get("tryb") != "strona" and app.settings.get("tryb_aplikacji") != "strona"


def test_video_link_in_page_tile_goes_to_analysis(app, monkeypatch):  # noqa: F811
    from vidsum import gui
    started = []
    monkeypatch.setattr(gui, "analyze", lambda src, opt, log: started.append((src, opt.mode)) or time.sleep(30))
    app.save_settings({"tryb_an": "szybki"})
    j = _post(app.base, "/api/link", {"zrodlo": "https://youtu.be/dQw4w9WgXcQ", "tryb": "strona"})
    assert j["przeniesiono"] == "analiza" and j["tryb"] == "szybki"
    for _ in range(100):
        if started:
            break
        time.sleep(0.03)
    assert started == [("https://youtu.be/dQw4w9WgXcQ", "szybki")]
    app.worker.set_paused(True)                                                    # bez prawdziwego pobierania
    k = _post(app.base, "/api/link", {"zrodlo": "https://www.instagram.com/reel/XYZ123/", "konwersja": "mp4"})
    assert k["przeniesiono"] is None and k["konwersja"]["format"] == "mp4"          # film w Pobierz — bez zmian


def test_ui_message_when_page_pasted_in_analysis(app, site, fake_llm):  # noqa: F811
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    url = site + "/platki.html"
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1366, "height": 900})
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(app.base + "/?t=tok#/")
        pg.wait_for_selector('#kinds .mhead[data-kind="an"]')
        pg.click('#kinds .mhead[data-kind="an"]')
        pg.fill("#links", url)
        pg.click("#go")
        pg.wait_for_function("document.querySelector('#toast').textContent.includes('kafelka Strona')")
        assert pg.evaluate("location.hash") in ("", "#/")                              # zostaje na stronie głównej
        assert _wait_done(app)[0].opt.mode == "strona"
        assert not errors, errors
        b.close()
