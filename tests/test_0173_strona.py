"""0.17.3: czwarty kafelek „Strona” — streszczenie strony internetowej (artykuł, przepis)."""
from __future__ import annotations

import functools
import json
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from vidsum import webpage
from vidsum.tools import find_tool

DATA = Path(__file__).parent / "data" / "strony"

ARTICLE = """<html><head><title>Ile białka jeść? — Blog</title></head><body>
<div class="menu"><a>Start</a> <p>Menu: start, blog, kontakt, o nas, regulamin serwisu</p></div>
<div class="post"><h2>Ile białka jeść na masie?</h2>
<p>Badania sugerują 1,6–2,2 g białka na kilogram masy ciała dziennie przy treningu siłowym.</p>
<p>Więcej niż 2,2 g zwykle nie daje dodatkowych efektów, a kosztuje więcej pieniędzy i miejsca w diecie.</p>
<script>alert('x')</script></div>
<footer><p>Stopka serwisu z linkami do polityki prywatności i regulaminu.</p></footer></body></html>"""

CANNED = {"typ": "przepis", "tytul": "Owsianka", "tytul_akcent": "na śniadanie",
          "teza": "Owsianka z jabłkiem syci do obiadu [A2].", "streszczenie": ["Beta-glukany sycą [A4]."],
          "co_masz_zrobic": {"kroki": [{"t": 0, "tekst": "zmyślony krok modelu"}], "wskazowki": ["Dodaj skyr [A7]."]},
          "najwazniejsze": [{"t": 0, "tytul": "Błonnik", "opis": "Syci [A4]."}]}


@pytest.fixture(scope="module")
def site(tmp_path_factory):
    d = tmp_path_factory.mktemp("site")
    shutil.copy(DATA / "przepis.html", d / "platki.html")
    (d / "artykul.html").write_text(ARTICLE, encoding="utf-8")
    (d / "pusta.html").write_text("<html><body><div id=app></div><script>render()</script></body></html>", encoding="utf-8")
    (d / "img").mkdir()
    subprocess.run([find_tool("ffmpeg"), "-v", "error", "-f", "lavfi", "-i", "testsrc=size=320x180", "-frames:v", "1",
                    "-y", str(d / "img" / "owsianka.png")], check=True)

    class H(SimpleHTTPRequestHandler):
        def do_GET(self):
            if self.path.startswith("/zablokowana"):
                self.send_response(403); self.end_headers(); return
            return super().do_GET()

        def log_message(self, *a):
            pass
    s = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=str(d)))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}"
    s.shutdown()


class Opt:
    def __init__(self, out, summary="auto"):
        self.out_root, self.summary, self.text_model, self.summary_model = out, summary, "gemma3:4b", None
        self.ollama_host, self.allow_api_key, self.mode = "http://127.0.0.1:9", False, "strona"


@pytest.fixture()
def fake_llm(monkeypatch):
    from vidsum import llm
    prompts = []
    monkeypatch.setattr(llm.Ollama, "ensure", lambda self, log=print: None)
    monkeypatch.setattr(llm.Ollama, "complete", lambda self, p, as_json=False, **k: prompts.append(p) or json.dumps(CANNED))
    return prompts


def test_parse_recipe_page_skips_menu_ads_comments():
    i = webpage.parse((DATA / "przepis.html").read_text(encoding="utf-8"), "https://dietetycy.org.pl/platki/")
    text = " ".join(b["tekst"] for b in i["bloki"])
    assert i["tytul"] == "Płatki owsiane na super śniadanie" and i["strona"] == "Dietetycy.org.pl"
    assert i["obraz"] == "https://dietetycy.org.pl/img/owsianka.png"
    for junk in ("Strona główna", "cookie", "REKLAMA", "Super przepis", "prawa zastrzeżone", "Kup teraz", "color:red"):
        assert junk not in text, junk
    assert "skyrem. To proste." in text and "syci na długo & dobrze" in text
    r = i["przepis"]
    assert r["skladniki"] == ["80 g płatków owsianych", "300 ml mleka", "1 jabłko", "1 łyżeczka cynamonu"]
    assert r["kroki"] == ["Zagotuj mleko.", "— Gotowanie —", "Wsyp płatki i gotuj 5 minut, mieszając.", "Dodaj starte jabłko i cynamon."]
    assert (r["czas_calkowity"], r["porcje"], r["kalorie"]) == ("15 min", "2 porcje", "420 kcal")


def test_parse_article_without_main_or_ld():
    i = webpage.parse(ARTICLE, "https://blog.example.com/bialko")
    texts = [b["tekst"] for b in i["bloki"]]
    assert texts[0] == "Ile białka jeść na masie?" and any("1,6–2,2 g" in t for t in texts)
    assert not any("Menu:" in t or "Stopka" in t or "alert" in t for t in texts)
    assert i["przepis"] is None and i["tytul"] == "Ile białka jeść? — Blog" and i["strona"] == "blog.example.com"


@pytest.mark.parametrize("raw,exp", [("PT1H20M", "1 h 20 min"), ("PT45M", "45 min"), ("P1DT2H", "26 h"), ("", ""), ("abc", "")])
def test_iso_duration(raw, exp):
    assert webpage._iso_dur(raw) == exp


def test_full_page_analysis(site, tmp_path, fake_llm):
    url = site + "/platki.html"
    tech = webpage.analyze_page(url, Opt(tmp_path))
    top = tech.parent
    assert sorted(p.name for p in top.iterdir()) == ["miniatura.jpg", "raport.html", "raport.md", "techniczne"]
    assert (top / "miniatura.jpg").read_bytes()[:2] == b"\xff\xd8"                    # PNG ze strony → JPG
    a = json.loads((tech / "analiza.json").read_text(encoding="utf-8"))
    assert a["rodzaj_wyniku"] == "strona" and a["zrodlo"]["link"] == url and a["kadry"][0]["file"] == "okladka.jpg"
    kroki = [k["tekst"] for k in a["streszczenie"]["dane"]["co_masz_zrobic"]["kroki"]]
    assert "zmyślony krok modelu" not in kroki and kroki[0] == "Zagotuj mleko."       # przepis ze strony wygrywa
    md = (top / "raport.md").read_text(encoding="utf-8")
    assert md.index("## W skrócie") < md.index("## Treść strony") < md.index("## Co trzeba zrobić (według strony)")
    assert f"**Link do strony:** {url}" in md and "1 łyżeczka cynamonu" in md and "\n2. Wsyp płatki" in md
    h = (top / "raport.html").read_text(encoding="utf-8")
    assert '<ol start="2">' in h and 'src="miniatura.jpg"' in h and "Otwórz stronę" in h
    assert url in a["prompt_dla_claude"] and "[A2]" in a["prompt_dla_claude"]
    assert "[A1] ## Płatki owsiane" in fake_llm[0] and "REKLAMA" not in fake_llm[0]


def test_page_without_model_still_has_content(site, tmp_path, monkeypatch):
    from vidsum import llm

    def boom(self, log=print):
        raise llm.LLMError("Ollama nie działa")
    monkeypatch.setattr(llm.Ollama, "ensure", boom)
    tech = webpage.analyze_page(site + "/artykul.html", Opt(tmp_path))
    md = (tech.parent / "raport.md").read_text(encoding="utf-8")
    assert "Model tekstowy niedostępny" in md and "1,6–2,2 g" in md and "Co trzeba zrobić" not in md


def test_page_errors(site, tmp_path):
    with pytest.raises(webpage.PageError, match="403"):
        webpage.analyze_page(site + "/zablokowana", Opt(tmp_path, "brak"))
    with pytest.raises(webpage.PageError, match="prawie nie ma tekstu"):
        webpage.analyze_page(site + "/pusta.html", Opt(tmp_path, "brak"))
    with pytest.raises(webpage.PageError):
        webpage.analyze_page("C:/plik.mp4", Opt(tmp_path, "brak"))


@pytest.fixture()
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:9")
    from vidsum import gui
    a = gui.App(tmp_path / "wyniki", "tok")
    s = ThreadingHTTPServer(("127.0.0.1", 0), gui.make_handler(a))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    a.base = f"http://127.0.0.1:{s.server_address[1]}"
    yield a
    s.shutdown()


def _post(base, path, body):
    req = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"X-Token": "tok", "Content-Type": "application/json"})
    with urllib.request.urlopen(req) as r:
        return json.loads(r.read())


def _get(base, path):
    with urllib.request.urlopen(urllib.request.Request(base + path, headers={"X-Token": "tok"})) as r:
        return r.read()


def _wait_done(app, s=15):
    end = time.time() + s
    while time.time() < end:
        js = list(app.worker.jobs.values())
        if js and all(j.status in ("gotowe", "blad") for j in js):
            return js
        time.sleep(0.05)
    raise AssertionError([(j.status, j.log[-3:]) for j in app.worker.jobs.values()])


def test_api_page_job_and_report_endpoints(app, site, fake_llm):
    j = _post(app.base, "/api/link", {"zrodlo": site + "/platki.html", "tryb": "strona"})
    assert j["tryb"] == "strona"
    job = _wait_done(app)[0]
    assert job.status == "gotowe", job.log
    assert app.settings.get("tryb") != "strona"                       # nie psuje domyślnego trybu analizy
    md = _get(app.base, f"/api/zadania/{job.id}/notatka").decode()
    assert "## Co trzeba zrobić (według strony)" in md
    h = _get(app.base, f"/api/zadania/{job.id}/raport-strony").decode()
    assert '<base target="_blank">' in h and "data:image/jpeg;base64," in h
    assert site in _get(app.base, f"/api/zadania/{job.id}/prompt").decode()
    with pytest.raises(urllib.error.HTTPError) as e:
        _post(app.base, "/api/link", {"zrodlo": "przepis na owsiankę", "tryb": "strona"})
    assert e.value.code == 400
    lib = json.loads(_get(app.base, "/api/zadania?skanuj=1"))
    assert any(x["card"].get("miniatura") == "okladka.jpg" for x in lib)


def test_analysis_falls_back_to_page_for_unsupported_url(app, site, fake_llm, monkeypatch):
    from vidsum import gui

    def no_video(src, opt, log):
        raise RuntimeError(f"DownloadError: ERROR: Unsupported URL: {src}")
    monkeypatch.setattr(gui, "analyze", no_video)
    # 0.17.4: /api/link sam kieruje strony do kafelka Strona — tu zadanie trafia do kolejki z pominięciem tego
    # (np. kolejka odtworzona po restarcie albo link, który yt-dlp zna, ale nie potrafi pobrać jako filmu)
    sett = {**app.job_settings(None), "tryb": "pelna"}
    j = gui.Job("fb000001", site + "/platki.html", "x", app.options(sett), None)
    j.settings = sett
    app.worker.submit(j)
    job = _wait_done(app)[0]
    assert job.status == "gotowe" and job.opt.mode == "strona"
    assert any("to nie film, tylko strona" in x for x in job.log)


def test_ui_fourth_tile(app, site, fake_llm):
    pytest.importorskip("playwright.sync_api")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1366, "height": 900})
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(app.base + "/?t=tok#/")
        pg.wait_for_selector('#kinds .mhead[data-kind="www"]')
        assert pg.locator("#kinds .mcard").count() == 4
        pg.click('#kinds .mhead[data-kind="www"]')
        pg.wait_for_function("document.querySelector('#go').textContent === 'Streszcz stronę'")
        assert pg.locator("#pickbtn").is_hidden()
        pg.fill("#links", site + "/platki.html")
        pg.click("#go")
        job = _wait_done(app)[0]
        assert job.opt.mode == "strona" and app.settings["tryb_aplikacji"] == "strona"
        pg.goto(app.base + f"/?t=tok#/wynik/{job.id}")
        pg.wait_for_selector(".pgres iframe.pgframe")
        assert pg.locator(".pgres h1").inner_text() == "Płatki owsiane na super śniadanie"
        fr = pg.frame_locator("iframe.pgframe")
        assert "1 łyżeczka cynamonu" in fr.locator("body").inner_text()
        assert not errors, errors
        b.close()
