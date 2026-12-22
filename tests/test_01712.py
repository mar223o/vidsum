"""0.17.12: układ wyniku „Raport” (raport.html w programie) i poprawiony „Zbalansowany”."""
from __future__ import annotations

import json
import shutil
import subprocess
import threading
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from vidsum.tools import find_tool

DATA = Path(__file__).parent / "data" / "frytki_0114" / "analiza.json"


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:9")
    tech = tmp_path / "wyniki" / "Frytki" / "techniczne"
    (tech / "kadry").mkdir(parents=True)
    shutil.copy(DATA, tech / "analiza.json")
    for k in json.loads(DATA.read_text(encoding="utf-8")).get("kadry") or []:
        if k.get("file"):
            subprocess.run([find_tool("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "color=c=orange:s=160x90",
                            "-frames:v", "1", "-y", str(tech / k["file"])], check=True)
    from vidsum import gui
    a = gui.App(tmp_path / "wyniki", "tok")
    s = ThreadingHTTPServer(("127.0.0.1", 0), gui.make_handler(a))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    a.base = f"http://127.0.0.1:{s.server_address[1]}"
    a.jid = next(j.id for j in a.worker.jobs.values() if j.out)
    yield a
    s.shutdown()


def test_report_endpoint(app):
    with urllib.request.urlopen(urllib.request.Request(f"{app.base}/api/zadania/{app.jid}/raport-html",
                                                       headers={"X-Token": "tok"})) as r:
        h = r.read().decode()
    assert '<base target="_blank">' in h and "Streszczenie" in h
    assert f'src="/api/zadania/{app.jid}/plik/kadry/' in h and "?t=tok" in h                # kadry z tokenem
    with urllib.request.urlopen(f"{app.base}/api/zadania/{app.jid}/plik/kadry/" +
                                h.split(f"/api/zadania/{app.jid}/plik/kadry/")[1].split('"')[0]) as r:
        assert r.read()[:2] == b"\xff\xd8"


def test_ui_report_and_balanced_layouts(app):
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1440, "height": 900})
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(f"{app.base}/?t=tok#/wynik/{app.jid}")
        pg.wait_for_selector("#modes")
        assert pg.locator("#modes button").all_inner_texts()[-1].strip() == "Raport"
        pg.click('#modes [data-m="report"]')
        pg.wait_for_selector("iframe.repframe")
        assert pg.locator(".layout").is_hidden()
        assert "Streszczenie" in pg.frame_locator("iframe.repframe").locator("body").inner_text()
        pg.click('#modes [data-m="bal"]')
        pg.wait_for_selector("#res.m-bal #tabs button")
        tabs = pg.evaluate("""() => { const t = document.querySelector('#tabs');
            return [getComputedStyle(t).flexWrap, t.getBoundingClientRect().height]; }""")
        assert tabs[0] == "nowrap" and tabs[1] < 60                                   # zakładki w jednym rzędzie
        h = pg.evaluate("document.querySelector('#cplayer .player').getBoundingClientRect().height")
        assert h <= 900 * 0.47 + 2                                                    # odtwarzacz nie zjada kolumny
        assert pg.evaluate("parseFloat(getComputedStyle(document.querySelector('.summary')).fontSize)") == 15
        assert not errors, errors
        b.close()
