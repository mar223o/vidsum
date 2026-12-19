"""0.17.0: folder wyniku = film + raport.md + raport.html + miniatura.jpg + „techniczne/”; kroki na końcu raportu
(tylko gdy są); prompt dla Claude dopiero na życzenie; po pobraniu MP3/MP4 — „Analizuj” / „Transkrybuj”."""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from vidsum.report import TODO_TITLE, report_html, report_md, write_reports


def _a(kroki=True):
    dane = {"tytul": "Frytki", "typ": "przepis" if kroki else "dokument", "teza": "Dwa smażenia.",
            "streszczenie": ["Akapit."], "najwazniejsze": [{"t": 5, "tytul": "Agria", "opis": "dużo skrobi"}]}
    if kroki:
        dane["co_masz_zrobic"] = {"skladniki": [{"nazwa": "ziemniaki", "ilosc": "1 kg", "zrodlo": "mowa"}],
                                  "kroki": [{"t": 13, "tekst": "Obierz.", "zrodlo": "mowa"}],
                                  "wskazowki": ["Smaż dwa razy."]}
    return {"zrodlo": {"tytul": "The Perfect French Fry", "autor": "Fallow", "url": "https://example.com/v",
                       "dlugosc_s": 60, "film": "../film.mp4"},
            "transkrypcja": {"jezyk": "en", "segmenty": [{"start": 0, "end": 4, "text": "Hi."}, {"start": 13, "end": 15, "text": "Peel."}]},
            "streszczenie": {"dane": dane},
            "kadry": [{"t": 2, "file": "kadry/kadr_001_00-02.jpg", "vision": {"scena": "Kucharz"}},
                      {"t": 20, "file": "kadry/kadr_002_00-20.jpg", "vision": {"scena": "Garnek"}}]}


def test_report_md_todo_at_the_very_end_only_when_present():
    md = report_md(_a())
    assert md.rstrip().splitlines()[-1] == "- Smaż dwa razy."
    todo = md.index(f"## {TODO_TITLE}")
    for sec in ("## Streszczenie", "## Najważniejsze", "## Transkrypcja", "## Kadry"):
        assert md.index(sec) < todo, sec
    assert md.index("### Składniki") < md.index("### Kroki") < md.index("### Wskazówki")
    assert "\n## Kroki" not in md and "W tym folderze:" in md
    doc = report_md(_a(kroki=False))                        # dokument: bez sekcji „co trzeba zrobić”
    assert TODO_TITLE not in doc and "Składniki" not in doc


def test_report_html_frames_thumb_film_and_escaping():
    a = _a()
    a["streszczenie"]["dane"]["teza"] = "<script>x</script>"
    h = report_html(a, "techniczne/", "miniatura.jpg", "film.mp4")
    assert '<img loading="lazy" src="techniczne/kadry/kadr_001_00-02.jpg"' in h and "Kucharz" in h
    assert 'src="miniatura.jpg"' in h and 'href="film.mp4"' in h
    assert "<script>x" not in h and "&lt;script&gt;" in h
    assert h.index('class="todo"') > h.index('class="frames"')


def test_write_reports_thumbnail_from_cover_or_best_frame(tmp_path):
    top = tmp_path / "Frytki_1"
    tech = top / "techniczne"
    (tech / "kadry").mkdir(parents=True)
    (tech / "kadry" / "kadr_001_00-02.jpg").write_bytes(b"\xff\xd8 pierwszy")
    (tech / "kadry" / "kadr_002_00-20.jpg").write_bytes(b"\xff\xd8 cwierc")
    made = write_reports(_a(), top, tech)
    assert made["miniatura"] == "kadr" and (top / "miniatura.jpg").read_bytes() == b"\xff\xd8 cwierc"   # ~1/4 filmu
    cover = tmp_path / "okladka.jpg"
    cover.write_bytes(b"\xff\xd8 okladka")
    assert write_reports(_a(), top, tech, cover)["miniatura"] == "okladka"
    assert (top / "miniatura.jpg").read_bytes() == b"\xff\xd8 okladka"
    assert (top / "raport.md").is_file() and 'src="techniczne/kadry/' in (top / "raport.html").read_text(encoding="utf-8")


# ---------------------------------------------------------------- serwer
@pytest.fixture()
def srv(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:9")
    from vidsum import gui
    started = []
    monkeypatch.setattr(gui, "analyze", lambda src, opt, log: started.append((src, opt.mode)) or time.sleep(30))
    res = tmp_path / "wyniki"
    for name, layout in (("Nowa_1", "nowy"), ("Stara_1", "stary")):     # wynik 0.17.0 i sprzed 0.17.0
        top = res / name
        tech = top / "techniczne" if layout == "nowy" else top
        tech.mkdir(parents=True)
        a = _a()
        a["prompt_dla_claude"] = "OŚ CZASU: …" if layout == "nowy" else None
        (tech / "analiza.json").write_text(json.dumps(a), encoding="utf-8")
        if layout == "stary":
            (tech / "prompt_dla_claude.md").write_text("stary prompt", encoding="utf-8")
        else:
            (top / "raport.md").write_text("r", encoding="utf-8")
    app = gui.App(res, "tok")
    s = ThreadingHTTPServer(("127.0.0.1", 0), gui.make_handler(app))
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{s.server_address[1]}", app, res, started
    s.shutdown()


def _req(base, path, data=None):
    r = urllib.request.Request(base + path, data=json.dumps(data).encode() if data is not None else None,
                               headers={"X-Token": "tok", "Content-Type": "application/json"}, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(r) as resp:
        body = resp.read()
        return json.loads(body) if resp.headers.get_content_type() == "application/json" else body.decode("utf-8")


def _job(app, name):
    return next(j for j in app.worker.jobs.values() if j.out and (j.out.name == name or j.out.parent.name == name))


def test_library_finds_both_layouts_and_prompt_only_on_demand(srv):
    base, app, res, _ = srv
    _req(base, "/api/zadania?skanuj=1")
    new, old = _job(app, "Nowa_1"), _job(app, "Stara_1")
    assert new.out.name == "techniczne" and old.out.name == "Stara_1"
    assert not (new.out / "prompt_dla_claude.md").exists()
    assert _req(base, f"/api/zadania/{new.id}/prompt") == "OŚ CZASU: …"
    assert (new.out / "prompt_dla_claude.md").read_text(encoding="utf-8") == "OŚ CZASU: …"   # zapisany dopiero teraz
    assert _req(base, f"/api/zadania/{old.id}/prompt") == "stary prompt"                     # starsze analizy: jak było
    rep = _req(base, f"/api/zadania/{new.id}/notatka")
    assert rep.rstrip().endswith("- Smaż dwa razy.")                                        # raport: kroki na końcu


def test_clear_library_removes_whole_result_folder(srv, monkeypatch):
    base, app, res, _ = srv
    from vidsum import trash
    monkeypatch.setattr(trash, "_has_recycle_bin", lambda p: False)
    _req(base, "/api/zadania?skanuj=1")
    new = _job(app, "Nowa_1")
    out = app.clear_library([new.id])
    assert not (res / "Nowa_1").exists(), out                                               # razem z filmem i raportami


def test_follow_up_after_download(srv, tmp_path):
    base, app, res, started = srv
    from vidsum.gui import Job
    from vidsum.pipeline import Options
    mp3 = tmp_path / "Konwersje" / "piosenka.mp3"
    mp3.parent.mkdir()
    mp3.write_bytes(b"ID3")
    dl = Job("conv0001", "https://example.com/x", "https://example.com/x", Options(out_root=tmp_path), None)
    dl.conv, dl.status, dl.out = {"format": "mp3", "folder": str(mp3.parent)}, "gotowe", mp3
    app.worker.jobs[dl.id] = dl
    j = _req(base, f"/api/zadania/{dl.id}/dalej", {"tryb": "mowa"})
    assert j["label"] == "piosenka.mp3"
    for _ in range(100):
        if started:
            break
        time.sleep(0.03)
    assert started == [(str(mp3), "mowa")]
    with pytest.raises(urllib.error.HTTPError) as e:
        _req(base, f"/api/zadania/{dl.id}/dalej", {"tryb": "zly"})
    assert e.value.code == 400


def test_ui_buttons_on_finished_download(srv, tmp_path):
    pytest.importorskip("playwright.sync_api")
    base, app, res, started = srv
    from vidsum.gui import Job
    from vidsum.pipeline import Options
    mp4 = tmp_path / "film.mp4"
    mp4.write_bytes(b"x")
    dl = Job("conv0002", "https://example.com/y", "https://example.com/y", Options(out_root=tmp_path), None)
    dl.conv, dl.status, dl.out, dl.started, dl.finished = {"format": "mp4", "folder": str(tmp_path)}, "gotowe", mp4, time.time() - 5, time.time()
    dl.conv_state = {}
    app.worker.jobs[dl.id] = dl
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1366, "height": 900})
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(base + "/?t=tok#/")
        pg.wait_for_selector('#queue [data-q="dalej"]')
        labels = pg.locator('#queue [data-q="dalej"]').all_inner_texts()
        assert labels == ["Analizuj", "Transkrybuj i omów"]
        pg.click('#queue [data-q="dalej"][data-tryb="pelna"]')
        for _ in range(100):
            if started:
                break
            time.sleep(0.03)
        assert started == [(str(mp4), "pelna")]
        assert not errors, errors
        b.close()


# ---- 0.17.2: link, który wkleił użytkownik, w raporcie, w prompcie dla Claude i po „Pobierz → Analizuj”
def test_report_and_prompt_show_pasted_link():
    from vidsum.note import llm_text, source_link
    a = {"zrodlo": {"rodzaj": "link", "wejscie": "https://www.instagram.com/reel/ABC/?igsh=x",
                    "url": "https://www.instagram.com/reel/ABC/", "link": "https://www.instagram.com/reel/ABC/?igsh=x",
                    "tytul": "Frytki", "plik": "f.mp4", "dlugosc_s": 30}}
    md = llm_text(a)
    assert "- **Link do filmu:** https://www.instagram.com/reel/ABC/?igsh=x" in md
    from vidsum.report import report_html
    assert '<a href="https://www.instagram.com/reel/ABC/?igsh=x">' in report_html(a, "techniczne/", None, None)
    # starsza analiza bez pola „link”: wejście z linku; plik z dysku: bez linku, nazwa pliku
    assert source_link({"rodzaj": "link", "wejscie": "https://youtu.be/x", "url": "https://www.youtube.com/watch?v=x"}) == "https://youtu.be/x"
    assert source_link({"rodzaj": "plik", "wejscie": "C:/f.mp4", "plik": "f.mp4"}) is None
    assert "- **Plik:** f.mp4" in llm_text({"zrodlo": {"rodzaj": "plik", "wejscie": "C:/f.mp4", "plik": "f.mp4", "dlugosc_s": 3}})


def test_claude_prompt_contains_link():
    from vidsum.analysis import build_summary_prompt
    p = build_summary_prompt([], {"tytuł": "Frytki", "link do filmu": "https://youtu.be/x"}, [])
    assert "link do filmu: https://youtu.be/x" in p


def test_follow_up_keeps_download_link(srv, tmp_path):
    base, app, res, started = srv
    from vidsum.gui import Job
    from vidsum.pipeline import Options
    mp3 = tmp_path / "film.mp3"
    mp3.write_bytes(b"ID3")
    dl = Job("conv0002", "https://youtu.be/abc", "https://youtu.be/abc", Options(out_root=tmp_path), None)
    dl.conv, dl.status, dl.out = {"format": "mp3"}, "gotowe", mp3
    app.worker.jobs[dl.id] = dl
    nj = app.follow_up(dl.id, "transkrypcja")
    assert nj.settings["link_zrodla"] == "https://youtu.be/abc" and nj.opt.source_link == "https://youtu.be/abc"
    assert app.options(nj.settings).source_link == "https://youtu.be/abc"     # także po odtworzeniu kolejki
